"""Paid trial days. The state machine is code. Payment is a test-mode record.

proposed → accepted → in_progress → completed → rated
Cancel is allowed before the trial is completed. No-show is allowed once it
has started. Neither path changes Skill or Employer Trust.

Scores move only when both ratings exist, through the same Glicko, Kalman and
Beta functions the weekly checkpoint uses. No money moves.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.integrity.weights import weights_for_pair
from app.models import ConsentEvent, EmployerProfile, Job, Match, SeekerProfile, Trial, TrialEvent, utcnow
from app.scoring.glicko import rating_to_score, role_benchmark, update as glicko_update
from app.scoring.kalman import performance_observation, update as kalman_update
from app.scoring.trust import apply_feedback, trust_score
from app.services.feedback_service import _award

PROPOSED = "proposed"
ACCEPTED = "accepted"
IN_PROGRESS = "in_progress"
COMPLETED = "completed"
RATED = "rated"
CANCELLED = "cancelled"
NO_SHOW = "no_show"

TERMINAL = {RATED, CANCELLED, NO_SHOW}
PAYMENT_LABEL = "TEST MODE · no real money moves"


class TrialError(ValueError):
    pass


def open_offer(db: Session, match: Match, job: Job) -> Trial | None:
    """Create a proposed trial when a seeker accepts a job that has trial days."""
    days = int(job.trial_days or 0)
    if days <= 0:
        return None
    existing = db.scalar(select(Trial).where(Trial.match_id == match.id))
    if existing:
        return existing
    trial = Trial(
        match_id=match.id,
        seeker_id=match.seeker_id,
        job_id=job.id,
        employer_id=job.employer_id,
        state=PROPOSED,
        days=max(1, min(3, days)),
        daily_wage=int(job.trial_daily_wage or 0),
        payment_mode="test",
        payment_label=PAYMENT_LABEL,
        wage_status="unfunded",
    )
    db.add(trial)
    db.flush()
    _event(db, trial, "", PROPOSED, "propose", "Trial offered with the accepted match.")
    return trial


def accept(db: Session, trial: Trial, seeker_id: int) -> Trial:
    _require(trial.state == PROPOSED, "Only a proposed trial can be accepted")
    if trial.seeker_id != seeker_id:
        raise TrialError("Only the seeker can accept the trial")
    _move(db, trial, ACCEPTED, "accept", "Seeker accepted the trial terms.")
    db.add(
        ConsentEvent(
            match_id=trial.match_id,
            seeker_id=trial.seeker_id,
            employer_id=trial.employer_id,
            action="trial_accept",
        )
    )
    return trial


def fund_and_start(db: Session, trial: Trial, employer_id: int, upi_ref: str) -> Trial:
    _require(trial.state == ACCEPTED, "Record the test-mode payment only after the seeker accepts")
    if trial.employer_id != employer_id:
        raise TrialError("Only the employer can record the trial payment")
    ref = (upi_ref or "").strip()
    if len(ref) < 4:
        raise TrialError("A test-mode UPI reference is required before the trial can start")
    trial.payment_ref = ref
    trial.payment_mode = "test"
    trial.payment_label = PAYMENT_LABEL
    trial.wage_status = "held"
    _move(db, trial, IN_PROGRESS, "fund", f"TEST MODE payment recorded: {ref}")
    return trial


def check_in(db: Session, trial: Trial, role: str) -> Trial:
    _require(trial.state == IN_PROGRESS, "Check-in is only during the trial")
    if role == "seeker":
        trial.seeker_checkins = min(trial.days, trial.seeker_checkins + 1)
    elif role == "employer":
        trial.employer_checkins = min(trial.days, trial.employer_checkins + 1)
    else:
        raise TrialError("Role must be seeker or employer")
    _event(db, trial, trial.state, trial.state, "checkin", role)
    _maybe_complete(db, trial)
    return trial


def advance_day(db: Session, trial: Trial) -> Trial:
    """Test-mode fast-forward. Both sides are marked present for one trial day."""
    _require(trial.state == IN_PROGRESS, "Advance a trial day only while it is in progress")
    trial.seeker_checkins = min(trial.days, trial.seeker_checkins + 1)
    trial.employer_checkins = min(trial.days, trial.employer_checkins + 1)
    _event(db, trial, IN_PROGRESS, trial.state, "advance_day", "TEST MODE fast-forward. No calendar day was waited.")
    _maybe_complete(db, trial)
    return trial


def rate(db: Session, trial: Trial, role: str, stars: int, comment: str) -> Trial:
    _require(trial.state == COMPLETED, "Rate only after the trial days are complete")
    stars = int(stars)
    if stars < 1 or stars > 5:
        raise TrialError("Rating must be from 1 to 5")
    if role == "seeker":
        if trial.seeker_rating is not None:
            raise TrialError("The seeker has already rated")
        trial.seeker_rating = stars
        trial.seeker_comment = comment.strip()
    elif role == "employer":
        if trial.employer_rating is not None:
            raise TrialError("The employer has already rated")
        trial.employer_rating = stars
        trial.employer_comment = comment.strip()
    else:
        raise TrialError("Role must be seeker or employer")
    _event(db, trial, COMPLETED, COMPLETED, "rate", role)
    if trial.seeker_rating is not None and trial.employer_rating is not None:
        trial.ratings_revealed = True
        _apply_scores(db, trial)
        trial.wage_status = "released"
        _move(db, trial, RATED, "reveal", "Both ratings filed. Wage marked released in test mode.")
        seeker = db.get(SeekerProfile, trial.seeker_id)
        if seeker is not None:
            _award(seeker, "trial_completed", "A paid trial was completed and rated.", "ஒரு ஊதிய சோதனை நாள் முடிந்து மதிப்பிடப்பட்டது.")
    return trial


def cancel(db: Session, trial: Trial, reason: str) -> Trial:
    _require(trial.state in {PROPOSED, ACCEPTED, IN_PROGRESS}, "This trial can no longer be cancelled")
    trial.cancel_reason = reason.strip() or "cancelled"
    if trial.wage_status == "held":
        trial.wage_status = "void"
    _move(db, trial, CANCELLED, "cancel", trial.cancel_reason)
    return trial


def no_show(db: Session, trial: Trial, by: str) -> Trial:
    _require(trial.state == IN_PROGRESS, "A no-show is recorded only after the trial has started")
    if by not in {"seeker", "employer"}:
        raise TrialError("No-show must name seeker or employer")
    trial.no_show_by = by
    if trial.wage_status == "held":
        trial.wage_status = "void"
    _move(db, trial, NO_SHOW, "no_show", by)
    return trial


def view(trial: Trial, viewer_role: str, job_title: str = "", counterpart: str = "") -> dict:
    revealed = bool(trial.ratings_revealed)
    mine = trial.seeker_rating if viewer_role == "seeker" else trial.employer_rating
    theirs = trial.employer_rating if viewer_role == "seeker" else trial.seeker_rating
    return {
        "id": trial.id,
        "match_id": trial.match_id,
        "job_id": trial.job_id,
        "state": trial.state,
        "days": trial.days,
        "days_done": min(trial.seeker_checkins, trial.employer_checkins),
        "seeker_checkins": trial.seeker_checkins,
        "employer_checkins": trial.employer_checkins,
        "daily_wage": trial.daily_wage,
        "payment_mode": "test",
        "payment_label": PAYMENT_LABEL,
        "payment_ref": trial.payment_ref,
        "wage_status": trial.wage_status,
        "my_rating": mine,
        "their_rating": theirs if revealed else None,
        "ratings_revealed": revealed,
        "my_comment": trial.seeker_comment if viewer_role == "seeker" else trial.employer_comment,
        "their_comment": (trial.employer_comment if viewer_role == "seeker" else trial.seeker_comment) if revealed else "",
        "cancel_reason": trial.cancel_reason,
        "no_show_by": trial.no_show_by,
        "job_title": job_title,
        "counterpart": counterpart,
        "scores_applied": trial.scores_applied,
        "rating_weight_note": trial.rating_weight_note,
        "scores_excluded": bool(trial.scores_applied and trial.rating_weight_note.startswith("excluded:")),
        "label": "TEST MODE",
    }


def _maybe_complete(db: Session, trial: Trial) -> None:
    if trial.state != IN_PROGRESS:
        return
    if min(trial.seeker_checkins, trial.employer_checkins) >= trial.days:
        _move(db, trial, COMPLETED, "complete", "Both sides checked in for every trial day.")


def _apply_scores(db: Session, trial: Trial) -> None:
    if trial.scores_applied:
        return
    seeker = db.get(SeekerProfile, trial.seeker_id)
    employer = db.get(EmployerProfile, trial.employer_id)
    job = db.scalar(select(Job).options(selectinload(Job.skills)).where(Job.id == trial.job_id))
    if seeker is None or employer is None or job is None:
        return
    if trial.employer_rating is None or trial.seeker_rating is None:
        return
    weight = weights_for_pair(db, seeker, employer)
    trial.rating_weight_employer = weight.employer_on_seeker
    trial.rating_weight_seeker = weight.seeker_on_employer
    trial.rating_weight_note = weight.note
    if weight.employer_on_seeker > 0:
        required_levels = [item.min_level for item in job.skills if item.required] or [2]
        mu_opp, rd_opp = role_benchmark(max(required_levels))
        mu, rd = glicko_update(
            seeker.skill_mu,
            seeker.skill_rd,
            mu_opp,
            rd_opp,
            rating_to_score(trial.employer_rating),
            weight=weight.employer_on_seeker,
        )
        seeker.skill_mu = round(mu, 2)
        seeker.skill_rd = round(rd, 2)
        ratio = min(trial.seeker_checkins, trial.days) / trial.days if trial.days else None
        observation = performance_observation(trial.employer_rating, ratio)
        level, velocity, p00, p01, p11 = kalman_update(
            seeker.potential,
            seeker.potential_velocity,
            seeker.potential_p00,
            seeker.potential_p01,
            seeker.potential_p11,
            observation,
            weight=weight.employer_on_seeker,
        )
        seeker.potential = round(level, 2)
        seeker.potential_velocity = round(velocity, 3)
        seeker.potential_p00 = p00
        seeker.potential_p01 = p01
        seeker.potential_p11 = p11
    if weight.seeker_on_employer > 0:
        alpha, beta = apply_feedback(
            employer.trust_alpha,
            employer.trust_beta,
            trial.seeker_rating,
            weight=weight.seeker_on_employer,
        )
        employer.trust_alpha = alpha
        employer.trust_beta = beta
        employer.trust_score = trust_score(alpha, beta)
    trial.scores_applied = True


def _move(db: Session, trial: Trial, state: str, action: str, note: str) -> None:
    previous = trial.state
    trial.state = state
    trial.updated_at = utcnow()
    _event(db, trial, previous, state, action, note)


def _event(db: Session, trial: Trial, previous: str, state: str, action: str, note: str) -> None:
    db.add(TrialEvent(trial_id=trial.id, from_state=previous, to_state=state, action=action, note=note))


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise TrialError(message)

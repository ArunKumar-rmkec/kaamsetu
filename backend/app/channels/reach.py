"""Long-wait Reach-out. The call explains a match the allocator already made. Key 1 applies."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import EmployerProfile, Hire, Job, Match, SeekerProfile, User
from app.scoring.trust import trust_band

from app.channels.adapters import dial_call
from app.channels.apply import ChannelError, apply_consented, log_decline
from app.channels.config import LONG_WAIT_DAYS, REACH_SCAN_LIMIT
from app.channels.models import ReachCall
from app.channels.policy import (
    as_utc,
    call_blockers,
    elapsed_ms,
    in_quiet_hours,
    jobless_days,
    policy_bypass,
    reach_key_effect,
    within_week,
)
from app.channels.scripts import call_scripts, employer_tier


def list_candidates(db: Session, now: datetime | None = None) -> list[dict]:
    moment = now or datetime.now(timezone.utc)
    quiet = in_quiet_hours(moment)
    hired = set(db.scalars(select(Hire.seeker_id).where(Hire.active.is_(True))).all())
    recent = _recent_calls(db, moment)
    matches = db.scalars(
        select(Match).where(Match.status == "allocated").options()
    ).all()
    rows = []
    for match in matches:
        seeker = db.get(SeekerProfile, match.seeker_id)
        user = db.get(User, match.seeker_id) if seeker else None
        job = db.get(Job, match.job_id)
        if seeker is None or user is None or job is None:
            continue
        employer = db.get(EmployerProfile, job.employer_id)
        days = jobless_days(user.created_at, moment, user.id in hired)
        row = {
            "seeker_id": user.id,
            "name": user.name,
            "phone": user.phone,
            "jobless_days": days,
            "has_active_hire": user.id in hired,
            "match_id": match.id,
            "match_status": match.status,
            "job_id": job.id,
            "job_title": job.title,
            "company": employer.company_name if employer else "",
            "ring": match.ring,
            "distance_km": round(match.distance_km or 0, 1),
            "calls_last_7d": recent.get(user.id, 0),
            "quiet_hours": quiet,
            "threshold_days": LONG_WAIT_DAYS,
        }
        row["automatic_blockers"] = call_blockers(row, "automatic")
        row["cue_blockers"] = call_blockers(row, "cue")
        row["eligible_automatic"] = not row["automatic_blockers"]
        row["eligible_cue"] = not row["cue_blockers"]
        rows.append(row)
    rows.sort(key=lambda item: (-(item["jobless_days"] or -1), item["ring"] or 9, item["distance_km"]))
    return rows


def prepare_long_wait(db: Session, now: datetime | None = None) -> dict:
    """Backdate one cue candidate so the automatic scan has someone to find. Demo only."""
    moment = now or datetime.now(timezone.utc)
    rows = [row for row in list_candidates(db, moment) if row["eligible_cue"] or "under_threshold" in row["automatic_blockers"]]
    pick = next((row for row in rows if row["eligible_cue"]), None)
    if pick is None:
        raise ChannelError("No local allocated match is free for a long-wait demo")
    user = db.get(User, pick["seeker_id"])
    if user is None:
        raise ChannelError("Seeker disappeared")
    from datetime import timedelta

    user.created_at = as_utc(moment) - timedelta(days=LONG_WAIT_DAYS + 30)
    db.flush()
    return {"seeker_id": user.id, "name": user.name, "phone": user.phone, "jobless_days": LONG_WAIT_DAYS + 30, "labelled": "SIMULATED"}


def trigger_call(
    db: Session,
    *,
    mode: str,
    now: datetime | None = None,
    seeker_id: int | None = None,
) -> dict:
    """mode is automatic, cue, or force. Places one call, or raises if nobody qualifies."""
    if mode not in ("automatic", "cue", "force"):
        raise ChannelError("Unknown trigger")
    moment = now or datetime.now(timezone.utc)
    rows = list_candidates(db, moment)
    if seeker_id is not None:
        rows = [row for row in rows if row["seeker_id"] == seeker_id]
    chosen = next((row for row in rows if not call_blockers(row, mode)), None)
    if chosen is None:
        reasons = call_blockers(rows[0], mode) if rows else ["no_allocated_match"]
        note = "Nobody qualified: " + ", ".join(reasons) + ". No application was made."
        call = ReachCall(
            seeker_id=seeker_id,
            trigger=mode,
            mode="simulated",
            label="Simulated call",
            status="no_match",
            script_ta="பொருந்தும் அருகிலுள்ள வேலை இல்லை. விண்ணப்பம் செய்யப்படவில்லை.",
            script_en="No local allocated match. No application was made.",
            facts_json=json.dumps({"blockers": reasons}),
            bypass_json="[]",
            adapter_note=note,
            started_at=moment,
        )
        db.add(call)
        db.flush()
        return _view(call)
    return _place(db, chosen, mode, moment)


def scan_automatic(db: Session, now: datetime | None = None) -> dict:
    moment = now or datetime.now(timezone.utc)
    placed = []
    seen: set[int] = set()
    for row in list_candidates(db, moment):
        if row["seeker_id"] in seen:
            continue
        if call_blockers(row, "automatic"):
            continue
        placed.append(_place(db, row, "automatic", moment))
        seen.add(row["seeker_id"])
        if len(placed) >= REACH_SCAN_LIMIT:
            break
    return {"placed": placed, "count": len(placed), "threshold_days": LONG_WAIT_DAYS, "quiet_hours": in_quiet_hours(moment)}


def answer_call(db: Session, call_id: int, now: datetime | None = None) -> dict:
    call = _call(db, call_id)
    if call.status == "no_match":
        raise ChannelError("There is no call to answer")
    if call.status != "ringing":
        raise ChannelError("This call was already answered")
    moment = now or datetime.now(timezone.utc)
    call.status = "answered"
    call.answered_at = moment
    db.flush()
    return _view(call)


def press_key(db: Session, call_id: int, key: str, now: datetime | None = None) -> dict:
    call = _call(db, call_id)
    if call.status == "no_match":
        raise ChannelError("There is no call to answer")
    if call.status == "ringing" or call.answered_at is None:
        raise ChannelError("Answer the call before pressing a key")
    if call.status in ("applied", "declined"):
        raise ChannelError("This call already has a decision")
    moment = now or datetime.now(timezone.utc)
    effect = reach_key_effect(key)
    call.key_pressed = (key or "").strip()[:8]
    call.decided_at = moment
    if effect == "invalid":
        raise ChannelError("Press 1 to consent, or another key to decline")
    match = db.get(Match, call.match_id) if call.match_id else None
    job = db.get(Job, call.job_id) if call.job_id else None
    seeker = db.get(SeekerProfile, call.seeker_id) if call.seeker_id else None
    if effect == "decline":
        if match is not None and match.status == "allocated":
            match.status = "declined"
        row = log_decline(
            db,
            seeker_id=call.seeker_id or 0,
            employer_id=job.employer_id if job else 0,
            job_id=job.id if job else None,
            match_id=match.id if match else None,
            channel="reach_call",
            key=call.key_pressed,
            phrase="",
            now=moment,
        )
        call.status = "declined"
        call.consent_id = row.id
        db.flush()
        return _view(call)
    if match is None or job is None or seeker is None:
        raise ChannelError("Apply refused. The match is gone.")
    consent = apply_consented(
        db,
        seeker=seeker,
        match=match,
        job=job,
        channel="reach_call",
        key=call.key_pressed,
        phrase="",
        now=moment,
    )
    call.status = "applied"
    call.consent_id = consent.id
    call.answer_to_apply_ms = elapsed_ms(call.answered_at, moment)
    db.flush()
    return _view(call)


def get_call(db: Session, call_id: int) -> dict:
    return _view(_call(db, call_id))


def _place(db: Session, row: dict, mode: str, moment: datetime) -> dict:
    match = db.get(Match, row["match_id"])
    job = db.get(Job, row["job_id"])
    if job is not None:
        job = db.scalar(select(Job).where(Job.id == job.id).options(selectinload(Job.employer)))
    seeker_user = db.get(User, row["seeker_id"])
    employer = job.employer if job is not None else None
    facts = _facts(db, match, job, employer, seeker_user)
    tamil, english = call_scripts(facts)
    bypass = policy_bypass(row, mode)
    call = ReachCall(
        seeker_id=row["seeker_id"],
        job_id=row["job_id"],
        match_id=row["match_id"],
        trigger=mode,
        status="ringing",
        script_ta=tamil,
        script_en=english,
        facts_json=json.dumps(facts),
        bypass_json=json.dumps(bypass),
        started_at=moment,
    )
    db.add(call)
    db.flush()
    dial = dial_call(seeker_user.phone if seeker_user else "", tamil, call.id)
    call.mode = dial["mode"]
    call.label = dial["label"]
    call.adapter_note = dial["note"]
    call.provider_sid = dial.get("provider_sid") or ""
    db.flush()
    return _view(call)


def _facts(db: Session, match: Match | None, job: Job | None, employer: EmployerProfile | None, user: User | None) -> dict:
    trust = None
    employer_phone = ""
    if employer is not None:
        trust = trust_band(employer.trust_score)
        owner = db.get(User, employer.user_id)
        employer_phone = owner.phone if owner else ""
    return {
        "seeker_name": user.name if user else "",
        "phone": user.phone if user else "",
        "employer_phone": employer_phone,
        "title": job.title if job else "",
        "company": employer.company_name if employer else "",
        "ring": match.ring if match else None,
        "distance_km": round(match.distance_km, 1) if match else None,
        "salary_min": job.salary_min if job else None,
        "salary_max": job.salary_max if job else None,
        "trial_days": job.trial_days if job else 0,
        "trial_daily_wage": job.trial_daily_wage if job else 0,
        "tier": employer_tier(employer),
        "trust_band": trust,
    }


def _recent_calls(db: Session, now: datetime) -> dict[int, int]:
    counts: dict[int, int] = {}
    calls = db.scalars(select(ReachCall).where(ReachCall.status != "no_match")).all()
    for call in calls:
        if call.seeker_id and call.started_at and within_week(call.started_at, now):
            counts[call.seeker_id] = counts.get(call.seeker_id, 0) + 1
    return counts


def _call(db: Session, call_id: int) -> ReachCall:
    call = db.get(ReachCall, call_id)
    if call is None:
        raise ChannelError("Call not found")
    return call


def _view(call: ReachCall) -> dict:
    try:
        facts = json.loads(call.facts_json or "{}")
    except json.JSONDecodeError:
        facts = {}
    try:
        bypass = json.loads(call.bypass_json or "[]")
    except json.JSONDecodeError:
        bypass = []
    return {
        "id": call.id,
        "label": call.label,
        "mode": call.mode,
        "status": call.status,
        "trigger": call.trigger,
        "seeker_id": call.seeker_id,
        "seeker_name": facts.get("seeker_name", ""),
        "seeker_phone": facts.get("phone", ""),
        "job_id": call.job_id,
        "match_id": call.match_id,
        "script_ta": call.script_ta,
        "script_en": call.script_en,
        "facts": facts,
        "policy_bypass": bypass,
        "adapter_note": call.adapter_note,
        "key_pressed": call.key_pressed,
        "consent_id": call.consent_id,
        "answer_to_apply_ms": call.answer_to_apply_ms,
        "application_status": "accepted" if call.status == "applied" else None,
        "decided_by": "deterministic",
        "used_llm": False,
    }

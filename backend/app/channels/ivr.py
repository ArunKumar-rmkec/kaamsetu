"""Missed-call IVR. Keypad only. Key 3 logs consent and applies to the first open match."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import EmployerProfile, Job, Match, SeekerProfile, User

from app.channels.adapters import call_adapter_name
from app.channels.apply import ChannelError, apply_consented
from app.channels.models import IvrSession
from app.channels.policy import reduce_ivr
from app.channels.scripts import ivr_desk, ivr_menu, ivr_missed


def start_missed(db: Session, seeker_id: int, now: datetime | None = None) -> dict:
    moment = now or datetime.now(timezone.utc)
    state, effect = reduce_ivr("idle", "missed")
    tamil, english = ivr_missed()
    session = IvrSession(
        seeker_id=seeker_id,
        state=state,
        mode="simulated" if call_adapter_name() == "simulated" else call_adapter_name(),
        label="Simulated IVR",
        last_effect=effect,
        prompt_ta=tamil,
        prompt_en=english,
        created_at=moment,
        updated_at=moment,
    )
    db.add(session)
    db.flush()
    return _view(session)


def advance(db: Session, session_id: int, event: str, now: datetime | None = None) -> dict:
    session = _session(db, session_id)
    moment = now or datetime.now(timezone.utc)
    if event in ("callback", "answer"):
        state, effect = reduce_ivr(session.state, event)
        if effect == "rejected":
            raise ChannelError("Answer the callback before using the keypad")
        session.state = state
        session.last_effect = effect
        if effect == "menu":
            tamil, english = ivr_menu()
            session.prompt_ta = tamil
            session.prompt_en = english
        session.updated_at = moment
        db.flush()
        return _view(session)
    if session.state != "menu":
        raise ChannelError("The menu is not open. Answer the callback first.")
    digit = (event or "").strip()
    state, effect = reduce_ivr("menu", digit)
    session.last_key = digit[:8]
    session.last_effect = effect
    session.updated_at = moment
    if effect == "apply":
        return _apply_first(db, session, moment)
    if effect == "desk":
        session.state = "desk"
        tamil, english = ivr_desk()
        session.prompt_ta = tamil
        session.prompt_en = english
        db.flush()
        return _view(session)
    if effect == "matches":
        tamil, english = _matches_script(db, session.seeker_id)
        session.state = "menu"
        session.prompt_ta = tamil
        session.prompt_en = english
        db.flush()
        return _view(session)
    tamil, english = ivr_menu()
    session.state = "menu"
    session.prompt_ta = tamil
    session.prompt_en = english
    db.flush()
    return _view(session)


def get_session(db: Session, session_id: int) -> dict:
    return _view(_session(db, session_id))


def _apply_first(db: Session, session: IvrSession, moment: datetime) -> dict:
    match = _first_match(db, session.seeker_id)
    if match is None:
        tamil = "விண்ணப்பிக்க பொருத்தம் இல்லை. விண்ணப்பம் செய்யப்படவில்லை. மெனுவுக்கு 1 அழுத்துங்கள்."
        english = "There is no open match to apply to. No application was made. Press 1 for the menu."
        session.state = "menu"
        session.prompt_ta = tamil
        session.prompt_en = english
        session.last_effect = "no_match"
        db.flush()
        return _view(session)
    job = db.get(Job, match.job_id)
    seeker = db.get(SeekerProfile, session.seeker_id)
    if job is None or seeker is None:
        raise ChannelError("Apply refused. The match is gone.")
    consent = apply_consented(
        db,
        seeker=seeker,
        match=match,
        job=job,
        channel="ivr",
        key="3",
        phrase="",
        now=moment,
    )
    employer = db.get(EmployerProfile, job.employer_id)
    company = employer.company_name if employer else ""
    session.state = "applied"
    session.consent_id = consent.id
    session.match_id = match.id
    session.prompt_ta = (
        f"ஒப்புதல் பதிவானது. {company} நிறுவனத்தின் {job.title} வேலைக்கு சேமித்த சுயவிவரத்துடன் விண்ணப்பித்தோம்."
    )
    session.prompt_en = f"Consent logged. Applied to {job.title} at {company} with the saved profile."
    db.flush()
    return _view(session)


def _first_match(db: Session, seeker_id: int) -> Match | None:
    rows = db.scalars(select(Match).where(Match.seeker_id == seeker_id, Match.status.in_(("allocated", "interested")))).all()
    if not rows:
        return None
    rows.sort(key=lambda item: (item.ring or 9, item.distance_km or 0, -item.final_score))
    return rows[0]


def _matches_script(db: Session, seeker_id: int) -> tuple[str, str]:
    rows = db.scalars(select(Match).where(Match.seeker_id == seeker_id, Match.status.in_(("allocated", "interested")))).all()
    rows.sort(key=lambda item: (item.ring or 9, item.distance_km or 0, -item.final_score))
    if not rows:
        return "திறந்த பொருத்தம் இல்லை.", "You have no open matches."
    tamil_bits = []
    english_bits = []
    for index, match in enumerate(rows[:3], start=1):
        job = db.get(Job, match.job_id)
        title = job.title if job else "job"
        wage = f"₹{job.salary_min}–₹{job.salary_max}" if job else ""
        tamil_bits.append(f"{index}. {title}. வளையம் {match.ring}. {match.distance_km:g} கி.மீ. {wage}.")
        english_bits.append(f"{index}. {title}. Ring {match.ring}. {match.distance_km:g} km. {wage}.")
    user = db.get(User, seeker_id)
    name = user.name if user else ""
    tamil = f"{name}, உங்கள் பொருத்தங்கள். " + " ".join(tamil_bits)
    english = f"{name}, your matches. " + " ".join(english_bits)
    return tamil, english


def _session(db: Session, session_id: int) -> IvrSession:
    session = db.get(IvrSession, session_id)
    if session is None:
        raise ChannelError("IVR session not found")
    return session


def _view(session: IvrSession) -> dict:
    return {
        "id": session.id,
        "label": "Simulated IVR",
        "mode": session.mode,
        "state": session.state,
        "last_key": session.last_key,
        "last_effect": session.last_effect,
        "prompt_ta": session.prompt_ta,
        "prompt_en": session.prompt_en,
        "consent_id": session.consent_id,
        "match_id": session.match_id,
        "application_status": "accepted" if session.state == "applied" else None,
        "keypad_only": True,
        "decided_by": "deterministic",
        "used_llm": False,
    }

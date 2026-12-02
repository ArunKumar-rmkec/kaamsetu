"""The only place a channel is allowed to turn a match into an application."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models import ConsentEvent, Job, Match, SeekerProfile
from app.services.trial_service import open_offer

from app.channels.models import ChannelConsent
from app.channels.policy import reach_key_effect


class ChannelError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def consent_granted(channel: str, key: str, phrase: str) -> bool:
    if channel == "reach_call":
        return reach_key_effect(key) == "apply"
    if channel == "ivr":
        return (key or "").strip() == "3"
    if channel in ("in_app", "whatsapp"):
        from app.channels.extract import _is_yes

        return _is_yes((phrase or "").lower())
    return False


def apply_consented(
    db: Session,
    *,
    seeker: SeekerProfile,
    match: Match,
    job: Job,
    channel: str,
    key: str,
    phrase: str,
    now: datetime,
) -> ChannelConsent:
    """Log consent, then set the match to accepted. Refuses if the grant is missing."""
    if match.seeker_id != seeker.user_id:
        raise ChannelError("That match is not on this profile")
    if match.status not in ("allocated", "interested"):
        raise ChannelError("This match is not open for an application")
    if not consent_granted(channel, key, phrase):
        raise ChannelError("Apply refused. Consent was not logged.")
    row = ChannelConsent(
        seeker_id=seeker.user_id,
        employer_id=job.employer_id,
        job_id=job.id,
        match_id=match.id,
        channel=channel,
        action="apply",
        key=key,
        phrase=(phrase or "")[:500],
        granted=True,
        created_at=now,
    )
    db.add(row)
    db.flush()
    match.status = "accepted"
    seeker.consent = True
    db.add(
        ConsentEvent(
            match_id=match.id,
            seeker_id=seeker.user_id,
            employer_id=job.employer_id,
            action=f"{channel}_apply",
            created_at=now,
        )
    )
    open_offer(db, match, job)
    return row


def log_decline(
    db: Session,
    *,
    seeker_id: int,
    employer_id: int,
    job_id: int | None,
    match_id: int | None,
    channel: str,
    key: str,
    phrase: str,
    now: datetime,
) -> ChannelConsent:
    row = ChannelConsent(
        seeker_id=seeker_id,
        employer_id=employer_id,
        job_id=job_id,
        match_id=match_id,
        channel=channel,
        action="decline",
        key=key,
        phrase=(phrase or "")[:500],
        granted=False,
        created_at=now,
    )
    db.add(row)
    db.flush()
    return row

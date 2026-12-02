"""How much a rating is allowed to move Skill, Potential, and Employer Trust.

The exact rule is also written in docs/INTEGRITY.md. This module is the code
that applies it. A relationship conflict excludes the pair (weight 0). Other
low-trust raters still count, at a reduced weight, with a floor of 0.25.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrity.signals import conflict_reasons
from app.models import EmployerProfile, IntegrityReport, SeekerProfile

# Building band in scoring/trust.py starts below 55.
LOW_TRUST_SCORE = 55.0
# A new profile starts at RD 350. One full observation pulls RD well under 300.
NEW_SEEKER_RD = 300.0
LOW_EMPLOYER_WEIGHT = 0.5
NEW_SEEKER_WEIGHT = 0.5
FLAGGED_SEEKER_WEIGHT = 0.5
WEIGHT_FLOOR = 0.25


@dataclass(frozen=True)
class RatingWeight:
    employer_on_seeker: float
    seeker_on_employer: float
    excluded: bool
    reasons: tuple[str, ...]
    note: str


def seeker_is_new(seeker: SeekerProfile) -> bool:
    return float(seeker.skill_rd) >= NEW_SEEKER_RD


def seeker_is_flagged(db: Session, seeker_id: int) -> bool:
    """Open or actioned reports flag the account. A reviewed-and-closed report does not."""
    row = db.scalar(
        select(IntegrityReport.id).where(
            IntegrityReport.target_type == "seeker",
            IntegrityReport.target_id == seeker_id,
            IntegrityReport.status.in_(("open", "actioned")),
        )
    )
    return row is not None


def _floor(weight: float) -> float:
    if weight <= 0:
        return 0.0
    return max(WEIGHT_FLOOR, weight)


def weights_for_pair(db: Session, seeker: SeekerProfile, employer: EmployerProfile) -> RatingWeight:
    shared = conflict_reasons(seeker, employer)
    if shared:
        note = "excluded: " + ",".join(shared)
        return RatingWeight(0.0, 0.0, True, tuple(shared), note)
    employer_weight = 1.0
    seeker_weight = 1.0
    notes: list[str] = []
    if float(employer.trust_score) < LOW_TRUST_SCORE:
        employer_weight *= LOW_EMPLOYER_WEIGHT
        notes.append("low_employer_trust")
    if seeker_is_new(seeker):
        seeker_weight *= NEW_SEEKER_WEIGHT
        notes.append("new_seeker")
    if seeker_is_flagged(db, seeker.user_id):
        seeker_weight *= FLAGGED_SEEKER_WEIGHT
        notes.append("flagged_seeker")
    employer_weight = _floor(employer_weight)
    seeker_weight = _floor(seeker_weight)
    return RatingWeight(
        employer_weight,
        seeker_weight,
        False,
        tuple(notes),
        ",".join(notes) if notes else "full",
    )

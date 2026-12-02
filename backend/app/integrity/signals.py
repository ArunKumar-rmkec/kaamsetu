"""Relationship conflicts from simulated device, phone prefix, and address cluster.

A blank signal never matches another blank. The phone prefix is the first 6
digits of the national mobile number. Detection reads the stored prefix, which
seed and sign-up fill from the phone. See docs/INTEGRITY.md.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import EmployerProfile, RelationshipConflict, SeekerProfile, User

PREFIX_LEN = 6


def prefix_of(phone: str) -> str:
    """First 6 digits of the last 10 digits. Shorter numbers have no prefix."""
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) > 10:
        digits = digits[-10:]
    if len(digits) < PREFIX_LEN:
        return ""
    return digits[:PREFIX_LEN]


def _same(left: str, right: str) -> bool:
    a = (left or "").strip().casefold()
    b = (right or "").strip().casefold()
    return bool(a) and a == b


def conflict_reasons(seeker: SeekerProfile, employer: EmployerProfile) -> list[str]:
    """Why this pair is flagged. Empty means they may rate each other."""
    reasons: list[str] = []
    if _same(seeker.device_id, employer.device_id):
        reasons.append("device_id")
    if _same(seeker.phone_prefix, employer.phone_prefix):
        reasons.append("phone_prefix")
    if _same(seeker.address_cluster, employer.address_cluster):
        reasons.append("address_cluster")
    return reasons


def scan_conflicts(db: Session) -> list[RelationshipConflict]:
    """Rebuild the desk queue from current profiles. Existing rows are updated, not duplicated."""
    seekers = list(db.scalars(select(SeekerProfile)).all())
    employers = list(db.scalars(select(EmployerProfile)).all())
    seen: set[tuple[int, int]] = set()
    rows: list[RelationshipConflict] = []
    for seeker in seekers:
        for employer in employers:
            reasons = conflict_reasons(seeker, employer)
            if not reasons:
                continue
            key = (seeker.user_id, employer.user_id)
            seen.add(key)
            row = db.scalar(
                select(RelationshipConflict).where(
                    RelationshipConflict.seeker_id == seeker.user_id,
                    RelationshipConflict.employer_id == employer.user_id,
                )
            )
            if row is None:
                row = RelationshipConflict(seeker_id=seeker.user_id, employer_id=employer.user_id)
                db.add(row)
            row.reasons = ",".join(reasons)
            row.label = "SIMULATED"
            rows.append(row)
    for stale in db.scalars(select(RelationshipConflict)).all():
        if (stale.seeker_id, stale.employer_id) not in seen:
            db.delete(stale)
    db.flush()
    return rows


def stamp_simulated_signals(db: Session) -> dict:
    """Fill simulated signals and plant three conflict pairs. People stay fake.

    The planted phone-prefix pair gets numbers that actually share 777001.
    Demo sign-in numbers are left alone: the first two seekers and the first employer.
    """
    seekers = list(db.scalars(select(SeekerProfile).order_by(SeekerProfile.user_id)).all())
    employers = list(db.scalars(select(EmployerProfile).order_by(EmployerProfile.user_id)).all())
    users = {user.id: user for user in db.scalars(select(User)).all()}
    for profile in [*seekers, *employers]:
        user = users.get(profile.user_id)
        profile.phone_prefix = prefix_of(user.phone) if user else ""
        profile.device_id = f"sim-device-{profile.user_id}"
        profile.address_cluster = f"cluster-{profile.user_id}"
    planted: dict[str, list[int] | None] = {"device_id": None, "phone_prefix": None, "address_cluster": None}
    if len(seekers) > 20 and len(employers) > 8:
        seekers[10].device_id = "SIM-DEVICE-4412"
        employers[4].device_id = "SIM-DEVICE-4412"
        planted["device_id"] = [seekers[10].user_id, employers[4].user_id]
        seeker_user = users[seekers[15].user_id]
        employer_user = users[employers[6].user_id]
        seeker_user.phone = "7770010015"
        employer_user.phone = "7770010006"
        seekers[15].phone_prefix = "777001"
        employers[6].phone_prefix = "777001"
        planted["phone_prefix"] = [seekers[15].user_id, employers[6].user_id]
        seekers[20].address_cluster = "thanjavur-ward-sim-8"
        employers[8].address_cluster = "thanjavur-ward-sim-8"
        planted["address_cluster"] = [seekers[20].user_id, employers[8].user_id]
    db.flush()
    return planted

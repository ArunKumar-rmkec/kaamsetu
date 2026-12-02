"""Optional Police Verified badge. A person asks, a desk reviewer decides.

There is no police API. The reference is a short note, not a certificate file.
Matching code does not read this table. The badge is display only.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, PoliceReview, User, utcnow

OPEN = "open"
APPROVED = "approved"
REJECTED = "rejected"
LABEL = "SIMULATED"
LABEL_EN = "Simulated · manual review · no police API · badge only, not a filter"
LABEL_TA = "உருவகம் · கைமுறை சரிபார்ப்பு · காவல் இணைப்பு இல்லை · பதக்கம் மட்டும், வடிகட்டி அல்ல"


class PoliceError(ValueError):
    pass


def request_review(db: Session, user: User, reference: str) -> PoliceReview:
    if user.role not in {"seeker", "employer"}:
        raise PoliceError("Seekers and employers can ask for the badge")
    cleaned = (reference or "").strip()
    if len(cleaned) < 4:
        raise PoliceError("Add a short note about the certificate. No file is uploaded.")
    existing = db.scalar(
        select(PoliceReview)
        .where(PoliceReview.user_id == user.id, PoliceReview.status.in_((OPEN, APPROVED)))
        .order_by(PoliceReview.id.desc())
    )
    if existing is not None:
        return existing
    row = PoliceReview(user_id=user.id, role=user.role, reference=cleaned[:200], status=OPEN, label=LABEL)
    db.add(row)
    db.flush()
    db.add(AuditLog(actor_id=user.id, action="police_requested", entity="police_review", entity_id=row.id, detail=LABEL))
    return row


def review(db: Session, official: User, review_id: int, status: str, note: str) -> PoliceReview:
    if official.role != "official":
        raise PoliceError("Only the district desk can review a badge")
    if status not in {APPROVED, REJECTED}:
        raise PoliceError("Approve or reject the badge")
    cleaned = (note or "").strip()
    if not cleaned:
        raise PoliceError("A note is required")
    row = db.get(PoliceReview, review_id)
    if row is None:
        raise PoliceError("Request not found")
    row.status = status
    row.reviewer_note = cleaned
    row.updated_at = utcnow()
    db.add(AuditLog(actor_id=official.id, action=f"police_{status}", entity="police_review", entity_id=row.id, detail=cleaned[:500]))
    db.flush()
    return row


def approved(db: Session, user_id: int) -> bool:
    row = db.scalar(select(PoliceReview.id).where(PoliceReview.user_id == user_id, PoliceReview.status == APPROVED))
    return row is not None


def clear_approved(db: Session, user_id: int) -> None:
    """Drop the badge when DigiLocker consent is withdrawn. The review row stays."""
    rows = db.scalars(select(PoliceReview).where(PoliceReview.user_id == user_id, PoliceReview.status == APPROVED)).all()
    for row in rows:
        row.status = "withdrawn"
        row.updated_at = utcnow()


def public_row(row: PoliceReview, name: str = "") -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "name": name,
        "role": row.role,
        "reference": row.reference,
        "status": row.status,
        "reviewer_note": row.reviewer_note,
        "label": LABEL,
        "label_en": LABEL_EN,
        "label_ta": LABEL_TA,
    }


def status_for(db: Session, user: User) -> dict:
    row = db.scalar(select(PoliceReview).where(PoliceReview.user_id == user.id).order_by(PoliceReview.id.desc()))
    if row is None:
        return {"status": "none", "verified": False, "label": LABEL, "label_en": LABEL_EN, "label_ta": LABEL_TA}
    payload = public_row(row, user.name)
    payload["verified"] = row.status == APPROVED
    return payload

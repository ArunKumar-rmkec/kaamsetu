"""Report a listing, an employer, or a seeker. The district desk reviews the queue."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, EmployerProfile, IntegrityReport, Job, Match, User, utcnow

REASONS = {
    "fake_listing": ("The listing does not look real", "பட்டியல் உண்மையாகத் தெரியவில்லை"),
    "unpaid_wages": ("Wages were not paid", "ஊதியம் வரவில்லை"),
    "harassment": ("Harassment or an unsafe workplace", "தொந்தரவு அல்லது பாதுகாப்பற்ற இடம்"),
    "shared_account": ("This looks like a shared or fake account", "இது பகிர்ந்த அல்லது போலி கணக்கு போல் உள்ளது"),
    "other": ("Another reason", "வேறு காரணம்"),
}

OPEN = "open"
REVIEWED = "reviewed"
ACTIONED = "actioned"


class ReportError(ValueError):
    pass


def file_report(
    db: Session,
    user: User,
    target_type: str,
    target_id: int,
    reason: str,
    note: str = "",
    match_id: int | None = None,
) -> IntegrityReport:
    if reason not in REASONS:
        raise ReportError("Pick a reason from the list")
    if target_type not in {"listing", "employer", "seeker"}:
        raise ReportError("A report names a listing, an employer, or a seeker")
    resolved = _authorize(db, user, target_type, int(target_id), match_id)
    row = IntegrityReport(
        reporter_id=user.id,
        reporter_role=user.role,
        target_type=target_type,
        target_id=resolved,
        reason=reason,
        note=(note or "").strip(),
        status=OPEN,
    )
    db.add(row)
    db.flush()
    _audit(db, user.id, "report_filed", "integrity_report", row.id, f"{target_type}:{resolved}:{reason}")
    return row


def list_reports(db: Session, status: str | None = None, target_type: str | None = None) -> list[IntegrityReport]:
    query = select(IntegrityReport).order_by(IntegrityReport.id.desc())
    if status:
        query = query.where(IntegrityReport.status == status)
    if target_type:
        query = query.where(IntegrityReport.target_type == target_type)
    return list(db.scalars(query).all())


def review_report(db: Session, official: User, report_id: int, status: str, note: str) -> IntegrityReport:
    if official.role != "official":
        raise ReportError("Only the district desk can review a report")
    if status not in {REVIEWED, ACTIONED}:
        raise ReportError("Mark the report reviewed or actioned")
    cleaned = (note or "").strip()
    if not cleaned:
        raise ReportError("A note is required")
    row = db.get(IntegrityReport, report_id)
    if row is None:
        raise ReportError("Report not found")
    if row.status == ACTIONED and status != ACTIONED:
        raise ReportError("An actioned report stays actioned")
    row.status = status
    row.reviewer_id = official.id
    row.reviewer_note = cleaned
    row.updated_at = utcnow()
    _audit(db, official.id, f"report_{status}", "integrity_report", row.id, cleaned)
    db.flush()
    return row


def report_public(row: IntegrityReport) -> dict:
    en, ta = REASONS.get(row.reason, (row.reason, row.reason))
    return {
        "id": row.id,
        "reporter_id": row.reporter_id,
        "reporter_role": row.reporter_role,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "reason": row.reason,
        "reason_en": en,
        "reason_ta": ta,
        "note": row.note,
        "status": row.status,
        "reviewer_note": row.reviewer_note,
        "created_at": row.created_at.isoformat() if row.created_at else "",
    }


def _authorize(db: Session, user: User, target_type: str, target_id: int, match_id: int | None) -> int:
    if user.role == "seeker" and target_type == "listing":
        match = db.scalar(select(Match).where(Match.seeker_id == user.id, Match.job_id == target_id))
        if match is None:
            raise ReportError("You can report a listing that was shown to you")
        return target_id
    if user.role == "seeker" and target_type == "employer":
        match = db.scalar(
            select(Match)
            .join(Job, Job.id == Match.job_id)
            .where(Match.seeker_id == user.id, Job.employer_id == target_id)
        )
        if match is None:
            raise ReportError("You can report an employer who was matched with you")
        return target_id
    if user.role == "employer" and target_type == "seeker":
        if match_id is None:
            raise ReportError("Pick the candidate card you are reporting")
        match = db.get(Match, match_id)
        job = db.get(Job, match.job_id) if match else None
        employer = db.get(EmployerProfile, user.id)
        if match is None or job is None or employer is None or job.employer_id != user.id:
            raise ReportError("That candidate is not on your job")
        return match.seeker_id
    raise ReportError("This report is not available for your role")


def _audit(db: Session, actor_id: int, action: str, entity: str, entity_id: int, detail: str) -> None:
    db.add(AuditLog(actor_id=actor_id, action=action, entity=entity, entity_id=entity_id, detail=detail[:500]))

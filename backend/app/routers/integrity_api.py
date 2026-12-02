"""Routes for reports, the integrity queue, the fairness v2 desk, and masked e-KYC."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, require_role, seeker_profile
from app.identity.digilocker import KycError, public_kyc, start_kyc, withdraw_kyc
from app.integrity.desk import fairness_v2
from app.integrity.police import PoliceError, public_row as police_public, request_review, review as review_police, status_for
from app.integrity.reports import REASONS, ReportError, file_report, list_reports, report_public, review_report
from app.integrity.signals import scan_conflicts
from app.models import EmployerProfile, PoliceReview, RelationshipConflict, SeekerProfile, User
from app.services.tier_service import TIER_LABEL

router = APIRouter(prefix="/api")


def _db():
    yield from get_db()


class ReportIn(BaseModel):
    target_type: str
    target_id: int = 0
    match_id: int | None = None
    reason: str
    note: str = ""


class ReviewIn(BaseModel):
    status: str
    note: str = ""


class KycIn(BaseModel):
    consent: bool
    year_of_birth: int = Field(ge=1940, le=2015)


class PoliceIn(BaseModel):
    reference: str = ""


class PoliceReviewIn(BaseModel):
    status: str
    note: str = ""


@router.post("/reports")
def create_report(body: ReportIn, user: User = Depends(current_user), db: Session = Depends(_db)):
    try:
        row = file_report(db, user, body.target_type, body.target_id, body.reason, body.note, body.match_id)
    except ReportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    return {"report": report_public(row), "reasons": _reason_catalog()}


@router.get("/reports/reasons")
def report_reasons():
    return {"reasons": _reason_catalog()}


@router.get("/officials/integrity")
def officials_integrity(
    status: str | None = None,
    target_type: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(_db),
):
    require_role(user, "official")
    rows = list_reports(db, status=status or None, target_type=target_type or None)
    conflicts = list(db.scalars(select(RelationshipConflict).order_by(RelationshipConflict.id)).all())
    return {
        "label": "SIMULATED",
        "fairness_v2": fairness_v2(db),
        "reports": [report_public(row) for row in rows],
        "conflicts": [_conflict_public(db, row) for row in conflicts],
        "police": [_police_named(db, row) for row in db.scalars(select(PoliceReview).order_by(PoliceReview.id.desc())).all()],
        "reasons": _reason_catalog(),
    }


@router.post("/officials/conflicts/scan")
def officials_scan(user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "official")
    rows = scan_conflicts(db)
    db.commit()
    return {"label": "SIMULATED", "conflicts": len(rows)}


@router.post("/officials/reports/{report_id}")
def officials_review(report_id: int, body: ReviewIn, user: User = Depends(current_user), db: Session = Depends(_db)):
    try:
        row = review_report(db, user, report_id, body.status, body.note)
    except ReportError as exc:
        status = 404 if str(exc) == "Report not found" else 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    db.commit()
    return {"report": report_public(row)}


@router.get("/police-verification")
def police_status(user: User = Depends(current_user), db: Session = Depends(_db)):
    return status_for(db, user)


@router.post("/police-verification")
def police_request(body: PoliceIn, user: User = Depends(current_user), db: Session = Depends(_db)):
    try:
        row = request_review(db, user, body.reference)
    except PoliceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    return status_for(db, user)


@router.post("/officials/police/{review_id}")
def officials_police(review_id: int, body: PoliceReviewIn, user: User = Depends(current_user), db: Session = Depends(_db)):
    try:
        row = review_police(db, user, review_id, body.status, body.note)
    except PoliceError as exc:
        status = 404 if str(exc) == "Request not found" else 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    db.commit()
    return {"review": _police_named(db, row)}


@router.get("/seekers/kyc")
def seeker_kyc(user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "seeker")
    profile = seeker_profile(db, user)
    return public_kyc(profile)


@router.post("/seekers/kyc")
def seeker_kyc_start(body: KycIn, user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "seeker")
    profile = seeker_profile(db, user)
    try:
        result = start_kyc(db, user, profile, body.consent, body.year_of_birth)
    except KycError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    return result


@router.post("/seekers/kyc/withdraw")
def seeker_kyc_withdraw(user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "seeker")
    profile = seeker_profile(db, user)
    result = withdraw_kyc(db, user, profile)
    db.commit()
    return result


def _police_named(db: Session, row: PoliceReview) -> dict:
    person = db.get(User, row.user_id)
    return police_public(row, person.name if person else "")


def _reason_catalog() -> list[dict]:
    return [{"code": code, "en": en, "ta": ta} for code, (en, ta) in REASONS.items()]


def _conflict_public(db: Session, row: RelationshipConflict) -> dict:
    seeker_user = db.get(User, row.seeker_id)
    employer = db.get(EmployerProfile, row.employer_id)
    seeker = db.get(SeekerProfile, row.seeker_id)
    return {
        "id": row.id,
        "seeker_id": row.seeker_id,
        "employer_id": row.employer_id,
        "seeker_name": seeker_user.name if seeker_user else "",
        "employer_name": employer.company_name if employer else "",
        "reasons": row.reasons.split(",") if row.reasons else [],
        "phone_prefix": seeker.phone_prefix if seeker and "phone_prefix" in (row.reasons or "") else "",
        "tier": employer.tier if employer is not None else None,
        "tier_label": TIER_LABEL.get(employer.tier, "") if employer is not None and employer.tier is not None else "",
        "label": row.label or "SIMULATED",
    }

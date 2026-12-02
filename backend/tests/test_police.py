"""Police Verified is a badge from a manual queue. Matching never reads it."""

from __future__ import annotations

import inspect

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.integrity.police import request_review, review
from app.models import Base, EmployerProfile, SeekerProfile, User
from app.scoring.fit import passes_hard_filters


def _db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    seeker = User(role="seeker", phone="9111111111", name="Kavya", token="s")
    employer = User(role="employer", phone="9222222222", name="Annamalai", token="e")
    official = User(role="official", phone="9333333333", name="Desk", token="o")
    session.add_all([seeker, employer, official])
    session.flush()
    session.add(SeekerProfile(user_id=seeker.id, badges_json="[]"))
    session.add(EmployerProfile(user_id=employer.id, company_name="Shop", trust_score=70))
    session.flush()
    session.info["ids"] = {"seeker": seeker, "employer": employer, "official": official}
    return session


def test_badge_is_manual_and_not_a_matching_filter():
    db = _db()
    ids = db.info["ids"]
    row = request_review(db, ids["seeker"], "SIMULATED certificate reference")
    assert row.status == "open"
    assert row.label == "SIMULATED"
    trust_before = db.get(EmployerProfile, ids["employer"].id).trust_score
    skill_before = db.get(SeekerProfile, ids["seeker"].id).skill_mu
    approved = review(db, ids["official"], row.id, "approved", "Desk looked at the note. No police system was called.")
    assert approved.status == "approved"
    assert db.get(EmployerProfile, ids["employer"].id).trust_score == trust_before
    assert db.get(SeekerProfile, ids["seeker"].id).skill_mu == skill_before
    source = inspect.getsource(passes_hard_filters)
    assert "police" not in source
    from app.services import matching_service

    assert "police" not in inspect.getsource(matching_service)


def test_employer_can_ask_and_a_rejection_is_not_a_badge():
    db = _db()
    ids = db.info["ids"]
    row = request_review(db, ids["employer"], "SIMULATED shop certificate note")
    rejected = review(db, ids["official"], row.id, "rejected", "The note is not enough.")
    assert rejected.status == "rejected"
    from app.integrity.police import approved

    assert approved(db, ids["employer"].id) is False
    assert approved(db, ids["seeker"].id) is False

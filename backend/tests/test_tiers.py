"""Tier ladder: a trust prior and a badge. Never a reason to drop a seeker. No register number kept."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.models import Anchor, Base, EmployerProfile, User, Vouch
from app.scoring.fit import passes_hard_filters
from app.scoring.trust import tier_prior
from app.services.tier_service import TierError, apply_tier, check_posting, record_vouch, revoke_vouch, shape_ok


def test_tier_prior_rises_and_stays_a_prior():
    low, _ = tier_prior(0)
    mid, _ = tier_prior(1)
    high, _ = tier_prior(2)
    assert low < mid < high
    assert tier_prior(9) == (2.0, 2.0)


def test_apply_tier_drops_any_register_number():
    profile = EmployerProfile(user_id=1, company_name="Shop", gstin="33AABCU9603R1ZM", udyam="UDYAM-TN-07-0012345", epfo_id="CB/CBE/1234567")
    record = apply_tier(profile, 2)
    blob = json.dumps(record)
    assert profile.gstin == ""
    assert profile.udyam == ""
    assert profile.epfo_id == ""
    assert "33AABCU9603R1ZM" not in blob
    assert "UDYAM-TN-07-0012345" not in blob
    assert record["banner"] == "Simulated"
    assert "not tax" in record["notice"]


def test_tier_zero_requires_trial_days_and_does_not_mention_seekers():
    check_posting(0, 2, 2, 0)
    with pytest.raises(TierError) as raised:
        check_posting(0, 0, 2, 0)
    assert "seeker" not in str(raised.value).lower()
    with pytest.raises(TierError):
        check_posting(0, 1, 2, 2)


def test_tier_is_not_a_seeker_filter():
    seeker = {"consent": True, "onboarding_complete": True, "night_ok": False, "max_commute_km": 20}
    job = {
        "night_required": False,
        "lodging_provided": False,
        "verification_status": "passed",
        "status": "open",
        "openings": 1,
        "filled": 0,
        "employer_verified": True,
        "tier": 0,
    }
    assert passes_hard_filters(seeker, job, 4, True)[0] is True
    job["tier"] = 2
    assert passes_hard_filters(seeker, job, 40, True, geo_exclusions=False)[0] is True


def test_simulated_shapes():
    assert shape_ok("udyam", "UDYAM-TN-07-0012345") is True
    assert shape_ok("udyam", "NOT-A-UDYAM") is False
    assert shape_ok("gst", "33AABCU9603R1ZM") is True
    assert shape_ok("epfo", "CB/CBE/1234567") is True
    assert shape_ok("gst", "") is False


def test_vouch_is_logged_under_the_named_person():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    user = User(role="employer", phone="9000000099", name="Murugan", token="t")
    db.add(user)
    db.flush()
    profile = EmployerProfile(user_id=user.id, company_name="Murugan Stores", gstin="33AABCU9603R1ZM")
    anchor = Anchor(name="Thanjavur Government ITI", kind="iti", district_id="thanjavur")
    db.add_all([profile, anchor])
    db.flush()
    record_vouch(db, profile, anchor, "Selvi, instructor", "Knows the shop")
    apply_tier(profile, 0)
    db.commit()
    row = db.scalar(select(Vouch))
    assert row is not None
    assert row.voucher_name == "Selvi, instructor"
    assert row.anchor_id == anchor.id
    assert profile.gstin == ""
    assert "33AABCU" not in (profile.verification_json or "")
    revoke_vouch(db, row, "Desk check failed")
    db.commit()
    assert row.revoked is True
    assert row.revoked_at is not None
    assert profile.verified is False
    assert profile.tier is None
    db.close()


def test_health_reports_sqlite_haversine_and_mocks():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        body = client.get("/api/health").json()
    assert body["database"] == "sqlite"
    assert body["distance"] == "haversine"
    assert body["solver"] == "ortools"
    assert body["mocks"]["api_setu"] == "simulated"
    assert "test mode" in body["mocks"]["trial_payments"]

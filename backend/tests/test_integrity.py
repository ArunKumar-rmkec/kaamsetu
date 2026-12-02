"""Integrity flags, rating weights, the report queue, masked e-KYC, and desk v2."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.identity.digilocker import mock_envelope, parse_ekyc, public_kyc, start_kyc, withdraw_kyc
from app.integrity.desk import fairness_v2
from app.integrity.reports import file_report, list_reports, review_report
from app.integrity.signals import conflict_reasons, prefix_of, scan_conflicts
from app.integrity.weights import weights_for_pair
from app.models import (
    AuditLog,
    Base,
    EmployerProfile,
    Hire,
    IntegrityReport,
    Job,
    JobSkill,
    KycConsent,
    Match,
    RelationshipConflict,
    SeekerProfile,
    Trial,
    User,
)
from app.scoring.glicko import update as glicko_update
from app.scoring.trust import apply_feedback
from app.services.trial_service import accept, advance_day, fund_and_start, open_offer, rate


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _pair(db, **seeker_kw):
    seeker_user = User(role="seeker", phone="9000001111", name="Kavya", token="s")
    employer_user = User(role="employer", phone="9000002222", name="Annamalai", token="e")
    official = User(role="official", phone="9000003333", name="Desk", token="o")
    db.add_all([seeker_user, employer_user, official])
    db.flush()
    seeker = SeekerProfile(
        user_id=seeker_user.id,
        district_id="thanjavur",
        consent=True,
        onboarding_complete=True,
        skill_mu=1500,
        skill_rd=200,
        potential=40,
        potential_p00=36,
        potential_p01=0,
        potential_p11=1,
        badges_json="[]",
        **seeker_kw,
    )
    employer = EmployerProfile(
        user_id=employer_user.id,
        company_name="Annamalai Textiles",
        district_id="thanjavur",
        verified=True,
        trust_alpha=8,
        trust_beta=2,
        trust_alpha0=8,
        trust_beta0=2,
        trust_score=80,
    )
    db.add_all([seeker, employer])
    job = Job(
        employer_id=employer_user.id,
        title="Trial seat",
        district_id="thanjavur",
        salary_min=12000,
        salary_max=14000,
        trial_days=1,
        trial_daily_wage=500,
        verification_status="passed",
        status="open",
    )
    db.add(job)
    db.flush()
    db.add(JobSkill(job_id=job.id, code="8152.02", min_level=2, required=True))
    match = Match(seeker_id=seeker_user.id, job_id=job.id, status="accepted", ring=1, first_time=True)
    db.add(match)
    db.flush()
    return {
        "seeker_user": seeker_user,
        "employer_user": employer_user,
        "official": official,
        "seeker": seeker,
        "employer": employer,
        "job": job,
        "match": match,
    }


def test_prefix_is_six_digits_and_blanks_do_not_match():
    assert prefix_of("9840011104") == "984001"
    assert prefix_of("+91 98400 11104") == "984001"
    assert prefix_of("123") == ""
    db = _session()
    ids = _pair(db)
    assert conflict_reasons(ids["seeker"], ids["employer"]) == []


def test_three_signals_flag_a_pair_and_scan_stores_them():
    db = _session()
    ids = _pair(db)
    ids["seeker"].device_id = "SIM-DEVICE-4412"
    ids["employer"].device_id = "SIM-DEVICE-4412"
    assert conflict_reasons(ids["seeker"], ids["employer"]) == ["device_id"]
    ids["seeker"].device_id = ""
    ids["employer"].device_id = ""
    ids["seeker"].phone_prefix = "777001"
    ids["employer"].phone_prefix = "777001"
    assert "phone_prefix" in conflict_reasons(ids["seeker"], ids["employer"])
    ids["seeker"].phone_prefix = ""
    ids["employer"].phone_prefix = ""
    ids["seeker"].address_cluster = "Thanjavur-Ward-Sim-8"
    ids["employer"].address_cluster = "thanjavur-ward-sim-8"
    assert conflict_reasons(ids["seeker"], ids["employer"]) == ["address_cluster"]
    rows = scan_conflicts(db)
    assert len(rows) == 1
    assert db.scalar(select(RelationshipConflict)).label == "SIMULATED"


def test_conflict_pair_ratings_do_not_move_scores():
    db = _session()
    ids = _pair(db)
    ids["seeker"].device_id = ids["employer"].device_id = "SIM-DEVICE-4412"
    weight = weights_for_pair(db, ids["seeker"], ids["employer"])
    assert weight.excluded is True
    assert weight.employer_on_seeker == 0
    assert weight.seeker_on_employer == 0
    trial = _run_trial(db, ids, seeker_stars=1, employer_stars=5)
    assert trial.scores_applied is True
    assert trial.rating_weight_note.startswith("excluded:")
    assert ids["seeker"].skill_mu == 1500
    assert ids["employer"].trust_alpha == 8


def test_low_trust_and_new_or_flagged_seekers_count_less():
    full_mu, full_rd = glicko_update(1500, 200, 1560, 70, 1.0, weight=1.0)
    half_mu, half_rd = glicko_update(1500, 200, 1560, 70, 1.0, weight=0.5)
    assert abs(half_mu - 1500) < abs(full_mu - 1500)
    assert half_rd > full_rd
    assert apply_feedback(2, 2, 5, weight=1)[0] == 3
    assert apply_feedback(2, 2, 5, weight=0.5)[0] == 2.5
    assert apply_feedback(2, 2, 1, weight=0) == (2, 2)

    db = _session()
    ids = _pair(db)
    ids["employer"].trust_score = 40
    low = weights_for_pair(db, ids["seeker"], ids["employer"])
    assert low.employer_on_seeker == 0.5
    assert low.seeker_on_employer == 1.0

    ids["employer"].trust_score = 80
    ids["seeker"].skill_rd = 350
    new = weights_for_pair(db, ids["seeker"], ids["employer"])
    assert new.seeker_on_employer == 0.5

    ids["seeker"].skill_rd = 200
    db.add(
        IntegrityReport(
            reporter_id=ids["employer_user"].id,
            reporter_role="employer",
            target_type="seeker",
            target_id=ids["seeker_user"].id,
            reason="shared_account",
            status="open",
        )
    )
    db.flush()
    flagged = weights_for_pair(db, ids["seeker"], ids["employer"])
    assert flagged.seeker_on_employer == 0.5

    ids["seeker"].skill_rd = 350
    both = weights_for_pair(db, ids["seeker"], ids["employer"])
    assert both.seeker_on_employer == 0.25


def test_low_trust_trial_moves_skill_less_than_a_full_rating():
    db = _session()
    full = _pair(db)
    moved = _run_trial(db, full, seeker_stars=5, employer_stars=5)
    assert moved.rating_weight_employer == 1
    full_mu = full["seeker"].skill_mu

    db2 = _session()
    low = _pair(db2)
    low["employer"].trust_score = 40
    _run_trial(db2, low, seeker_stars=5, employer_stars=5)
    assert low["seeker"].skill_mu != 1500
    assert abs(low["seeker"].skill_mu - 1500) < abs(full_mu - 1500)


def test_report_queue_filters_review_and_audit():
    db = _session()
    ids = _pair(db)
    filed = file_report(db, ids["seeker_user"], "listing", ids["job"].id, "fake_listing", "Video looks wrong")
    file_report(db, ids["seeker_user"], "employer", ids["employer_user"].id, "unpaid_wages", "")
    seeker_report = file_report(
        db,
        ids["employer_user"],
        "seeker",
        0,
        "shared_account",
        "Same phone shop",
        match_id=ids["match"].id,
    )
    assert seeker_report.target_id == ids["seeker_user"].id
    assert len(list_reports(db, status="open")) == 3
    assert len(list_reports(db, target_type="listing")) == 1
    with pytest.raises(Exception):
        file_report(db, ids["seeker_user"], "listing", 99999, "fake_listing")
    reviewed = review_report(db, ids["official"], filed.id, "reviewed", "Checked the video tags.")
    assert reviewed.status == "reviewed"
    assert reviewed.reviewer_note == "Checked the video tags."
    with pytest.raises(Exception):
        review_report(db, ids["official"], filed.id, "actioned", "  ")
    audit = db.scalars(select(AuditLog).where(AuditLog.entity == "integrity_report")).all()
    assert any(row.action == "report_reviewed" for row in audit)
    assert any(row.action == "report_filed" for row in audit)


def test_masked_kyc_stores_no_full_aadhaar_and_withdrawal_clears_it():
    db = _session()
    ids = _pair(db)
    raw = mock_envelope("Kavya Ramasamy", 2007, ids["seeker_user"].id)
    assert len(raw["uid"]) == 12
    parsed = parse_ekyc(raw)
    assert parsed["masked_aadhaar"].startswith("XXXX-XXXX-")
    assert raw["uid"] not in json.dumps(parsed)
    assert "poa" not in parsed and "Pht" not in parsed
    with pytest.raises(Exception):
        start_kyc(db, ids["seeker_user"], ids["seeker"], False, 2007)
    stored = start_kyc(db, ids["seeker_user"], ids["seeker"], True, 2007)
    assert stored["label"] == "Simulated DigiLocker"
    assert stored["masked_aadhaar"].count("X") == 8
    blob = json.dumps(public_kyc(ids["seeker"])) + ids["seeker"].kyc_masked + ids["seeker"].kyc_name + ids["seeker"].kyc_txn
    assert raw["uid"] not in blob
    assert db.scalar(select(KycConsent).where(KycConsent.action == "grant")) is not None
    assert "id_verified" in ids["seeker"].badges_json
    cleared = withdraw_kyc(db, ids["seeker_user"], ids["seeker"])
    assert cleared["verified"] is False
    assert ids["seeker"].kyc_masked == ""
    assert "id_verified" not in ids["seeker"].badges_json
    assert db.scalar(select(KycConsent).where(KycConsent.action == "withdraw")) is not None


def test_kyc_withdraw_removes_the_police_verified_badge():
    from app.integrity.police import approved, request_review, review

    db = _session()
    ids = _pair(db)
    row = request_review(db, ids["seeker_user"], "SIMULATED certificate reference")
    review(db, ids["official"], row.id, "approved", "Desk looked at the note.")
    assert approved(db, ids["seeker_user"].id) is True
    start_kyc(db, ids["seeker_user"], ids["seeker"], True, 2007)
    cleared = withdraw_kyc(db, ids["seeker_user"], ids["seeker"])
    assert cleared["masked_aadhaar"] == ""
    assert cleared["verified"] is False
    assert approved(db, ids["seeker_user"].id) is False
    assert row.status == "withdrawn"
    assert db.scalar(select(KycConsent).where(KycConsent.action == "withdraw")) is not None


def test_fairness_v2_counts_rows_and_leaves_missing_sources_empty():
    db = _session()
    ids = _pair(db)
    ids["seeker"].exposure = 2
    ids["employer"].tier = 0
    other = SeekerProfile(
        user_id=ids["official"].id,
        district_id="thanjavur",
        exposure=0,
        skill_mu=1500,
        skill_rd=350,
        badges_json="[]",
    )
    db.add(other)
    db.add(
        Match(
            seeker_id=ids["official"].id,
            job_id=ids["job"].id,
            status="allocated",
            ring=2,
            first_time=False,
        )
    )
    db.add(
        Hire(
            match_id=ids["match"].id,
            seeker_id=ids["seeker_user"].id,
            job_id=ids["job"].id,
            employer_id=ids["employer_user"].id,
            week_hired=1,
        )
    )
    db.add(
        Trial(
            match_id=ids["match"].id,
            seeker_id=ids["seeker_user"].id,
            job_id=ids["job"].id,
            employer_id=ids["employer_user"].id,
            state="rated",
        )
    )
    db.flush()
    snap = fairness_v2(db)
    assert snap["label"] == "SIMULATED"
    assert snap["rings"]["matches"][1] == 1
    assert snap["rings"]["matches"][2] == 1
    assert snap["fresher_share"]["match_count"] == 1
    assert snap["fresher_share"]["hire_count"] == 1
    assert snap["fresher_share"]["hires"] == 1
    assert snap["exposure_gini"] > 0
    assert snap["tiers"]["present"] is True
    assert snap["tiers"]["rows"][0]["tier"] == "0"
    assert snap["tiers"]["rows"][0]["count"] == 1
    assert snap["reach_out"]["rate"] is None
    assert snap["reach_out"]["calls"] == 0
    assert snap["trials"]["by_state"]["rated"] == 1
    assert snap["integrity"]["conflicts"] == 0


def _run_trial(db, ids, seeker_stars: int, employer_stars: int) -> Trial:
    trial = open_offer(db, ids["match"], ids["job"])
    accept(db, trial, ids["seeker_user"].id)
    fund_and_start(db, trial, ids["employer_user"].id, "UPI-TEST-500")
    advance_day(db, trial)
    rate(db, trial, "seeker", seeker_stars, "note")
    rate(db, trial, "employer", employer_stars, "note")
    return trial

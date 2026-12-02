"""Trial-day state machine. Scores move only after both sides rate. Payment is test mode."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.models import Base, ConsentEvent, EmployerProfile, Job, JobSkill, Match, SeekerProfile, Trial, User
from app.services.trial_service import (
    TrialError,
    accept,
    advance_day,
    cancel,
    fund_and_start,
    no_show,
    open_offer,
    rate,
    view,
)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    seeker_user = User(role="seeker", phone="9000000001", name="Kavya", token="seeker-token")
    employer_user = User(role="employer", phone="9000000002", name="Annamalai", token="employer-token")
    session.add_all([seeker_user, employer_user])
    session.flush()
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
        hired_before=False,
        badges_json="[]",
    )
    employer = EmployerProfile(
        user_id=employer_user.id,
        company_name="Annamalai Textiles",
        district_id="thanjavur",
        verified=True,
        trust_alpha=2,
        trust_beta=2,
        trust_alpha0=2,
        trust_beta0=2,
        trust_score=50,
    )
    session.add_all([seeker, employer])
    job = Job(
        employer_id=employer_user.id,
        title="Paid trial stitching seat",
        district_id="thanjavur",
        salary_min=12000,
        salary_max=14000,
        trial_days=2,
        trial_daily_wage=600,
        verification_status="passed",
        status="open",
    )
    session.add(job)
    session.flush()
    session.add(JobSkill(job_id=job.id, code="8152.02", min_level=2, required=True))
    match = Match(seeker_id=seeker_user.id, job_id=job.id, status="accepted")
    session.add(match)
    session.flush()
    session.info["ids"] = {"seeker": seeker_user.id, "employer": employer_user.id, "match": match.id, "job": job.id}
    yield session
    session.close()


def _ids(db):
    return db.info["ids"]


def test_full_cycle_rates_both_sides_and_updates_scores(db):
    ids = _ids(db)
    match = db.get(Match, ids["match"])
    job = db.get(Job, ids["job"])
    trial = open_offer(db, match, job)
    assert trial.state == "proposed"
    assert trial.payment_mode == "test"
    accept(db, trial, ids["seeker"])
    assert db.scalar(select(ConsentEvent).where(ConsentEvent.action == "trial_accept")) is not None
    with pytest.raises(TrialError):
        fund_and_start(db, trial, ids["employer"], "upi")
    fund_and_start(db, trial, ids["employer"], "UPI-TEST-600")
    assert trial.state == "in_progress"
    assert trial.wage_status == "held"
    assert "TEST MODE" in trial.payment_label
    advance_day(db, trial)
    assert trial.state == "in_progress"
    advance_day(db, trial)
    assert trial.state == "completed"
    hidden = view(trial, "employer")
    rate(db, trial, "seeker", 5, "Paid on time.")
    assert view(trial, "employer")["their_rating"] is None
    assert hidden["their_rating"] is None
    seeker = db.get(SeekerProfile, ids["seeker"])
    employer = db.get(EmployerProfile, ids["employer"])
    mu_before = seeker.skill_mu
    alpha_before = employer.trust_alpha
    rate(db, trial, "employer", 4, "Learned the machine.")
    assert trial.state == "rated"
    assert trial.ratings_revealed is True
    assert trial.scores_applied is True
    assert trial.wage_status == "released"
    assert seeker.skill_mu != mu_before
    assert employer.trust_alpha > alpha_before
    assert view(trial, "seeker")["their_rating"] == 4


def test_cancel_does_not_move_scores(db):
    ids = _ids(db)
    match = db.get(Match, ids["match"])
    job = db.get(Job, ids["job"])
    trial = open_offer(db, match, job)
    seeker = db.get(SeekerProfile, ids["seeker"])
    mu = seeker.skill_mu
    cancel(db, trial, "Changed my mind")
    assert trial.state == "cancelled"
    assert seeker.skill_mu == mu
    assert trial.scores_applied is False
    with pytest.raises(TrialError):
        fund_and_start(db, trial, ids["employer"], "UPI-TEST-600")


def test_no_show_does_not_move_scores(db):
    ids = _ids(db)
    match = db.get(Match, ids["match"])
    job = db.get(Job, ids["job"])
    trial = open_offer(db, match, job)
    accept(db, trial, ids["seeker"])
    fund_and_start(db, trial, ids["employer"], "UPI-TEST-600")
    seeker = db.get(SeekerProfile, ids["seeker"])
    mu = seeker.skill_mu
    no_show(db, trial, "employer")
    assert trial.state == "no_show"
    assert trial.wage_status == "void"
    assert trial.scores_applied is False
    assert seeker.skill_mu == mu
    with pytest.raises(TrialError):
        rate(db, trial, "employer", 5, "Too late")

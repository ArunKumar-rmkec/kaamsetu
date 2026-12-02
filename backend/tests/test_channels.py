"""Consent, keypad, extraction, and IVR. No network and no model."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

import app.channels.models  # noqa: F401  — register channel tables before create_all
import app.channels.registry  # noqa: F401
from app.agents.orchestrator import AGENTS
from app.channels.adapters import call_adapter_name, dial_call
from app.channels.apply import ChannelError, apply_consented
from app.channels.chat import converse
from app.channels.extract import extract_message, extract_rules, merge_extraction, next_action
from app.channels.ivr import advance, start_missed
from app.channels.models import ChannelConsent
from app.channels.policy import (
    call_blockers,
    in_quiet_hours,
    ivr_key_effect,
    jobless_days,
    past_long_wait,
    reach_key_effect,
    reduce_ivr,
)
from app.channels.reach import answer_call, press_key, scan_automatic, trigger_call
from app.channels.scripts import call_scripts, employer_tier
from app.models import Base, EmployerProfile, Job, Match, SeekerProfile, SeekerSkill, User

NOW = datetime(2026, 12, 2, 4, 30, tzinfo=timezone.utc)  # 10:00 Asia/Kolkata
NIGHT = datetime(2026, 12, 2, 17, 0, tzinfo=timezone.utc)  # 22:30 Asia/Kolkata


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(
        "app.channels.reach.dial_call",
        lambda *_args, **_kwargs: {
            "mode": "simulated",
            "label": "Simulated call",
            "live": False,
            "provider_sid": "",
            "note": "test",
        },
    )
    monkeypatch.setattr(
        "app.channels.chat.send_whatsapp",
        lambda *_args, **_kwargs: {
            "mode": "simulated",
            "label": "Simulated WhatsApp",
            "live": False,
            "note": "test",
        },
    )
    monkeypatch.setattr(
        "app.channels.chat.bhashini_tts",
        lambda *_a, **_k: {"path": "browser", "ok": False, "live_verified": False, "note": "test"},
    )
    monkeypatch.setattr("app.channels.extract.llm_configured", lambda: False)
    monkeypatch.setattr("app.agents.taxonomy.llm_configured", lambda: False)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    seeker_user = User(
        role="seeker",
        phone="9000000091",
        name="Selvi",
        token="seeker-token",
        created_at=NOW - timedelta(days=120),
    )
    employer_user = User(role="employer", phone="9000000092", name="Annamalai", token="employer-token")
    session.add_all([seeker_user, employer_user])
    session.flush()
    seeker = SeekerProfile(
        user_id=seeker_user.id,
        district_id="thanjavur",
        consent=False,
        onboarding_complete=True,
        skill_mu=1500,
        skill_rd=350,
        potential=40,
        priority_radius_km=5,
        hired_before=False,
    )
    employer = EmployerProfile(
        user_id=employer_user.id,
        company_name="Annamalai Textiles",
        district_id="thanjavur",
        verified=True,
        trust_score=50,
        verification_json="{}",
    )
    session.add_all([seeker, employer])
    job = Job(
        employer_id=employer_user.id,
        title="Sewing machine seat",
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
    session.add(SeekerSkill(user_id=seeker_user.id, code="7533.01", level=2, source="self"))
    match = Match(
        seeker_id=seeker_user.id,
        job_id=job.id,
        status="allocated",
        ring=1,
        distance_km=6,
        final_score=0.8,
    )
    session.add(match)
    session.flush()
    session.info["ids"] = {
        "seeker": seeker_user.id,
        "employer": employer_user.id,
        "match": match.id,
        "job": job.id,
    }
    yield session
    session.close()


def _ids(db):
    return db.info["ids"]


def test_reach_key_and_ivr_key_meanings():
    assert reach_key_effect("1") == "apply"
    assert reach_key_effect("2") == "decline"
    assert reach_key_effect("9") == "decline"
    assert reach_key_effect("") == "invalid"
    assert ivr_key_effect("1") == "repeat"
    assert ivr_key_effect("2") == "matches"
    assert ivr_key_effect("3") == "apply"
    assert ivr_key_effect("9") == "desk"
    assert ivr_key_effect("4") == "repeat"
    assert reduce_ivr("idle", "missed") == ("missed", "ack_missed")
    assert reduce_ivr("missed", "callback") == ("callback", "ring")
    assert reduce_ivr("callback", "answer") == ("menu", "menu")
    assert reduce_ivr("menu", "3")[1] == "apply"
    assert reduce_ivr("callback", "3")[1] == "rejected"


def test_long_wait_and_quiet_hours():
    assert past_long_wait(90) is True
    assert past_long_wait(89) is False
    assert jobless_days(NOW - timedelta(days=10), NOW, has_active_hire=False) == 10
    assert jobless_days(NOW - timedelta(days=200), NOW, has_active_hire=True) is None
    assert in_quiet_hours(NIGHT) is True
    assert in_quiet_hours(NOW) is False
    assert in_quiet_hours(datetime(2026, 12, 2, 1, 30, tzinfo=timezone.utc)) is True  # 07:00 IST
    row = {
        "has_active_hire": False,
        "match_status": "allocated",
        "ring": 1,
        "phone": "9000000091",
        "calls_last_7d": 0,
        "jobless_days": 10,
        "quiet_hours": False,
    }
    assert "under_threshold" in call_blockers(row, "automatic")
    assert call_blockers(row, "cue") == []
    assert "demo_protected" in call_blockers({**row, "phone": "9840011104", "jobless_days": 120}, "force")


def test_fallback_extraction_and_llm_cannot_consent():
    jobs = extract_rules("what jobs near me")
    assert jobs["intent"] == "jobs"
    assert jobs["source"] == "rules"
    assert jobs["used_llm"] is False
    assert extract_rules("எனக்கு அருகில் என்ன வேலை")["intent"] == "jobs"
    trial = extract_rules("what is a trial day")
    assert trial["intent"] == "trial"
    assert extract_rules("சோதனை நாள் என்றால் என்ன")["intent"] == "trial"
    assert extract_rules("explain my skill score")["intent"] == "scores"
    assert extract_rules("திறன் மதிப்பெண் என்ன")["intent"] == "scores"
    profile = extract_rules("My village is Peravurani and my radius is 10 km. Wage ₹14000. I can stitch.")
    assert profile["intent"] == "profile"
    assert profile["place_id"] == "peravurani"
    assert profile["radius_km"] == 10
    assert profile["wage"] == 14000
    assert any(item["code"] == "7533.01" for item in profile["skill_codes"])
    assert extract_rules("என் கிராமம் பேராவூரணி. ஆரம் 10 கிமீ.")["place_id"] == "peravurani"
    assert extract_rules("apply")["intent"] == "apply"
    assert extract_rules("விண்ணப்பி")["intent"] == "apply"
    assert extract_rules("yes")["intent"] == "consent_yes"
    assert extract_rules("ஆம்")["intent"] == "consent_yes"
    assert extract_message("what jobs near me")["source"] == "rules"
    poisoned = merge_extraction(
        extract_rules("hello"),
        {"intent": "apply", "consent": "yes", "explanation": "I applied for you."},
    )
    assert poisoned["intent"] == "help"
    assert next_action(poisoned, None) != "apply"
    assert next_action(extract_rules("apply"), None) == "ask_apply"
    assert next_action(extract_rules("yes"), {"kind": "apply", "match_id": 1}) == "apply"
    assert next_action(extract_rules("yes"), None) == "yes_without_pending"
    assert next_action(extract_rules("no"), {"kind": "apply", "match_id": 1}) == "decline_pending"


def test_call_script_includes_facts_and_tier_only_when_present():
    facts = {
        "seeker_name": "Selvi",
        "title": "Sewing machine seat",
        "company": "Annamalai Textiles",
        "ring": 1,
        "distance_km": 6,
        "salary_min": 12000,
        "salary_max": 14000,
        "trial_days": 2,
        "trial_daily_wage": 600,
        "tier": None,
        "trust_band": "Building",
    }
    tamil, english = call_scripts(facts)
    assert "Ring 1" in english and "6 km" in english and "12000" in english
    assert "2 day" in english and "no real money" in english
    assert "Employer tier" not in english
    assert "Employer Trust" in english
    assert "வளையம் 1" in tamil
    assert "ஒப்புதல்" in tamil
    facts["tier"] = "Tier 0 · Local Vouched"
    _, english = call_scripts(facts)
    assert "Tier 0 · Local Vouched" in english
    assert employer_tier(SimpleNamespace(verification_json='{"tier_label": "Tier 0"}')) == "Tier 0"
    assert employer_tier(SimpleNamespace(verification_json="{}")) is None


def test_apply_requires_logged_consent(db):
    ids = _ids(db)
    match = db.get(Match, ids["match"])
    job = db.get(Job, ids["job"])
    seeker = db.get(SeekerProfile, ids["seeker"])
    with pytest.raises(ChannelError):
        apply_consented(
            db,
            seeker=seeker,
            match=match,
            job=job,
            channel="reach_call",
            key="2",
            phrase="",
            now=NOW,
        )
    assert match.status == "allocated"
    assert db.scalar(select(func.count()).select_from(ChannelConsent).where(ChannelConsent.action == "apply")) == 0


def test_reach_key_1_applies_and_measures_time(db):
    call = trigger_call(db, mode="cue", now=NOW)
    assert call["label"] == "Simulated call"
    assert call["status"] == "ringing"
    assert "Ring 1" in call["script_en"]
    assert call["application_status"] is None
    with pytest.raises(ChannelError):
        press_key(db, call["id"], "1", now=NOW)
    answered = answer_call(db, call["id"], now=NOW)
    assert answered["status"] == "answered"
    decided = press_key(db, call["id"], "1", now=NOW + timedelta(milliseconds=4250))
    assert decided["status"] == "applied"
    assert decided["answer_to_apply_ms"] == 4250
    assert decided["consent_id"]
    match = db.get(Match, _ids(db)["match"])
    assert match.status == "accepted"
    consent = db.get(ChannelConsent, decided["consent_id"])
    assert consent.granted is True
    assert consent.action == "apply"
    assert consent.channel == "reach_call"
    assert consent.key == "1"


def test_reach_other_key_declines_without_applying(db):
    call = trigger_call(db, mode="cue", now=NOW)
    answer_call(db, call["id"], now=NOW)
    decided = press_key(db, call["id"], "2", now=NOW + timedelta(seconds=3))
    assert decided["status"] == "declined"
    assert decided["application_status"] is None
    assert decided["answer_to_apply_ms"] is None
    match = db.get(Match, _ids(db)["match"])
    assert match.status == "declined"
    assert db.scalar(select(func.count()).select_from(ChannelConsent).where(ChannelConsent.action == "apply")) == 0
    decline = db.scalar(select(ChannelConsent).where(ChannelConsent.action == "decline"))
    assert decline.granted is False


def test_automatic_scan_respects_threshold_quiet_hours_and_weekly_cap(db):
    ids = _ids(db)
    user = db.get(User, ids["seeker"])
    user.created_at = NOW - timedelta(days=10)
    empty = scan_automatic(db, now=NOW)
    assert empty["count"] == 0
    assert db.get(Match, ids["match"]).status == "allocated"
    user.created_at = NOW - timedelta(days=120)
    night = scan_automatic(db, now=NIGHT)
    assert night["count"] == 0
    assert night["quiet_hours"] is True
    day = scan_automatic(db, now=NOW)
    assert day["count"] == 1
    again = scan_automatic(db, now=NOW + timedelta(hours=1))
    assert again["count"] == 0
    forced = trigger_call(db, mode="force", now=NOW + timedelta(hours=2))
    assert forced["status"] == "ringing"
    assert "weekly_cap" in forced["policy_bypass"]


def test_chat_answers_and_applies_only_after_yes(db):
    ids = _ids(db)
    user = db.get(User, ids["seeker"])
    profile = db.get(SeekerProfile, ids["seeker"])
    jobs = converse(db, user=user, profile=profile, message="what jobs near me", lang="en", channel="in_app", source="typed", now=NOW)
    assert jobs["applied"] is False
    assert "Sewing machine seat" in jobs["reply"]
    assert "matching code" in jobs["reply_en"]
    assert db.get(Match, ids["match"]).status == "allocated"
    trial = converse(db, user=user, profile=profile, message="what is a trial day", lang="en", channel="in_app", source="typed", now=NOW)
    assert "no real money" in trial["reply"]
    trial_ta = converse(db, user=user, profile=profile, message="சோதனை நாள் என்றால் என்ன", lang="ta", channel="in_app", source="typed", now=NOW)
    assert "உண்மைப் பணம் நகராது" in trial_ta["reply"]
    scores = converse(db, user=user, profile=profile, message="explain my skill score", lang="en", channel="in_app", source="typed", now=NOW)
    assert "Building" in scores["reply"]
    assert "not an IQ test" in scores["reply"]
    asked = converse(db, user=user, profile=profile, message="apply", lang="en", channel="in_app", source="typed", now=NOW)
    assert asked["applied"] is False
    assert asked["pending"] is True
    assert db.get(Match, ids["match"]).status == "allocated"
    bare = converse(db, user=user, profile=profile, message="yes", lang="en", channel="whatsapp", source="typed", now=NOW)
    assert bare["applied"] is False
    assert db.get(Match, ids["match"]).status == "allocated"
    done = converse(db, user=user, profile=profile, message="ஆம்", lang="ta", channel="in_app", source="speech", now=NOW)
    assert done["applied"] is True
    assert done["consent_id"]
    assert done["label"] == "In-app chat"
    assert db.get(Match, ids["match"]).status == "accepted"
    consent = db.get(ChannelConsent, done["consent_id"])
    assert consent.granted is True
    assert consent.channel == "in_app"


def test_chat_no_and_profile_consent(db):
    ids = _ids(db)
    user = db.get(User, ids["seeker"])
    profile = db.get(SeekerProfile, ids["seeker"])
    converse(db, user=user, profile=profile, message="apply", lang="en", channel="in_app", source="typed", now=NOW)
    refused = converse(db, user=user, profile=profile, message="no", lang="en", channel="in_app", source="typed", now=NOW)
    assert refused["applied"] is False
    assert "did not apply" in refused["reply"]
    assert db.get(Match, ids["match"]).status == "allocated"
    asked = converse(
        db,
        user=user,
        profile=profile,
        message="radius 20 km in Kumbakonam",
        lang="en",
        channel="whatsapp",
        source="voice_note",
        now=NOW,
    )
    assert asked["applied"] is False
    assert profile.priority_radius_km == 5
    assert asked["label"] == "Simulated WhatsApp"
    saved = converse(db, user=user, profile=profile, message="yes", lang="en", channel="whatsapp", source="typed", now=NOW)
    assert saved["applied"] is False
    assert profile.priority_radius_km == 20
    assert profile.district_id == "thanjavur"
    consent = db.get(ChannelConsent, saved["consent_id"])
    assert consent.action == "profile_save"
    assert consent.granted is True


def test_ivr_state_machine_applies_only_on_key_3(db):
    ids = _ids(db)
    session = start_missed(db, ids["seeker"], now=NOW)
    assert session["label"] == "Simulated IVR"
    assert session["state"] == "missed"
    with pytest.raises(ChannelError):
        advance(db, session["id"], "3", now=NOW)
    assert db.get(Match, ids["match"]).status == "allocated"
    advance(db, session["id"], "callback", now=NOW)
    menu = advance(db, session["id"], "answer", now=NOW)
    assert menu["state"] == "menu"
    assert "Press 1" in menu["prompt_en"]
    repeated = advance(db, session["id"], "1", now=NOW)
    assert repeated["state"] == "menu"
    heard = advance(db, session["id"], "2", now=NOW)
    assert "Sewing machine seat" in heard["prompt_en"]
    assert db.get(Match, ids["match"]).status == "allocated"
    other = advance(db, session["id"], "4", now=NOW)
    assert other["state"] == "menu"
    assert db.scalar(select(func.count()).select_from(ChannelConsent).where(ChannelConsent.action == "apply")) == 0
    desk = start_missed(db, ids["seeker"], now=NOW)
    advance(db, desk["id"], "callback", now=NOW)
    advance(db, desk["id"], "answer", now=NOW)
    person = advance(db, desk["id"], "9", now=NOW)
    assert person["state"] == "desk"
    assert person["application_status"] is None
    assert db.get(Match, ids["match"]).status == "allocated"
    applied = start_missed(db, ids["seeker"], now=NOW)
    advance(db, applied["id"], "callback", now=NOW)
    advance(db, applied["id"], "answer", now=NOW)
    done = advance(db, applied["id"], "3", now=NOW)
    assert done["state"] == "applied"
    assert done["consent_id"]
    assert db.get(Match, ids["match"]).status == "accepted"
    consent = db.get(ChannelConsent, done["consent_id"])
    assert consent.channel == "ivr"
    assert consent.key == "3"
    assert consent.granted is True


def test_registry_and_simulated_adapter(monkeypatch):
    assert {"reach_out", "local_chat", "ivr_menu"} <= set(AGENTS)
    monkeypatch.setattr("app.channels.adapters.config.twilio_configured", lambda: False)
    monkeypatch.setattr("app.channels.adapters.config.exotel_configured", lambda: False)
    assert call_adapter_name() == "simulated"
    monkeypatch.setattr("app.channels.adapters.config.twilio_configured", lambda: True)
    monkeypatch.setattr("app.channels.adapters.httpx.post", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("down")))

    class _Cfg:
        PUBLIC_BASE_URL = "https://example.test"
        WEBHOOK_SECRET = ""
        TWILIO_ACCOUNT_SID = "sid"
        TWILIO_AUTH_TOKEN = "token"
        TWILIO_FROM = "+10000000000"

    monkeypatch.setattr("app.channels.adapters.config.PUBLIC_BASE_URL", "https://example.test")
    monkeypatch.setattr("app.channels.adapters.config.WEBHOOK_SECRET", "")
    monkeypatch.setattr("app.channels.adapters.config.TWILIO_ACCOUNT_SID", "sid")
    monkeypatch.setattr("app.channels.adapters.config.TWILIO_AUTH_TOKEN", "token")
    monkeypatch.setattr("app.channels.adapters.config.TWILIO_FROM", "+10000000000")
    result = dial_call("9000000091", "hello", 1)
    assert result["mode"] == "simulated"
    assert result["live"] is False
    assert "Live dial failed" in result["note"]
    assert "token" not in result["note"]
    del _Cfg

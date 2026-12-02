"""In-app Talk agent and the WhatsApp-shaped thread. Both use this function."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.catalog import PLACE_BY_ID, TAXONOMY_BY_CODE
from app.models import EmployerProfile, Job, Match, SeekerProfile, SeekerSkill, User
from app.scoring.glicko import skill_band
from app.scoring.kalman import potential_band

from app.channels.adapters import bhashini_tts, send_whatsapp
from app.channels.apply import ChannelError, apply_consented, log_decline
from app.channels.extract import extract_message, next_action
from app.channels.models import ChannelConsent, ChatMessage, ChatThread
from app.channels.scripts import jobs_intro, score_explanation, trial_explanation


def converse(
    db: Session,
    *,
    user: User,
    profile: SeekerProfile,
    message: str,
    lang: str,
    channel: str,
    source: str,
    now: datetime | None = None,
) -> dict:
    if channel not in ("in_app", "whatsapp"):
        raise ChannelError("Channel must be in_app or whatsapp")
    if lang not in ("ta", "en"):
        lang = "en"
    moment = now or datetime.now(timezone.utc)
    thread = _thread(db, user.id, channel)
    db.add(ChatMessage(thread_id=thread.id, role="seeker", text=message.strip(), lang=lang, source=source or "typed", created_at=moment))
    extracted = extract_message(message)
    pending = _pending(thread)
    action = next_action(extracted, pending)
    reply_ta, reply_en, new_pending, consent_id, applied = _act(
        db, user, profile, thread, extracted, pending, action, message, moment
    )
    thread.pending_json = json.dumps(new_pending) if new_pending else ""
    reply = reply_ta if lang == "ta" else reply_en
    delivery = {"mode": "simulated", "label": "In-app chat", "live": False, "note": "Shown in the app."}
    if channel == "whatsapp":
        delivery = send_whatsapp(user.phone, reply)
        thread.mode = delivery["mode"]
        thread.label = delivery["label"]
    else:
        thread.mode = "simulated"
        thread.label = "In-app chat"
    db.add(ChatMessage(thread_id=thread.id, role="agent", text=reply, lang=lang, source="agent", created_at=moment))
    db.flush()
    speech = bhashini_tts(reply, lang)
    return {
        "reply": reply,
        "reply_ta": reply_ta,
        "reply_en": reply_en,
        "lang": lang,
        "channel": channel,
        "label": thread.label,
        "mode": thread.mode,
        "intent": extracted.get("intent"),
        "action": action,
        "pending": bool(new_pending),
        "applied": applied,
        "consent_id": consent_id,
        "source": extracted.get("source"),
        "used_llm": bool(extracted.get("used_llm")),
        "decided_by": "deterministic",
        "speech": speech,
        "delivery": delivery,
        "messages": history(db, user.id, channel),
    }


def history(db: Session, seeker_id: int, channel: str) -> list[dict]:
    thread = db.scalar(select(ChatThread).where(ChatThread.seeker_id == seeker_id, ChatThread.channel == channel))
    if thread is None:
        return []
    rows = db.scalars(select(ChatMessage).where(ChatMessage.thread_id == thread.id).order_by(ChatMessage.id)).all()
    return [{"role": row.role, "text": row.text, "lang": row.lang, "source": row.source} for row in rows]


def _act(db, user, profile, thread, extracted, pending, action, message, moment):
    if action == "jobs":
        tamil, english = _jobs_reply(db, user.id)
        return tamil, english, pending, None, False
    if action == "trial":
        tamil, english = trial_explanation()
        return tamil, english, pending, None, False
    if action == "scores":
        tamil, english = _scores_reply(profile)
        return tamil, english, pending, None, False
    if action == "ask_apply":
        match = _first_match(db, user.id)
        if match is None:
            return (
                "விண்ணப்பிக்க திறந்த பொருத்தம் இல்லை. ஒப்புதல் கேட்கவில்லை.",
                "There is no open match to apply to. I did not ask for consent.",
                None,
                None,
                False,
            )
        job = db.get(Job, match.job_id)
        employer = db.get(EmployerProfile, job.employer_id) if job else None
        title = job.title if job else ""
        company = employer.company_name if employer else ""
        tamil = (
            f"முதல் பொருத்தம்: {company} நிறுவனத்தில் {title}, வளையம் {match.ring}, {match.distance_km:g} கி.மீ. "
            f"நீங்கள் ஆம் என்று சொல்லும் வரை விண்ணப்பிக்க மாட்டேன். ஒப்புதலுக்கு ஆம் அல்லது YES என்று தட்டச்சு செய்யுங்கள்."
        )
        english = (
            f"The first match is {title} at {company}, ring {match.ring}, {match.distance_km:g} km. "
            f"I will not apply until you consent. Type YES or ஆம் to apply with your saved profile."
        )
        return tamil, english, {"kind": "apply", "match_id": match.id}, None, False
    if action == "ask_profile":
        summary_ta, summary_en = _patch_summary(extracted)
        tamil = f"இதைச் சேமிக்கலாம்: {summary_ta}. ஒப்புதலுக்கு ஆம் என்று சொல்லுங்கள். அதுவரை எதுவும் சேமிக்கப்படாது."
        english = f"I can save this: {summary_en}. Type YES to consent. Nothing is saved until you do."
        patch = {
            "kind": "profile",
            "radius_km": extracted.get("radius_km"),
            "place_id": extracted.get("place_id"),
            "wage": extracted.get("wage"),
            "outside_zone_ok": extracted.get("outside_zone_ok"),
            "skill_codes": [item["code"] for item in extracted.get("skill_codes") or []],
        }
        return tamil, english, patch, None, False
    if action == "apply":
        match_id = int(pending["match_id"]) if pending and pending.get("match_id") else 0
        match = db.get(Match, match_id)
        job = db.get(Job, match.job_id) if match else None
        if match is None or job is None or match.seeker_id != user.id:
            raise ChannelError("Apply refused. The match is gone.")
        consent = apply_consented(
            db,
            seeker=profile,
            match=match,
            job=job,
            channel=thread.channel,
            key="",
            phrase=message.strip(),
            now=moment,
        )
        tamil = "ஒப்புதல் பதிவானது. சேமித்த சுயவிவரத்துடன் விண்ணப்பித்தோம். முதலாளி திரையில் இது தெரியும்."
        english = "Consent logged. Applied with your saved profile. It shows on the employer screen."
        return tamil, english, None, consent.id, True
    if action == "profile":
        consent = _save_profile(db, profile, pending or {}, moment, thread.channel)
        tamil = "ஒப்புதல் பதிவானது. சுயவிவரம் புதுப்பிக்கப்பட்டது."
        english = "Consent logged. The profile is updated."
        return tamil, english, None, consent.id, False
    if action == "decline_pending":
        kind = pending.get("kind") if pending else ""
        row = log_decline(
            db,
            seeker_id=user.id,
            employer_id=0,
            job_id=None,
            match_id=pending.get("match_id") if pending else None,
            channel=thread.channel,
            key="",
            phrase="no",
            now=moment,
        )
        if kind == "apply":
            tamil = "சரி. விண்ணப்பிக்கவில்லை."
            english = "All right. I did not apply."
        else:
            tamil = "சரி. சுயவிவரத்தை மாற்றவில்லை."
            english = "All right. I did not change the profile."
        return tamil, english, None, row.id, False
    if action == "yes_without_pending":
        return (
            "இப்போது ஒப்புதல் கேட்கவில்லை. விண்ணப்பம் இல்லை.",
            "I was not waiting for consent. Nothing was applied.",
            None,
            None,
            False,
        )
    tamil = "வேலை, சோதனை நாள், மதிப்பெண், அல்லது சுயவிவரம் பற்றி கேளுங்கள். விண்ணப்பிக்க 'விண்ணப்பி' என்று சொல்லுங்கள். ஒப்புதலுக்குப் பிறகே விண்ணப்பிப்பேன்."
    english = "Ask about jobs near you, a trial day, your scores, or tell me a profile change. Say apply when you want a job. I apply only after you consent."
    if extracted.get("used_llm") and extracted.get("explanation") and extracted.get("intent") == "help":
        extra = extracted["explanation"]
        tamil = f"{tamil} {extra}"
        english = f"{english} {extra}"
    return tamil, english, None, None, False


def _jobs_reply(db: Session, seeker_id: int) -> tuple[str, str]:
    intro_ta, intro_en = jobs_intro()
    rows = db.scalars(select(Match).where(Match.seeker_id == seeker_id, Match.status.in_(("allocated", "interested", "accepted")))).all()
    rows.sort(key=lambda item: (item.ring or 9, item.distance_km or 0))
    if not rows:
        return (
            f"{intro_ta} இப்போது திறந்த பொருத்தம் இல்லை.",
            f"{intro_en} You have no open match right now.",
        )
    tamil_bits = [intro_ta]
    english_bits = [intro_en]
    for match in rows[:3]:
        job = db.get(Job, match.job_id)
        employer = db.get(EmployerProfile, job.employer_id) if job else None
        title = job.title if job else ""
        company = employer.company_name if employer else ""
        trial = f"{job.trial_days} சோதனை நாள்" if job and job.trial_days else "சோதனை நாள் இல்லை"
        trial_en = f"{job.trial_days} trial day(s)" if job and job.trial_days else "no trial days"
        wage = f"₹{job.salary_min}–₹{job.salary_max}" if job else ""
        tamil_bits.append(f"{title}, {company}. வளையம் {match.ring}, {match.distance_km:g} கி.மீ, {wage}, {trial}.")
        english_bits.append(f"{title} at {company}. Ring {match.ring}, {match.distance_km:g} km, {wage}, {trial_en}.")
    return " ".join(tamil_bits), " ".join(english_bits)


def _scores_reply(profile: SeekerProfile) -> tuple[str, str]:
    skill = skill_band(profile.skill_mu, profile.skill_rd)
    potential = potential_band(profile.potential)
    skills = list(profile.skills or [])
    if skills:
        best = max(skills, key=lambda item: item.level)
        meta = TAXONOMY_BY_CODE.get(best.code, {})
        skill_en = f"Strongest declared skill: {meta.get('title_en', best.code)} at level {best.level} of 5."
        skill_ta = f"அதிகமாக குறித்த திறன்: {meta.get('title_ta', best.code)}, நிலை {best.level} / 5."
    else:
        skill_en = "No skill code is on the profile yet."
        skill_ta = "சுயவிவரத்தில் திறன் குறியீடு இன்னும் இல்லை."
    potential_en = "Potential comes from the six situational answers, when they are on file."
    potential_ta = "ஆற்றல் ஆறு சூழல் பதில்களில் இருந்து வரும், அவை பதிவாகியிருந்தால்."
    return score_explanation(skill, potential, skill_en, skill_ta, potential_en, potential_ta)


def _save_profile(db: Session, profile: SeekerProfile, pending: dict, moment: datetime, channel: str) -> ChannelConsent:
    phrase_bits = []
    if pending.get("radius_km") in (5, 10, 20):
        phrase_bits.append(f"radius {pending['radius_km']}")
    place = PLACE_BY_ID.get(pending.get("place_id") or "")
    if place:
        phrase_bits.append(place["name_en"])
    if isinstance(pending.get("wage"), int):
        phrase_bits.append(f"wage {pending['wage']}")
    if pending.get("outside_zone_ok") is not None:
        phrase_bits.append("outside zone")
    for code in pending.get("skill_codes") or []:
        if code in TAXONOMY_BY_CODE:
            phrase_bits.append(code)
    row = ChannelConsent(
        seeker_id=profile.user_id,
        channel=channel,
        action="profile_save",
        phrase=", ".join(phrase_bits)[:500],
        granted=True,
        created_at=moment,
    )
    db.add(row)
    db.flush()
    if pending.get("radius_km") in (5, 10, 20):
        profile.priority_radius_km = int(pending["radius_km"])
    if place:
        profile.lat = place["lat"]
        profile.lng = place["lng"]
        profile.district_id = place["district_id"]
    if isinstance(pending.get("wage"), int):
        profile.expected_wage = int(pending["wage"])
    if pending.get("outside_zone_ok") is not None:
        profile.outside_zone_ok = bool(pending["outside_zone_ok"])
    existing = {item.code for item in profile.skills}
    for code in pending.get("skill_codes") or []:
        if code in existing or code not in TAXONOMY_BY_CODE:
            continue
        db.add(SeekerSkill(user_id=profile.user_id, code=code, level=2, source="chat"))
        existing.add(code)
    return row


def _patch_summary(extracted: dict) -> tuple[str, str]:
    tamil = []
    english = []
    if extracted.get("radius_km"):
        tamil.append(f"ஆரம் {extracted['radius_km']} கி.மீ")
        english.append(f"priority radius {extracted['radius_km']} km")
    if extracted.get("place_id"):
        place = PLACE_BY_ID.get(extracted["place_id"], {})
        tamil.append(place.get("name_ta") or extracted["place_id"])
        english.append(place.get("name_en") or extracted["place_id"])
    if extracted.get("wage"):
        tamil.append(f"ஊதியம் ₹{extracted['wage']}")
        english.append(f"expected wage ₹{extracted['wage']}")
    if extracted.get("outside_zone_ok") is True:
        tamil.append("மண்டலத்துக்கு வெளியும் சரி")
        english.append("outside the zone is OK")
    for item in extracted.get("skill_codes") or []:
        tamil.append(item.get("title_ta") or item["code"])
        english.append(item.get("title_en") or item["code"])
    if not english:
        return "விவரம் இல்லை", "nothing recognised"
    return ", ".join(tamil), ", ".join(english)


def _first_match(db: Session, seeker_id: int) -> Match | None:
    rows = db.scalars(select(Match).where(Match.seeker_id == seeker_id, Match.status.in_(("allocated", "interested")))).all()
    if not rows:
        return None
    rows.sort(key=lambda item: (item.ring or 9, item.distance_km or 0, -item.final_score))
    return rows[0]


def _thread(db: Session, seeker_id: int, channel: str) -> ChatThread:
    thread = db.scalar(select(ChatThread).where(ChatThread.seeker_id == seeker_id, ChatThread.channel == channel))
    if thread is None:
        thread = ChatThread(seeker_id=seeker_id, channel=channel, label="Simulated WhatsApp" if channel == "whatsapp" else "In-app chat")
        db.add(thread)
        db.flush()
    return thread


def _pending(thread: ChatThread) -> dict | None:
    if not thread.pending_json:
        return None
    try:
        payload = json.loads(thread.pending_json)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def load_profile(db: Session, user: User) -> SeekerProfile:
    profile = db.scalar(
        select(SeekerProfile).where(SeekerProfile.user_id == user.id).options(selectinload(SeekerProfile.skills))
    )
    if profile is None:
        raise ChannelError("Seeker profile not found")
    return profile

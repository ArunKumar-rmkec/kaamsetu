"""Fixed Tamil and English lines. The model does not write the job facts."""

from __future__ import annotations

import json


def employer_tier(employer) -> str | None:
    """Read a tier only when some other part of the app has stored one. Never invent a tier."""
    if employer is None:
        return None
    from app.services.tier_service import TIER_LABEL

    raw = getattr(employer, "tier", None)
    if isinstance(raw, int) and raw in TIER_LABEL:
        return TIER_LABEL[raw]
    direct = getattr(employer, "tier_label", None)
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    raw = getattr(employer, "verification_json", "") or ""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    for key in ("tier_label", "tier_name", "tier"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def call_scripts(facts: dict) -> tuple[str, str]:
    ring = facts.get("ring") or "—"
    distance = facts.get("distance_km")
    distance_text = "—" if distance is None else f"{distance:g}"
    wage = f"₹{facts.get('salary_min')}–₹{facts.get('salary_max')}"
    trial_en, trial_ta = _trial(facts)
    tier = facts.get("tier")
    trust = facts.get("trust_band")
    tier_en = f" Employer tier: {tier}." if tier else ""
    tier_ta = f" முதலாளி நிலை: {tier}." if tier else ""
    trust_en = f" Employer Trust band: {trust}." if trust else ""
    trust_ta = f" முதலாளி நம்பிக்கை பட்டை: {_band_ta(trust)}." if trust else ""
    name = facts.get("seeker_name") or ""
    title = facts.get("title") or ""
    company = facts.get("company") or ""
    english = (
        f"Hello {name}. This is KaamSetu. Simulated call. "
        f"A local job matches your saved profile: {title} at {company}. "
        f"Ring {ring}, {distance_text} km. Monthly wage {wage}. {trial_en}{tier_en}{trust_en} "
        f"Press 1 to consent and apply with your saved profile. "
        f"Press any other key to decline. We never apply without that consent."
    )
    tamil = (
        f"வணக்கம் {name}. இது காம்சேது. உருவக அழைப்பு. "
        f"உங்கள் சேமித்த சுயவிவரத்துக்கு ஒரு அருகிலுள்ள வேலை பொருந்துகிறது: {company} நிறுவனத்தில் {title}. "
        f"வளையம் {ring}, தூரம் {distance_text} கிலோமீட்டர். மாத ஊதியம் {wage}. {trial_ta}{tier_ta}{trust_ta} "
        f"1 அழுத்தினால் ஒப்புதல் அளித்து சேமித்த சுயவிவரத்துடன் விண்ணப்பிக்கிறோம். "
        f"வேறு எந்த விசையும் இந்த வேலையைத் தவிர்க்கும். ஒப்புதல் இல்லாமல் விண்ணப்பிக்க மாட்டோம்."
    )
    return tamil, english


def trial_explanation() -> tuple[str, str]:
    tamil = (
        "சோதனை நாள் என்பது முழு பணியமர்த்தலுக்கு முன் ஊதியத்துடன் செய்யும் வேலை. "
        "அட்டையில் உள்ள நாட்கள் வரை நீங்களும் முதலாளியும் வேலையை முயல்கிறீர்கள். "
        "இந்த முன்மாதிரியில் ஊதியம் சோதனை முறை: உண்மைப் பணம் நகராது. "
        "சோதனை தொடங்கும் முன் உங்கள் ஒப்புதல் தேவை."
    )
    english = (
        "A trial day is paid work before a full hire. "
        "You and the employer both try the job for the number of days on the card. "
        "In this prototype the wage is test mode: no real money moves. "
        "A trial still starts only after you consent."
    )
    return tamil, english


def score_explanation(
    skill_band: str,
    potential_band: str,
    skill_en: str,
    skill_ta: str,
    potential_en: str,
    potential_ta: str,
) -> tuple[str, str]:
    tamil = (
        f"திறன் பட்டை: {_band_ta(skill_band)}. ஆற்றல் பட்டை: {_band_ta(potential_band)}. "
        f"'வளர்கிறது' என்றால் மதிப்பீடு புதியது அல்லது இன்னும் உறுதியாகவில்லை. அது தாழ்வு அல்ல. "
        f"திறன் பட்டை நீங்கள் சொன்ன திறன் நிலைகளிலும் பின்னர் பணிமனை கருத்திலும் இருந்து வரும். "
        f"ஆற்றல் பட்டை வேலை சூழலில் நீங்கள் எப்படி நடந்துகொள்கிறீர்கள் என்பதைப் படிக்கும்: நிலைத்தன்மை, கற்றல், தெரிவித்தல். "
        f"இது நுண்ணறிவு சோதனை அல்ல. பட்டையை ஒரு நிலையான விதி முடிவு செய்கிறது. மாதிரி முடிவு செய்யாது. "
        f"{skill_ta} {potential_ta}"
    ).strip()
    english = (
        f"Skill band: {skill_band}. Potential band: {potential_band}. "
        f"Building means the rating is still new or uncertain. It does not mean low. "
        f"The skill band comes from the levels you declared and from later workplace ratings. "
        f"The potential band reads how you handle work situations: consistency, learning, speaking up. "
        f"It is not an IQ test. A fixed rule sets the band. The model does not. "
        f"{skill_en} {potential_en}"
    ).strip()
    return tamil, english


def ivr_menu() -> tuple[str, str]:
    tamil = (
        "காம்சேது உருவக ஐவிஆர். இலவச திரும்ப அழைப்பு. "
        "1 மெனுவை மீண்டும் கேளுங்கள். "
        "2 உங்கள் பொருத்தங்களைக் கேளுங்கள். "
        "3 முதல் பொருத்தத்துக்கு ஒப்புதலுடன் விண்ணப்பிக்க. "
        "9 மாவட்ட மேசையில் ஒருவரிடம் பேச."
    )
    english = (
        "KaamSetu simulated IVR. This callback is free. "
        "Press 1 to repeat this menu. "
        "Press 2 to hear your matches. "
        "Press 3 to consent and apply to the first match. "
        "Press 9 to talk to a person at the district desk."
    )
    return tamil, english


def ivr_missed() -> tuple[str, str]:
    tamil = "தவறிய அழைப்பு பதிவானது. நாங்கள் இலவசமாக திரும்ப அழைக்கிறோம். இது உருவக ஐவிஆர். கட்டணம் இல்லை."
    english = "Missed call received. We are calling back for free. This is a simulated IVR. There is no charge."
    return tamil, english


def ivr_desk() -> tuple[str, str]:
    tamil = "மாவட்ட மேசையில் ஒருவர் தொடர்பு கொள்வார். இது உருவக ஐவிஆர். விண்ணப்பம் செய்யப்படவில்லை."
    english = "A person at the district desk will follow up. This is the simulated IVR. No application was made."
    return tamil, english


def jobs_intro() -> tuple[str, str]:
    tamil = "இந்த இடங்களை பொருத்தக் குறியீடு தேர்ந்தெடுத்தது. இந்த அரட்டை தேர்ந்தெடுக்கவில்லை."
    english = "The matching code chose these seats. This chat did not."
    return tamil, english


def _trial(facts: dict) -> tuple[str, str]:
    days = int(facts.get("trial_days") or 0)
    daily = int(facts.get("trial_daily_wage") or 0)
    if days <= 0:
        return "This job has no paid trial days.", "இந்த வேலையில் ஊதிய சோதனை நாட்கள் இல்லை."
    english = f"Paid trial: {days} day(s) at ₹{daily} a day. Test mode: no real money moves."
    tamil = f"ஊதிய சோதனை: {days} நாள், நாளொன்றுக்கு ₹{daily}. சோதனை முறை: உண்மைப் பணம் நகராது."
    return english, tamil


def _band_ta(band: str | None) -> str:
    return {"High": "உயர்", "Medium": "நடுத்தர", "Building": "வளர்கிறது"}.get(band or "", band or "")

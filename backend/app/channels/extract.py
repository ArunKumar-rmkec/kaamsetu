"""Rule-based extraction. A model may fill empty slots. It cannot grant consent or apply."""

from __future__ import annotations

import re

from app.agents.taxonomy import _keyword_map
from app.catalog import PLACES
from app.channels.config import llm_configured

_YES = {
    "yes",
    "y",
    "ஆம்",
    "ஆமாம்",
    "ஒப்புகிறேன்",
    "i consent",
    "i agree",
    "சரி",
}
_NO = {"no", "n", "இல்லை", "வேண்டாம்", "skip", "decline"}
_RADIUS = re.compile(r"(?:radius|ஆரம்|சுற்றளவு)?\s*(5|10|20)\s*(?:km|கி\.?\s*மீ|கிமீ)\b", re.IGNORECASE)
_WAGE = re.compile(r"(?:wage|salary|ஊதியம்|சம்பளம்|₹|rs\.?|rupees)\s*(\d{4,6})\b", re.IGNORECASE)


def extract_rules(text: str) -> dict:
    raw = (text or "").strip()
    lowered = raw.lower()
    radius = _radius(lowered)
    place_id = _place(raw)
    wage = _wage(lowered)
    outside = _outside(lowered)
    skill_codes = _keyword_map(raw, 2) if raw else []
    fields = {
        "radius_km": radius,
        "place_id": place_id,
        "wage": wage,
        "outside_zone_ok": outside,
        "skill_codes": skill_codes,
    }
    if _is_yes(lowered):
        intent = "consent_yes"
    elif _is_no(lowered):
        intent = "consent_no"
    elif _is_apply(lowered):
        intent = "apply"
    elif _is_trial(lowered):
        intent = "trial"
    elif _is_score(lowered):
        intent = "scores"
    elif _is_jobs(lowered):
        intent = "jobs"
    elif radius or place_id or wage or outside is not None or skill_codes:
        intent = "profile"
    else:
        intent = "help"
    return {
        "intent": intent,
        "radius_km": radius,
        "place_id": place_id,
        "wage": wage,
        "outside_zone_ok": outside,
        "skill_codes": skill_codes,
        "used_llm": False,
        "source": "rules",
        "explanation": "",
    }


def merge_extraction(rules: dict, llm: dict | None) -> dict:
    """Keep the rule intent whenever it already decided. Never copy consent from the model."""
    if not llm:
        return rules
    merged = dict(rules)
    merged["used_llm"] = True
    merged["source"] = "llm+rules"
    explanation = llm.get("explanation") or llm.get("text") or ""
    if isinstance(explanation, str):
        merged["explanation"] = explanation.strip()
    if rules["intent"] == "help":
        allowed = {"jobs", "trial", "scores", "profile", "help"}
        suggested = str(llm.get("intent") or "")
        if suggested in allowed:
            merged["intent"] = suggested
    if rules.get("radius_km") is None and llm.get("radius_km") in (5, 10, 20):
        merged["radius_km"] = int(llm["radius_km"])
    if not rules.get("place_id") and llm.get("place_query"):
        found = _place(str(llm["place_query"]))
        if found:
            merged["place_id"] = found
    if rules.get("wage") is None and isinstance(llm.get("wage"), int) and 3000 <= llm["wage"] <= 100000:
        merged["wage"] = int(llm["wage"])
    if rules.get("outside_zone_ok") is None and isinstance(llm.get("outside_zone_ok"), bool):
        merged["outside_zone_ok"] = llm["outside_zone_ok"]
    extra_skill = llm.get("skill_text")
    if extra_skill and not merged.get("skill_codes"):
        merged["skill_codes"] = _keyword_map(str(extra_skill), 2)
    if merged["intent"] == "help" and _profile_fields(merged):
        merged["intent"] = "profile"
    return merged


def extract_message(text: str) -> dict:
    rules = extract_rules(text)
    if not llm_configured() or not (text or "").strip():
        return rules
    from app.agents.llm import complete_json

    raw = complete_json(
        "You extract fields from a rural Tamil Nadu job seeker. "
        "Reply JSON with keys intent, radius_km, place_query, wage, outside_zone_ok, skill_text, explanation. "
        "intent is one of jobs, trial, scores, profile, help. "
        "Do not decide whether they may apply. Do not invent a job, a wage, or a score. "
        "explanation is one short sentence in the seeker's language, or empty.",
        text[:1500],
    )
    if not isinstance(raw, dict):
        return rules
    return merge_extraction(rules, raw)


def next_action(extracted: dict, pending: dict | None) -> str:
    """What the code will do. 'apply' and 'profile' happen only after a prior ask plus an explicit yes."""
    intent = extracted.get("intent")
    if pending and intent == "consent_yes":
        return str(pending.get("kind") or "help")
    if pending and intent == "consent_no":
        return "decline_pending"
    if intent == "consent_yes":
        return "yes_without_pending"
    if intent == "apply":
        return "ask_apply"
    if intent in ("jobs", "trial", "scores"):
        return intent
    if intent == "profile" or _profile_fields(extracted):
        return "ask_profile"
    return "help"


def _profile_fields(extracted: dict) -> bool:
    return bool(
        extracted.get("radius_km")
        or extracted.get("place_id")
        or extracted.get("wage")
        or extracted.get("skill_codes")
        or extracted.get("outside_zone_ok") is not None
    )


def _is_yes(lowered: str) -> bool:
    compact = lowered.strip(" .!।")
    if compact in _YES:
        return True
    if compact.startswith("yes ") and len(compact) <= 40:
        blocked = ("job", "score", "trial", "வேலை", "மதிப்பெண்")
        return not any(word in compact for word in blocked)
    return False


def _is_no(lowered: str) -> bool:
    compact = lowered.strip(" .!।")
    return compact in _NO or compact.startswith("no ")


def _is_apply(lowered: str) -> bool:
    if any(phrase in lowered for phrase in ("don't apply", "do not apply", "not apply", "விண்ணப்பிக்க வேண்டாம்")):
        return False
    return any(word in lowered for word in ("apply", "விண்ணப்பி"))


def _is_trial(lowered: str) -> bool:
    return any(word in lowered for word in ("trial", "சோதனை"))


def _is_score(lowered: str) -> bool:
    return any(word in lowered for word in ("score", "potential", "மதிப்பெண்", "ஆற்றல்", "skill band", "why this band"))


def _is_jobs(lowered: str) -> bool:
    return any(
        word in lowered
        for word in ("near me", "jobs near", "what jobs", "which jobs", "openings", "அருகில்", "என்ன வேலை", "வேலைகள்", "பொருத்தம்")
    )


def _radius(lowered: str) -> int | None:
    found = _RADIUS.search(lowered)
    if not found:
        return None
    value = int(found.group(1))
    return value if value in (5, 10, 20) else None


def _wage(lowered: str) -> int | None:
    found = _WAGE.search(lowered)
    if not found:
        return None
    value = int(found.group(1))
    if 3000 <= value <= 100000:
        return value
    return None


def _outside(lowered: str) -> bool | None:
    if any(phrase in lowered for phrase in ("outside my zone", "outside the zone", "மண்டலத்துக்கு வெளிய", "வெளியே சரி")):
        return True
    if any(phrase in lowered for phrase in ("inside my zone only", "மண்டலத்துக்குள் மட்டும்")):
        return False
    return None


def _place(text: str) -> str | None:
    folded = text.casefold()
    matches = []
    for place in PLACES:
        names = (place["name_en"], place["name_ta"], place["id"])
        if any(name and name.casefold() in folded for name in names):
            matches.append(place)
    if not matches:
        return None
    matches.sort(key=lambda item: len(item["name_en"]), reverse=True)
    return matches[0]["id"]

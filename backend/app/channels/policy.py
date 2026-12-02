"""Deterministic gates: keypad meaning, quiet hours, long-wait, and who may be called."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.channels.config import LONG_WAIT_DAYS, QUIET_END_HOUR, QUIET_START_HOUR

KOLKATA = ZoneInfo("Asia/Kolkata")

# Fresher demo and the hired demo story. A channel apply must not consume their cards.
DEMO_PROTECTED_PHONES = {"9840011104", "9840011101"}

REACH_DECLINE_KEYS = set("023456789*#")
IVR_KEYS = {"1", "2", "3", "9"}


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def in_quiet_hours(now: datetime) -> bool:
    """No automatic calls from 21:00 to 08:00 Asia/Kolkata."""
    hour = as_utc(now).astimezone(KOLKATA).hour
    return hour >= QUIET_START_HOUR or hour < QUIET_END_HOUR


def jobless_days(registered_at: datetime, now: datetime, has_active_hire: bool) -> int | None:
    """Days since registration while the seeker has no active hire. None means not jobless."""
    if has_active_hire:
        return None
    delta = as_utc(now) - as_utc(registered_at)
    return max(0, delta.days)


def past_long_wait(days: int | None, threshold: int | None = None) -> bool:
    limit = LONG_WAIT_DAYS if threshold is None else threshold
    return days is not None and days >= limit


def reach_key_effect(key: str) -> str:
    """Key 1 consents. Any other keypad symbol declines. Anything else is ignored."""
    digit = (key or "").strip()
    if digit == "1":
        return "apply"
    if digit in REACH_DECLINE_KEYS:
        return "decline"
    return "invalid"


def ivr_key_effect(key: str) -> str:
    """1 repeats, 2 hears matches, 3 consents and applies to the first match, 9 asks for the desk."""
    digit = (key or "").strip()
    if digit == "1":
        return "repeat"
    if digit == "2":
        return "matches"
    if digit == "3":
        return "apply"
    if digit == "9":
        return "desk"
    return "repeat"


def reduce_ivr(state: str, event: str) -> tuple[str, str]:
    """Return (next_state, effect). Apply is only an effect. The caller logs consent before changing the row."""
    if state == "idle" and event == "missed":
        return "missed", "ack_missed"
    if state == "missed" and event == "callback":
        return "callback", "ring"
    if state == "callback" and event == "answer":
        return "menu", "menu"
    if state != "menu":
        return state, "rejected"
    effect = ivr_key_effect(event)
    if effect == "apply":
        return "menu", "apply"
    if effect == "desk":
        return "desk", "desk"
    if effect == "matches":
        return "menu", "matches"
    return "menu", "menu"


def call_blockers(row: dict, mode: str) -> list[str]:
    """Reasons this seeker must not be called.

    mode is automatic, cue, or force.
    A cue is the district-desk button: it skips the 90-day wait and quiet hours.
    Force also skips the weekly cap so a demo can be repeated. It still requires a local allocated match.
    """
    reasons: list[str] = []
    if row.get("has_active_hire"):
        reasons.append("active_hire")
    if row.get("match_status") != "allocated":
        reasons.append("no_allocated_match")
    if int(row.get("ring") or 0) not in (1, 2):
        reasons.append("not_local")
    if row.get("phone") in DEMO_PROTECTED_PHONES:
        reasons.append("demo_protected")
    if mode != "force" and int(row.get("calls_last_7d") or 0) > 0:
        reasons.append("weekly_cap")
    if mode == "automatic":
        if not past_long_wait(row.get("jobless_days")):
            reasons.append("under_threshold")
        if row.get("quiet_hours"):
            reasons.append("quiet_hours")
    return reasons


def policy_bypass(row: dict, mode: str) -> list[str]:
    """Rules a demo cue or force skipped. Automatic mode skips nothing."""
    if mode == "automatic":
        return []
    skipped = []
    if not past_long_wait(row.get("jobless_days")):
        skipped.append("long_wait_threshold")
    if row.get("quiet_hours"):
        skipped.append("quiet_hours")
    if mode == "force" and int(row.get("calls_last_7d") or 0) > 0:
        skipped.append("weekly_cap")
    return skipped


def within_week(started_at: datetime, now: datetime) -> bool:
    return as_utc(now) - as_utc(started_at) < timedelta(days=7)


def elapsed_ms(start: datetime, end: datetime) -> int:
    return max(0, int((as_utc(end) - as_utc(start)).total_seconds() * 1000))

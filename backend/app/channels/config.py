"""Channel settings. Empty credentials select the built-in simulator."""

from __future__ import annotations

import os


def _clean(name: str) -> str:
    return os.environ.get(name, "").strip()


LONG_WAIT_DAYS = int(os.environ.get("KAAMSETU_LONG_WAIT_DAYS", "90"))
REACH_SCAN_LIMIT = int(os.environ.get("KAAMSETU_REACH_SCAN_LIMIT", "5"))
QUIET_START_HOUR = 21
QUIET_END_HOUR = 8

OPENAI_API_KEY = _clean("OPENAI_API_KEY")

TWILIO_ACCOUNT_SID = _clean("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = _clean("TWILIO_AUTH_TOKEN")
TWILIO_FROM = _clean("TWILIO_FROM")

EXOTEL_API_KEY = _clean("EXOTEL_API_KEY")
EXOTEL_API_TOKEN = _clean("EXOTEL_API_TOKEN")
EXOTEL_SID = _clean("EXOTEL_SID")
EXOTEL_FROM = _clean("EXOTEL_FROM")

WHATSAPP_TOKEN = _clean("WHATSAPP_TOKEN") or _clean("WHATSAPP_CLOUD_TOKEN")
WHATSAPP_PHONE_NUMBER_ID = _clean("WHATSAPP_PHONE_NUMBER_ID")
WHATSAPP_VERIFY_TOKEN = _clean("WHATSAPP_VERIFY_TOKEN")

BHASHINI_API_KEY = _clean("BHASHINI_API_KEY") or _clean("BHASHINI_UDYAT_API_KEY")
BHASHINI_USER_ID = _clean("BHASHINI_USER_ID")
BHASHINI_PIPELINE_URL = _clean("BHASHINI_PIPELINE_URL")

PUBLIC_BASE_URL = _clean("KAAMSETU_PUBLIC_URL").rstrip("/")
WEBHOOK_SECRET = _clean("KAAMSETU_TELEPHONY_WEBHOOK_SECRET")


def twilio_configured() -> bool:
    return bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_FROM)


def exotel_configured() -> bool:
    return bool(EXOTEL_API_KEY and EXOTEL_API_TOKEN and EXOTEL_SID and EXOTEL_FROM)


def whatsapp_configured() -> bool:
    return bool(WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID)


def bhashini_configured() -> bool:
    return bool(BHASHINI_API_KEY and BHASHINI_PIPELINE_URL)


def llm_configured() -> bool:
    return bool(OPENAI_API_KEY)

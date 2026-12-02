"""Telephony and WhatsApp adapters.

The simulator is the path that runs with no keys. Live adapters are thin HTTP calls.
They are not exercised against Twilio, Exotel, WhatsApp, or Bhashini in tests.
"""

from __future__ import annotations

import html

import httpx

from app.channels import config


def adapter_status() -> dict:
    call_name = call_adapter_name()
    return {
        "call": {
            "adapter": call_name,
            "label": call_label(call_name),
            "live_verified": False,
            "note": _call_note(call_name),
        },
        "whatsapp": {
            "adapter": "whatsapp_cloud" if config.whatsapp_configured() else "simulated",
            "label": "WhatsApp Cloud API" if config.whatsapp_configured() else "Simulated WhatsApp",
            "live_verified": False,
            "note": (
                "Token is set. Sending is a thin Graph API call and was not verified against WhatsApp."
                if config.whatsapp_configured()
                else "No WhatsApp token. The browser thread is the whole path."
            ),
        },
        "ivr": {
            "adapter": "simulated",
            "label": "Simulated IVR",
            "live_verified": False,
            "note": "Keypad flow runs in the browser. A live missed-call webhook stays off until KAAMSETU_TELEPHONY_WEBHOOK_SECRET is set.",
        },
        "llm": {
            "configured": config.llm_configured(),
            "role": "extract and explain only",
            "fallback": "rules",
        },
        "bhashini": {
            "configured": config.bhashini_configured(),
            "key_present": bool(config.BHASHINI_API_KEY),
            "browser_speech": True,
            "live_verified": False,
            "note": (
                "Browser speech recognition and speech synthesis are the paths this prototype runs. "
                "The Bhashini POST is optional and was not verified against Bhashini."
            ),
        },
        "speech": "browser",
    }


def call_adapter_name() -> str:
    if config.twilio_configured():
        return "twilio"
    if config.exotel_configured():
        return "exotel"
    return "simulated"


def call_label(name: str) -> str:
    if name == "twilio":
        return "Twilio call"
    if name == "exotel":
        return "Exotel call"
    return "Simulated call"


def dial_call(to_phone: str, script: str, call_id: int) -> dict:
    name = call_adapter_name()
    if name == "simulated":
        return {
            "mode": "simulated",
            "label": "Simulated call",
            "live": False,
            "provider_sid": "",
            "note": "No telephony credentials. The browser shows this call.",
        }
    try:
        sid = _dial_live(name, to_phone, script, call_id)
    except Exception as exc:
        return {
            "mode": "simulated",
            "label": "Simulated call",
            "live": False,
            "provider_sid": "",
            "note": f"Live dial failed ({name}: {type(exc).__name__}). Browser simulator used. Not verified against a live account.",
        }
    return {
        "mode": name,
        "label": call_label(name),
        "live": True,
        "provider_sid": sid,
        "note": f"{call_label(name)} accepted the dial request. This path was not verified against a live account in tests.",
    }


def send_whatsapp(to_phone: str, text: str) -> dict:
    if not config.whatsapp_configured():
        return {"mode": "simulated", "label": "Simulated WhatsApp", "live": False, "note": "No WhatsApp token."}
    try:
        response = httpx.post(
            f"https://graph.facebook.com/v21.0/{config.WHATSAPP_PHONE_NUMBER_ID}/messages",
            headers={"Authorization": f"Bearer {config.WHATSAPP_TOKEN}"},
            json={
                "messaging_product": "whatsapp",
                "to": to_phone,
                "type": "text",
                "text": {"body": text[:4000]},
            },
            timeout=15,
        )
        response.raise_for_status()
    except Exception as exc:
        return {
            "mode": "simulated",
            "label": "Simulated WhatsApp",
            "live": False,
            "note": f"WhatsApp send failed ({type(exc).__name__}). The browser thread still has the reply. Not verified live.",
        }
    return {
        "mode": "whatsapp_cloud",
        "label": "WhatsApp Cloud API",
        "live": True,
        "note": "Graph API accepted the message. Not verified against a live WhatsApp account in tests.",
    }


def bhashini_tts(text: str, lang: str) -> dict:
    """Best-effort ULCA-shaped POST. Not verified against Bhashini. Browser speech remains the path the UI speaks."""
    if not config.bhashini_configured():
        return {
            "path": "browser",
            "ok": False,
            "live_verified": False,
            "note": "No Bhashini key and pipeline URL. The browser speaks.",
        }
    language = "ta" if lang == "ta" else "en"
    try:
        response = httpx.post(
            config.BHASHINI_PIPELINE_URL,
            headers={
                "Authorization": config.BHASHINI_API_KEY,
                "userID": config.BHASHINI_USER_ID,
            },
            json={
                "pipelineTasks": [
                    {"taskType": "tts", "config": {"language": {"sourceLanguage": language}}}
                ],
                "inputData": {"input": [{"source": text[:500]}]},
            },
            timeout=15,
        )
        response.raise_for_status()
    except Exception as exc:
        return {
            "path": "browser",
            "ok": False,
            "live_verified": False,
            "note": f"Bhashini call failed ({type(exc).__name__}). Browser speech used. Not verified live.",
        }
    return {
        "path": "bhashini",
        "ok": True,
        "live_verified": False,
        "note": "The pipeline URL returned a response. This body is a best-effort ULCA shape and was not verified against Bhashini.",
    }


def webhook_authorised(token: str | None) -> bool:
    secret = config.WEBHOOK_SECRET
    return bool(secret) and token == secret


def _dial_live(name: str, to_phone: str, script: str, call_id: int) -> str:
    if name == "twilio":
        return _dial_twilio(to_phone, script, call_id)
    if name == "exotel":
        return _dial_exotel(to_phone, script, call_id)
    raise RuntimeError("no live adapter")


def _dial_twilio(to_phone: str, script: str, call_id: int) -> str:
    if not config.PUBLIC_BASE_URL:
        raise RuntimeError("public url missing")
    action = f"{config.PUBLIC_BASE_URL}/api/channels/telephony/twilio?call_id={call_id}"
    if config.WEBHOOK_SECRET:
        action += f"&token={config.WEBHOOK_SECRET}"
    spoken = html.escape(script[:1500])
    twiml = (
        f'<Response><Gather numDigits="1" timeout="10" action="{html.escape(action)}">'
        f'<Say language="ta-IN">{spoken}</Say></Gather></Response>'
    )
    response = httpx.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_ACCOUNT_SID}/Calls.json",
        auth=(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN),
        data={"To": to_phone, "From": config.TWILIO_FROM, "Twiml": twiml},
        timeout=15,
    )
    response.raise_for_status()
    return str(response.json().get("sid", ""))


def _dial_exotel(to_phone: str, script: str, call_id: int) -> str:
    if not config.PUBLIC_BASE_URL:
        raise RuntimeError("public url missing")
    url = f"{config.PUBLIC_BASE_URL}/api/channels/telephony/exotel?call_id={call_id}"
    if config.WEBHOOK_SECRET:
        url += f"&token={config.WEBHOOK_SECRET}"
    response = httpx.post(
        f"https://api.exotel.com/v1/Accounts/{config.EXOTEL_SID}/Calls/connect.json",
        auth=(config.EXOTEL_API_KEY, config.EXOTEL_API_TOKEN),
        data={
            "From": to_phone,
            "To": config.EXOTEL_FROM,
            "CallerId": config.EXOTEL_FROM,
            "CallType": "trans",
            "Url": url,
            "CustomField": str(call_id),
        },
        timeout=15,
    )
    response.raise_for_status()
    payload = response.json()
    call = payload.get("Call") if isinstance(payload, dict) else None
    if isinstance(call, dict):
        return str(call.get("Sid", ""))
    return ""


def _call_note(name: str) -> str:
    if name == "simulated":
        return "No Twilio or Exotel credentials. Browser simulator only."
    return (
        f"{call_label(name)} credentials are set. The dial is a thin HTTP call and was not verified against a live account. "
        "If the dial fails, the same call opens in the browser simulator."
    )

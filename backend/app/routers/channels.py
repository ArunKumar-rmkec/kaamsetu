"""HTTP routes for Reach-out, Talk / WhatsApp, and the missed-call IVR."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import run as run_agent
from app.channels.adapters import adapter_status, webhook_authorised
from app.channels.apply import ChannelError
from app.channels.models import ChannelConsent, IvrSession, ReachCall
from app.deps import current_user, require_role
from app.models import Job, User

import app.channels.registry  # noqa: F401  — registers reach_out, local_chat, ivr_menu

router = APIRouter(prefix="/api/channels")


class TriggerIn(BaseModel):
    seeker_id: int | None = None
    force: bool = False


class KeyIn(BaseModel):
    key: str


class ChannelChatIn(BaseModel):
    message: str
    lang: str = "en"
    channel: str = "in_app"
    source: str = "typed"


def _db():
    from app.db import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _run(db: Session, name: str, payload: dict):
    try:
        return run_agent(db, name, payload)
    except ChannelError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc


@router.get("/status")
def status():
    return adapter_status()


@router.get("/reach/candidates")
def candidates(user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "official")
    return _run(db, "reach_out", {"action": "candidates"})


@router.post("/reach/prepare")
def prepare(user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "official")
    return _run(db, "reach_out", {"action": "prepare"})


@router.post("/reach/scan")
def scan(user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "official")
    return _run(db, "reach_out", {"action": "scan"})


@router.post("/reach/trigger")
def trigger(body: TriggerIn, user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "official")
    return _run(db, "reach_out", {"action": "trigger", "force": body.force, "seeker_id": body.seeker_id})


@router.get("/reach/{call_id}")
def read_call(call_id: int, user: User = Depends(current_user), db: Session = Depends(_db)):
    call = db.get(ReachCall, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    _can_drive_call(user, call)
    from app.channels.reach import get_call

    return get_call(db, call_id)


@router.post("/reach/{call_id}/answer")
def answer(call_id: int, user: User = Depends(current_user), db: Session = Depends(_db)):
    call = db.get(ReachCall, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    _can_drive_call(user, call)
    return _run(db, "reach_out", {"action": "answer", "call_id": call_id})


@router.post("/reach/{call_id}/key")
def key(call_id: int, body: KeyIn, user: User = Depends(current_user), db: Session = Depends(_db)):
    call = db.get(ReachCall, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    _can_drive_call(user, call)
    return _run(db, "reach_out", {"action": "key", "call_id": call_id, "key": body.key})


@router.get("/applications")
def applications(user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "employer")
    rows = db.scalars(
        select(ChannelConsent).where(
            ChannelConsent.employer_id == user.id,
            ChannelConsent.action == "apply",
            ChannelConsent.granted.is_(True),
        )
    ).all()
    items = []
    for row in rows:
        seeker = db.get(User, row.seeker_id)
        job = db.get(Job, row.job_id) if row.job_id else None
        call = None
        if row.channel == "reach_call" and row.match_id:
            call = db.scalar(select(ReachCall).where(ReachCall.match_id == row.match_id).order_by(ReachCall.id.desc()))
        items.append(
            {
                "consent_id": row.id,
                "channel": row.channel,
                "seeker_name": seeker.name if seeker else "",
                "seeker_phone": seeker.phone if seeker else "",
                "job_id": row.job_id,
                "job_title": job.title if job else "",
                "match_id": row.match_id,
                "key": row.key,
                "created_at": row.created_at.isoformat() if row.created_at else "",
                "label": call.label if call is not None else _channel_label(row.channel),
            }
        )
    items.sort(key=lambda item: item["consent_id"], reverse=True)
    return {"applications": items, "decided_by": "deterministic"}


@router.post("/chat")
def chat(body: ChannelChatIn, user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "seeker")
    return _run(
        db,
        "local_chat",
        {
            "user_id": user.id,
            "message": body.message,
            "lang": body.lang,
            "channel": body.channel,
            "source": body.source,
        },
    )


@router.get("/chat")
def chat_history(channel: str = "in_app", user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "seeker")
    from app.channels.chat import history

    label = "Simulated WhatsApp" if channel == "whatsapp" else "In-app chat"
    return {"channel": channel, "label": label, "messages": history(db, user.id, channel)}


@router.post("/ivr/start")
def ivr_start(user: User = Depends(current_user), db: Session = Depends(_db)):
    require_role(user, "seeker")
    return _run(db, "ivr_menu", {"action": "missed", "seeker_id": user.id})


@router.get("/ivr/{session_id}")
def ivr_read(session_id: int, user: User = Depends(current_user), db: Session = Depends(_db)):
    session = _own_ivr(db, user, session_id)
    from app.channels.ivr import get_session

    return get_session(db, session.id)


@router.post("/ivr/{session_id}/callback")
def ivr_callback(session_id: int, user: User = Depends(current_user), db: Session = Depends(_db)):
    _own_ivr(db, user, session_id)
    return _run(db, "ivr_menu", {"action": "event", "session_id": session_id, "event": "callback"})


@router.post("/ivr/{session_id}/answer")
def ivr_answer(session_id: int, user: User = Depends(current_user), db: Session = Depends(_db)):
    _own_ivr(db, user, session_id)
    return _run(db, "ivr_menu", {"action": "event", "session_id": session_id, "event": "answer"})


@router.post("/ivr/{session_id}/key")
def ivr_key(session_id: int, body: KeyIn, user: User = Depends(current_user), db: Session = Depends(_db)):
    _own_ivr(db, user, session_id)
    return _run(db, "ivr_menu", {"action": "event", "session_id": session_id, "event": body.key})


@router.post("/telephony/twilio")
async def twilio_webhook(call_id: int, token: str = "", digits: str = Form(default="", alias="Digits")):
    if not webhook_authorised(token):
        raise HTTPException(status_code=403, detail="Live telephony webhook is off")
    from app.db import SessionLocal

    db = SessionLocal()
    try:
        return _run(db, "reach_out", {"action": "key", "call_id": call_id, "key": digits})
    finally:
        db.close()


@router.post("/telephony/exotel")
async def exotel_webhook(request: Request, call_id: int, token: str = ""):
    if not webhook_authorised(token):
        raise HTTPException(status_code=403, detail="Live telephony webhook is off")
    form = await request.form()
    digit = str(form.get("digits") or form.get("Digits") or "")
    from app.db import SessionLocal

    db = SessionLocal()
    try:
        return _run(db, "reach_out", {"action": "key", "call_id": call_id, "key": digit})
    finally:
        db.close()


@router.get("/whatsapp/webhook")
def whatsapp_verify(request: Request):
    params = request.query_params
    from app.channels import config

    if not config.WHATSAPP_VERIFY_TOKEN:
        raise HTTPException(status_code=404, detail="WhatsApp webhook is off. No verify token is set.")
    if params.get("hub.verify_token") != config.WHATSAPP_VERIFY_TOKEN:
        raise HTTPException(status_code=403, detail="WhatsApp verify token did not match")
    challenge = params.get("hub.challenge") or "0"
    return int(challenge)


def _can_drive_call(user: User, call: ReachCall) -> None:
    if user.role == "official":
        return
    if user.role == "seeker" and user.id == call.seeker_id:
        return
    raise HTTPException(status_code=403, detail="This call is for the district desk or the seeker on the line")


def _own_ivr(db: Session, user: User, session_id: int) -> IvrSession:
    require_role(user, "seeker")
    session = db.get(IvrSession, session_id)
    if session is None or session.seeker_id != user.id:
        raise HTTPException(status_code=404, detail="IVR session not found")
    return session


def _channel_label(channel: str) -> str:
    return {
        "reach_call": "Simulated call",
        "whatsapp": "Simulated WhatsApp",
        "ivr": "Simulated IVR",
        "in_app": "In-app chat",
    }.get(channel, channel)

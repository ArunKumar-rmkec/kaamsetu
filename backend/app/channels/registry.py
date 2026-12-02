"""Register channel agents on the existing function registry. LangGraph is not used.

The HTTP routes call these handlers through the orchestrator, which logs every run.
The handlers do the work. A handler never lets a model decide an application.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.agents.orchestrator import register

from app.channels.chat import converse, load_profile
from app.channels.ivr import advance, start_missed
from app.channels.reach import answer_call, prepare_long_wait, press_key, scan_automatic, trigger_call


@register("reach_out")
def reach_out(payload: dict, db: Session) -> dict:
    action = payload.get("action")
    if action == "candidates":
        from app.channels.reach import list_candidates

        return {"candidates": list_candidates(db), "used_llm": False, "decided_by": "deterministic"}
    if action == "prepare":
        result = prepare_long_wait(db)
        result["used_llm"] = False
        return result
    if action == "scan":
        result = scan_automatic(db)
        result["used_llm"] = False
        return result
    if action == "trigger":
        mode = "force" if payload.get("force") else "cue"
        return trigger_call(db, mode=mode, seeker_id=payload.get("seeker_id"))
    if action == "answer":
        return answer_call(db, int(payload["call_id"]))
    if action == "key":
        return press_key(db, int(payload["call_id"]), str(payload.get("key", "")))
    from app.channels.apply import ChannelError

    raise ChannelError("Unknown reach action")


@register("local_chat")
def local_chat(payload: dict, db: Session) -> dict:
    from app.models import User

    user = db.get(User, int(payload["user_id"]))
    if user is None:
        from app.channels.apply import ChannelError

        raise ChannelError("Seeker not found")
    profile = load_profile(db, user)
    return converse(
        db,
        user=user,
        profile=profile,
        message=str(payload.get("message", "")),
        lang=str(payload.get("lang", "en")),
        channel=str(payload.get("channel", "in_app")),
        source=str(payload.get("source", "typed")),
    )


@register("ivr_menu")
def ivr_menu(payload: dict, db: Session) -> dict:
    action = payload.get("action")
    if action == "missed":
        return start_missed(db, int(payload["seeker_id"]))
    return advance(db, int(payload["session_id"]), str(payload.get("event", "")))

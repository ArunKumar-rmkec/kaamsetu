"""Tables for calls, chats, IVR sessions, and channel consent. Same metadata as the rest of the app."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base, utcnow


class ChannelConsent(Base):
    """One row for every channel consent, decline, or profile save. Apply reads this table."""

    __tablename__ = "channel_consents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seeker_id: Mapped[int] = mapped_column(Integer, index=True)
    employer_id: Mapped[int] = mapped_column(Integer, default=0)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    match_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    channel: Mapped[str] = mapped_column(String(20), index=True)
    action: Mapped[str] = mapped_column(String(40), index=True)
    key: Mapped[str] = mapped_column(String(20), default="")
    phrase: Mapped[str] = mapped_column(Text, default="")
    granted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ReachCall(Base):
    __tablename__ = "reach_calls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seeker_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    match_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    trigger: Mapped[str] = mapped_column(String(20), default="demo")
    mode: Mapped[str] = mapped_column(String(20), default="simulated")
    label: Mapped[str] = mapped_column(String(40), default="Simulated call")
    status: Mapped[str] = mapped_column(String(20), default="ringing", index=True)
    script_ta: Mapped[str] = mapped_column(Text, default="")
    script_en: Mapped[str] = mapped_column(Text, default="")
    facts_json: Mapped[str] = mapped_column(Text, default="{}")
    bypass_json: Mapped[str] = mapped_column(Text, default="[]")
    adapter_note: Mapped[str] = mapped_column(Text, default="")
    provider_sid: Mapped[str] = mapped_column(String(80), default="")
    key_pressed: Mapped[str] = mapped_column(String(8), default="")
    consent_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    answer_to_apply_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    answered_at: Mapped[datetime | None] = mapped_column(nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(nullable=True)


class IvrSession(Base):
    __tablename__ = "ivr_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seeker_id: Mapped[int] = mapped_column(Integer, index=True)
    state: Mapped[str] = mapped_column(String(20), default="missed", index=True)
    mode: Mapped[str] = mapped_column(String(20), default="simulated")
    label: Mapped[str] = mapped_column(String(40), default="Simulated IVR")
    last_key: Mapped[str] = mapped_column(String(8), default="")
    last_effect: Mapped[str] = mapped_column(String(40), default="")
    prompt_ta: Mapped[str] = mapped_column(Text, default="")
    prompt_en: Mapped[str] = mapped_column(Text, default="")
    consent_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    match_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class ChatThread(Base):
    __tablename__ = "chat_threads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seeker_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    channel: Mapped[str] = mapped_column(String(20), index=True)
    mode: Mapped[str] = mapped_column(String(20), default="simulated")
    label: Mapped[str] = mapped_column(String(40), default="In-app chat")
    pending_json: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    thread_id: Mapped[int] = mapped_column(ForeignKey("chat_threads.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text, default="")
    lang: Mapped[str] = mapped_column(String(8), default="en")
    source: Mapped[str] = mapped_column(String(20), default="typed")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

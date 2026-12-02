"""KaamSetu API. Run with uvicorn app.main:app."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.channels.models  # noqa: F401  — register voice, chat, and IVR tables
from app.config import CORS_ORIGINS
from app.db import engine
from app.models import Base
from app.routers.api import router
from app.routers.channels import router as channels_router
from app.routers.integrity_api import router as integrity_router

app = FastAPI(title="KaamSetu", version="0.2.0")
# A wildcard origin cannot send cookies. A public HTTPS host sets KAAMSETU_CORS_ORIGINS
# to the web origin; the browser then sends the bearer token on cross-origin calls.
_wildcard = CORS_ORIGINS == ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=not _wildcard,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    Base.metadata.create_all(engine)
app.include_router(router)
app.include_router(integrity_router)
app.include_router(channels_router)

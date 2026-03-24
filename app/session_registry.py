import asyncio
import json
import logging
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

logger = logging.getLogger(__name__)

Phase = Literal["idle", "running", "completed", "failed"]

@dataclass
class SessionRecord:
    session_id: str
    phase: Phase = "idle"
    step: str = ""
    last_error: str | None = None
    user_profile: dict[str, Any] | None = None
    job_search_results: list[dict[str, Any]] | None = None
    research_data: list[dict[str, Any]] | None = None
    application_drafts: list[dict[str, Any]] | None = None

_STORE_DIR = Path("data/sessions")
_STORE_DIR.mkdir(parents=True, exist_ok=True)
_STORE_LOCK = asyncio.Lock()

def _get_path(sid: str) -> Path:
    return _STORE_DIR / f"{sid}.json"

async def _load_session(sid: str) -> SessionRecord | None:
    path = _get_path(sid)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return SessionRecord(**data)
    except Exception as e:
        logger.error("Failed to load session %s: %s", sid, e)
        return None

async def _save_session(rec: SessionRecord) -> None:
    path = _get_path(rec.session_id)
    try:
        path.write_text(json.dumps(asdict(rec), indent=2), encoding="utf-8")
    except Exception as e:
        logger.error("Failed to save session %s: %s", rec.session_id, e)

def new_session_id() -> str:
    return str(uuid4())

async def get_or_create_session(session_id: str | None) -> tuple[str, SessionRecord]:
    async with _STORE_LOCK:
        sid = session_id or new_session_id()
        rec = await _load_session(sid)
        if not rec:
            rec = SessionRecord(session_id=sid)
            await _save_session(rec)
        return sid, rec

async def get_session(session_id: str) -> SessionRecord | None:
    async with _STORE_LOCK:
        return await _load_session(session_id)

async def update_session(session_id: str, **kwargs: Any) -> None:
    async with _STORE_LOCK:
        rec = await _load_session(session_id)
        if not rec:
            logger.warning("Session %s not found for update", session_id)
            return
        
        updated = False
        for k, v in kwargs.items():
            if hasattr(rec, k):
                # Only update if different
                if getattr(rec, k) != v:
                    setattr(rec, k, v)
                    updated = True
        
        if updated:
            await _save_session(rec)

async def touch_step(session_id: str, step: str, *, phase: Phase | None = None) -> None:
    kwargs: dict[str, Any] = {"step": step}
    if phase is not None:
        kwargs["phase"] = phase
    await update_session(session_id, **kwargs)

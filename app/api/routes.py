"""FastAPI routes: resume upload, LangGraph job workflow, status."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status

from app.agents.profile import run_profile_agent
from app.graph import build_career_graph
from app.models.schemas import (
    FindJobsRequest,
    FindJobsResponse,
    ResumeUploadRequest,
    ResumeUploadResponse,
    SessionStatusResponse,
    UserProfile,
)
from app.session_registry import get_or_create_session, get_session, update_session
from app.utils.ollama_client import OllamaClient, OllamaConnectionError
from app.utils.pdf_text import extract_text_from_pdf_bytes

logger = logging.getLogger(__name__)

# Max PDF size for resume upload (bytes).
MAX_RESUME_PDF_BYTES = 10 * 1024 * 1024

router = APIRouter()

_ollama: OllamaClient | None = None
_graph: Any = None


def get_ollama() -> OllamaClient:
    global _ollama
    if _ollama is None:
        _ollama = OllamaClient()
    return _ollama


def get_graph() -> Any:
    global _graph
    if _graph is None:
        _graph = build_career_graph(get_ollama())
    return _graph


async def _run_find_jobs(session_id: str, body: FindJobsRequest) -> None:
    ollama = get_ollama()
    graph = get_graph()
    rec = await get_session(session_id)
    if not rec or not rec.user_profile:
        await update_session(session_id, phase="failed", last_error="No profile for session; upload resume first.")
        await update_session(session_id, step="failed")
        return

    await update_session(session_id, phase="running", step="starting", last_error=None)

    initial: dict[str, Any] = {
        "session_id": session_id,
        "user_profile": rec.user_profile,
        "search_query": body.search_query,
        "max_jobs": body.max_jobs,
        "job_search_results": [],
        "research_data": [],
        "application_drafts": [],
        "step_summary": "",
        "messages": [],
    }

    try:
        await graph.ainvoke(initial)
    except Exception as e:
        logger.exception("LangGraph failed")
        await update_session(session_id, phase="failed", step="failed", last_error=str(e))


@router.post("/upload-resume", response_model=ResumeUploadResponse)
async def upload_resume(body: ResumeUploadRequest) -> ResumeUploadResponse:
    ollama = get_ollama()
    sid, _rec = await get_or_create_session(body.session_id)
    await update_session(sid, phase="running", step="profile_agent")

    try:
        profile_dict = await run_profile_agent(ollama, body.resume_text)
    except OllamaConnectionError as e:
        await update_session(sid, phase="failed", step="profile_agent", last_error=str(e))
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)) from e
    except (ValueError, ValidationError) as e:
        await update_session(sid, phase="failed", step="profile_agent", last_error=str(e))
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    except Exception as e:
        logger.exception("Unexpected error in upload_resume")
        await update_session(sid, phase="failed", step="profile_agent", last_error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="An internal error occurred.") from e

    await update_session(sid, phase="completed", step="profile_ready", user_profile=profile_dict, last_error=None)

    try:
        profile = UserProfile.model_validate(profile_dict)
        return ResumeUploadResponse(session_id=sid, profile=profile, message="Profile extracted.")
    except ValidationError as e:
        logger.error("Final profile validation failed: %s", e)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Parsed profile is invalid.") from e


@router.post("/upload-resume-pdf", response_model=ResumeUploadResponse)
async def upload_resume_pdf(
    file: UploadFile = File(..., description="Resume as PDF"),
    session_id: str | None = Form(None),
) -> ResumeUploadResponse:
    """Extract text from a PDF server-side, then run the same ProfileAgent as JSON upload."""
    name = (file.filename or "").lower()
    if not name.endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF files are supported.",
        )

    raw = await file.read()
    if len(raw) > MAX_RESUME_PDF_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"PDF must be under {MAX_RESUME_PDF_BYTES // (1024 * 1024)} MB.",
        )

    try:
        logger.info("Extracting text from PDF (%d bytes)", len(raw))
        resume_text = extract_text_from_pdf_bytes(raw)
        logger.info("Extracted %d characters of text", len(resume_text))
    except (ValueError, Exception) as e:
        logger.warning("PDF extraction failed: %s", e)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e

    if len(resume_text.strip()) < 20:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Extracted text is too short. Try a text-based PDF or paste your resume.",
        )

    ollama = get_ollama()
    sid, _rec = await get_or_create_session(session_id)
    await update_session(sid, phase="running", step="profile_agent")

    try:
        profile_dict = await run_profile_agent(ollama, resume_text)
    except OllamaConnectionError as e:
        await update_session(sid, phase="failed", step="profile_agent", last_error=str(e))
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)) from e
    except (ValueError, ValidationError) as e:
        await update_session(sid, phase="failed", step="profile_agent", last_error=str(e))
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    except Exception as e:
        logger.exception("Unexpected error in upload_resume_pdf")
        await update_session(sid, phase="failed", step="profile_agent", last_error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="An internal error occurred.") from e

    await update_session(sid, phase="completed", step="profile_ready", user_profile=profile_dict, last_error=None)

    try:
        profile = UserProfile.model_validate(profile_dict)
        return ResumeUploadResponse(session_id=sid, profile=profile, message="Profile extracted from PDF.")
    except ValidationError as e:
        logger.error("Final profile validation failed: %s", e)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Parsed profile is invalid.") from e


@router.post("/find-jobs", response_model=FindJobsResponse)
async def find_jobs(body: FindJobsRequest) -> FindJobsResponse:
    rec = await get_session(body.session_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown session_id")

    asyncio.create_task(_run_find_jobs(body.session_id, body))
    return FindJobsResponse(session_id=body.session_id, status="started", message="Workflow started.")


@router.get("/status", response_model=SessionStatusResponse)
async def get_status(session_id: str = Query(..., description="Session id returned by POST /upload-resume")) -> SessionStatusResponse:
    rec = await get_session(session_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown session_id")

    return SessionStatusResponse(
        session_id=rec.session_id,
        phase=rec.phase,
        step=rec.step,
        last_error=rec.last_error,
        user_profile=rec.user_profile,
        job_search_results=rec.job_search_results,
        research_data=rec.research_data,
        application_drafts=rec.application_drafts,
    )

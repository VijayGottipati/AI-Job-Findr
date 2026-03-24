"""
FastAPI entrypoint — Career Coach & Job Matcher.

API + optional SPA (after `npm run build` in `frontend/`):
  uvicorn app.main:app --reload --host 0.0.0.0 --port 8080

Dev (Vite on 5173, API on 8080): CORS allows the Vite origin.

Requires Ollama at http://localhost:11434 with models:
  - phi3.5
  - nomic-embed-text
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router

logging.basicConfig(level=logging.INFO)

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

app = FastAPI(
    title="Career Coach & Job Matcher",
    version="0.1.0",
    description="Local Ollama + LangGraph + ChromaDB (mock jobs, JSearch-ready).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="spa")

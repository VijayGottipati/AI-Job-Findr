"""
Job listing helpers — mock listings plus SerpAPI-backed research formatting.

Live JSearch integration lives in `app/utils/jsearch_client.py` and is enabled when
`JSEARCH_RAPIDAPI_KEY` is set (see `.env.example`). MatcherAgent falls back to mock
listings if JSearch errors.

Company research via SerpAPI is implemented in `app/utils/serpapi_client.py` when
`SERPAPI_KEY` is set.

Never commit API keys; use `.env` locally and confirm provider ToS for storage in ChromaDB.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def _jid(*parts: str) -> str:
    h = hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]
    return f"mock-{h}"


def mock_search_jobs(
    *,
    query: str,
    user_skills: list[str],
    limit: int = 8,
) -> list[dict[str, Any]]:
    """
    Return fake job postings shaped like normalized JSearch rows.

    `query` and `user_skills` influence ordering labels only (for demos).
    """
    skills_hint = ", ".join(user_skills[:5]) if user_skills else "generalist"
    base: list[dict[str, Any]] = [
        {
            "id": _jid("backend", query),
            "title": "Backend Engineer (Python)",
            "company": "Northwind Labs",
            "location": "Remote (US)",
            "description": (
                "Build FastAPI services, LangGraph workflows, and data pipelines. "
                f"Nice to have: {skills_hint}."
            ),
            "employment_type": "full_time",
            "apply_link": "https://example.com/apply/northwind-backend",
        },
        {
            "id": _jid("ml", query),
            "title": "ML Engineer — LLM Applications",
            "company": "Contoso AI",
            "location": "Hybrid — Seattle",
            "description": (
                "Ship retrieval, embeddings, and evaluation for production LLM features. "
                "Experience with local inference (Ollama) is a plus."
            ),
            "employment_type": "full_time",
            "apply_link": "https://example.com/apply/contoso-ml",
        },
        {
            "id": _jid("data", query),
            "title": "Data Platform Engineer",
            "company": "Fabrikam Data",
            "location": "Remote",
            "description": (
                "Own batch + streaming ingestion, vector stores, and observability. "
                "Keywords from profile: " + skills_hint
            ),
            "employment_type": "full_time",
            "apply_link": "https://example.com/apply/fabrikam-data",
        },
    ]
    i = len(base)
    while len(base) < limit:
        base.append(
            {
                "id": _jid("extra", query, str(i)),
                "title": f"Software Engineer {i}",
                "company": f"Mock Corp {i}",
                "location": "Remote",
                "description": f"Role {i} matching search: {query[:80]}",
                "employment_type": "contract",
                "apply_link": f"https://example.com/apply/mock-{i}",
            }
        )
        i += 1

    return base[:limit]


def build_research_from_serp(
    job: dict[str, Any],
    snippets: list[dict[str, str]],
) -> dict[str, Any]:
    """Turn SerpAPI organic snippets into the same shape as `mock_company_research`."""
    company = str(job.get("company") or "Unknown")
    title = str(job.get("title") or "Role")
    points: list[str] = []
    for s in snippets[:6]:
        t = s.get("title") or ""
        sn = (s.get("snippet") or "")[:320]
        if t or sn:
            points.append(f"{t} — {sn}".strip(" —"))
    if not points:
        points = [f"No snippet results for {company} (try a broader query)."]
    return {
        "job_id": job.get("id"),
        "company": company,
        "summary_points": points[:5],
        "risks_or_unknowns": [
            "Snippets are third-party search results; verify on the employer site.",
            "Compensation and tech stack may be missing or outdated.",
        ],
        "raw_notes": json.dumps(
            {"source": "serpapi_google", "role": title, "snippets": snippets[:4]},
            ensure_ascii=False,
        )[:2500],
    }


def mock_company_research(job: dict[str, Any]) -> dict[str, Any]:
    """Simulated company / role research for a single job (replace with web search + LLM)."""
    company = str(job.get("company") or "Unknown")
    title = str(job.get("title") or "Role")
    return {
        "job_id": job.get("id"),
        "company": company,
        "summary_points": [
            f"{company} is hiring for {title}; mission-driven product org (mock).",
            "Culture signals: async-first, strong written communication (mock).",
            "Interview themes likely: system design, pragmatic ML, shipping velocity (mock).",
        ],
        "risks_or_unknowns": [
            "Compensation band not verified (mock).",
            "Tech stack details may differ from posting (mock).",
        ],
        "raw_notes": json.dumps({"source": "mock_research", "company": company})[:500],
    }

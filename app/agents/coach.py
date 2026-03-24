"""CoachAgent: cover letter drafts from compact context (Phi-3.5 JSON-only)."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.utils.ollama_client import OllamaClient, OllamaConnectionError

logger = logging.getLogger(__name__)

COACH_SYSTEM = """You write a tailored cover letter for a SPECIFIC job based on a user profile.
Reply with ONE JSON object only. No markdown.
Schema:
{
  "job_id": string,
  "company": string,
  "title": string,
  "cover_letter": string (250-350 words),
  "tone_notes": string (short match explanation)
}
Rules:
- Use ONLY facts from the input; do not invent credentials.
- Professional, concise, no placeholders like [Company]."""


def _compact_jobs(jobs: list[dict[str, Any]], *, desc_limit: int = 450) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for j in jobs:
        desc = str(j.get("description") or "")
        out.append(
            {
                "id": j.get("id"),
                "title": j.get("title"),
                "company": j.get("company"),
                "location": j.get("location"),
                "description": desc[:desc_limit],
                "match_score": j.get("match_score"),
            }
        )
    return out


def _compact_research(rows: list[dict[str, Any]], *, limit: int = 600) -> list[dict[str, Any]]:
    slim: list[dict[str, Any]] = []
    for r in rows:
        slim.append(
            {
                "job_id": r.get("job_id"),
                "company": r.get("company"),
                "summary_points": (r.get("summary_points") or [])[:5],
                "risks_or_unknowns": (r.get("risks_or_unknowns") or [])[:3],
                "raw_notes": str(r.get("raw_notes") or "")[:limit],
            }
        )
    return slim


async def run_coach_agent(
    ollama: OllamaClient,
    *,
    user_profile: dict[str, Any],
    jobs: list[dict[str, Any]],
    research: list[dict[str, Any]],
    step_summary: str,
) -> list[dict[str, Any]]:
    """Generate cover letters one-by-one to avoid massive single-request timeouts."""
    up = {
        "skills": (user_profile.get("skills") or [])[:40],
        "summary": str(user_profile.get("summary") or "")[:1200],
        "seniority": user_profile.get("seniority"),
        "years_experience": user_profile.get("years_experience"),
    }
    
    # Map research by job_id for easy lookup
    res_map = {r.get("job_id"): r for r in research}
    
    out: list[dict[str, Any]] = []
    for i, j in enumerate(jobs):
        job_id = j.get("id")
        logger.info("Coach Agent: Generating draft %d/%d for job %s", i+1, len(jobs), job_id)
        
        payload = {
            "user_profile": up,
            "job": _compact_jobs([j])[0],
            "research": _compact_research([res_map.get(job_id)])[0] if res_map.get(job_id) else {},
            "rolling_summary": step_summary[:2000],
        }
        user_prompt = json.dumps(payload, ensure_ascii=False)
        
        try:
            # Generate one draft per call
            data = await ollama.chat_json(user_prompt, system=COACH_SYSTEM, temperature=0.2)
            if isinstance(data, dict) and data.get("cover_letter"):
                out.append({
                    "job_id": str(job_id or ""),
                    "company": str(data.get("company") or j.get("company") or ""),
                    "title": str(data.get("title") or j.get("title") or ""),
                    "cover_letter": str(data.get("cover_letter") or ""),
                    "tone_notes": str(data.get("tone_notes") or ""),
                })
        except Exception as e:
            logger.warning("Failed to generate draft for job %s: %s", job_id, e)
            continue
            
    return out

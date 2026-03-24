"""MatcherAgent: mock job search + embedding ranker (Chroma upsert for persistence)."""

from __future__ import annotations

import logging
import math
from typing import Any, Sequence

from app.config import settings
from app.utils.chroma_store import get_collection, upsert_jobs
from app.utils.job_service import mock_search_jobs
from app.utils.jsearch_client import JSearchError, search_jobs as jsearch_search_jobs
from app.utils.ollama_client import OllamaClient, OllamaConnectionError

logger = logging.getLogger(__name__)


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        logger.warning("Matcher: Zero vector detected (na=%.4f, nb=%.4f)", na, nb)
        return 0.0
    return dot / (na * nb)


def _profile_text(profile: dict[str, Any]) -> str:
    skills = profile.get("skills") or []
    if isinstance(skills, list):
        sk = ", ".join(str(s) for s in skills[:50])
    elif isinstance(skills, str):
        sk = skills
    else:
        sk = str(skills)

    parts = [
        str(profile.get("summary") or ""),
        f"Skills: {sk}",
        str(profile.get("seniority") or ""),
    ]
    return "\n".join(p for p in parts if p).strip()[:8000]


async def run_matcher_agent(
    ollama: OllamaClient,
    *,
    user_profile: dict[str, Any],
    search_query: str,
    max_jobs: int,
) -> list[dict[str, Any]]:
    """
    Fetch jobs (JSearch when `JSEARCH_RAPIDAPI_KEY` is set, else mock), then rank by embeddings.

    See `app/utils/jsearch_client.py` and `app/utils/job_service.py`.
    """
    skills = user_profile.get("skills") if isinstance(user_profile.get("skills"), list) else []
    skills_list = [str(s) for s in skills][:50]
    fetch_limit = max(12, max_jobs * 2)
    if settings.jsearch_rapidapi_key and settings.jsearch_rapidapi_key.strip():
        try:
            jobs = await jsearch_search_jobs(query=search_query, limit=fetch_limit)
        except JSearchError as e:
            logger.warning("JSearch failed, using mock listings: %s", e)
            jobs = mock_search_jobs(query=search_query, user_skills=skills_list, limit=fetch_limit)
    else:
        jobs = mock_search_jobs(query=search_query, user_skills=skills_list, limit=fetch_limit)

    ptext = _profile_text(user_profile)
    try:
        pvec = await ollama.embed_one(ptext)
        texts = [
            f"{j.get('title','')}\n{j.get('company','')}\n{j.get('description','')}"[:8000] for j in jobs
        ]
        jvecs = await ollama.embed(texts)
        logger.info("Matcher: Profile vector length: %d, Job vectors: %d", len(pvec), len(jvecs))
    except OllamaConnectionError:
        raise

    scored: list[tuple[dict[str, Any], list[float]]] = []
    for i, (j, v) in enumerate(zip(jobs, jvecs, strict=True)):
        score = _cosine(pvec, v)
        if i < 3:
            logger.info("  Job %d match score: %.4f (v_len: %d)", i, score, len(v))
        row = dict(j)
        row["match_score"] = round(float(score), 6)
        scored.append((row, v))

    scored.sort(key=lambda t: float(t[0].get("match_score") or 0.0), reverse=True)
    top = scored[:max_jobs]
    out = [t[0] for t in top]
    out_vecs = [t[1] for t in top]

    try:
        coll = get_collection()
        upsert_jobs(coll, out, out_vecs)
    except Exception as e:
        logger.warning("Chroma upsert skipped: %s", e)

    return out

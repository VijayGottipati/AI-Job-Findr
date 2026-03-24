"""
JSearch via RapidAPI (GET https://jsearch.p.rapidapi.com/search).

Set `JSEARCH_RAPIDAPI_KEY` in the environment (see `.env.example`). Never commit keys.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

JSEARCH_SEARCH_URL = "https://jsearch.p.rapidapi.com/search"


class JSearchError(Exception):
    """Raised when JSearch returns an error or an unexpected payload."""


def _norm_employment(raw: str | None) -> str:
    if not raw:
        return ""
    u = raw.upper()
    if "FULL" in u:
        return "full_time"
    if "PART" in u:
        return "part_time"
    if "CONTRACT" in u:
        return "contract"
    if "INTERN" in u:
        return "intern"
    return raw.lower().replace(" ", "_")


def _location(job: dict[str, Any]) -> str:
    city = job.get("job_city") or job.get("city") or ""
    state = job.get("job_state") or job.get("state") or ""
    country = job.get("job_country") or job.get("country") or ""
    parts = [str(p).strip() for p in (city, state, country) if p]
    return ", ".join(parts) if parts else ""


def normalize_jsearch_job(raw: dict[str, Any]) -> dict[str, Any]:
    """Map a JSearch `data[]` item to our internal job shape."""
    jid = raw.get("job_id") or raw.get("id")
    title = raw.get("job_title") or raw.get("title") or ""
    company = raw.get("employer_name") or raw.get("company") or ""
    desc = raw.get("job_description") or raw.get("description") or ""
    apply_link = raw.get("job_apply_link") or raw.get("apply_link") or raw.get("job_apply_is_direct") or ""
    if isinstance(apply_link, bool):
        apply_link = ""
    emp = _norm_employment(
        str(raw.get("job_employment_type") or raw.get("employment_type") or raw.get("job_employment_types") or "")
    )
    loc = _location(raw) or str(raw.get("job_location") or raw.get("location") or "")

    fallback = hashlib.sha256(f"{title}|{company}".encode()).hexdigest()[:16]
    return {
        "id": str(jid or f"jsearch-{fallback}"),
        "title": str(title),
        "company": str(company),
        "location": loc,
        "description": str(desc)[:12000],
        "employment_type": emp or "unknown",
        "apply_link": str(apply_link) if apply_link else "",
    }


async def search_jobs(
    *,
    query: str,
    limit: int,
    country: str | None = None,
    page: int = 1,
    timeout_s: float = 60.0,
) -> list[dict[str, Any]]:
    """
    Fetch up to `limit` jobs from JSearch (first page; expand with `page` if needed).

    Raises:
        JSearchError: missing key, HTTP error, or invalid JSON.
    """
    key = settings.jsearch_rapidapi_key
    if not key or not key.strip():
        raise JSearchError("JSEARCH_RAPIDAPI_KEY is not set.")

    host = settings.jsearch_rapidapi_host
    cc = country or settings.jsearch_country

    params: dict[str, Any] = {
        "query": query,
        "page": page,
        "num_pages": 1,
        "country": cc,
    }

    headers = {
        "X-RapidAPI-Key": key.strip(),
        "X-RapidAPI-Host": host,
    }

    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            r = await client.get(JSEARCH_SEARCH_URL, params=params, headers=headers)
    except httpx.RequestError as e:
        raise JSearchError(f"JSearch request failed: {e}") from e

    if r.status_code >= 400:
        raise JSearchError(f"JSearch HTTP {r.status_code}: {r.text[:500]}")

    try:
        payload = r.json()
    except ValueError as e:
        raise JSearchError("JSearch returned non-JSON body.") from e

    data = payload.get("data")
    if not isinstance(data, list):
        logger.warning("JSearch unexpected shape: %s", list(payload.keys()) if isinstance(payload, dict) else type(payload))
        data = []

    out: list[dict[str, Any]] = []
    for raw in data:
        if isinstance(raw, dict):
            out.append(normalize_jsearch_job(raw))
        if len(out) >= limit:
            break

    return out[:limit]

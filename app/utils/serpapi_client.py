"""
SerpAPI Google search snippets for lightweight company research.

Set `SERPAPI_KEY` in the environment (see `.env.example`). Never commit keys.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

SERPAPI_SEARCH_URL = "https://serpapi.com/search.json"


class SerpAPIError(Exception):
    """Raised when SerpAPI returns an error or unexpected payload."""


async def fetch_company_snippets(
    *,
    company: str,
    job_title: str,
    num_results: int = 5,
    timeout_s: float = 45.0,
) -> list[dict[str, str]]:
    """
    Return short title/snippet dicts from organic results for a company-focused query.

    Raises:
        SerpAPIError: missing key or HTTP/JSON error.
    """
    key = settings.serpapi_key
    if not key or not key.strip():
        raise SerpAPIError("SERPAPI_KEY is not set.")

    q = f'"{company}" careers culture reviews'
    if job_title:
        q += f" {job_title.split()[0] if job_title else ''}"

    params: dict[str, Any] = {
        "engine": "google",
        "q": q.strip(),
        "api_key": key.strip(),
        "num": min(num_results, 10),
    }

    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            r = await client.get(SERPAPI_SEARCH_URL, params=params)
    except httpx.RequestError as e:
        raise SerpAPIError(f"SerpAPI request failed: {e}") from e

    if r.status_code >= 400:
        raise SerpAPIError(f"SerpAPI HTTP {r.status_code}: {r.text[:400]}")

    try:
        payload = r.json()
    except ValueError as e:
        raise SerpAPIError("SerpAPI returned non-JSON body.") from e

    err = payload.get("error")
    if err:
        raise SerpAPIError(str(err))

    organic = payload.get("organic_results")
    if not isinstance(organic, list):
        return []

    out: list[dict[str, str]] = []
    for item in organic[:num_results]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "")
        snippet = str(item.get("snippet") or "")
        if not snippet and isinstance(item.get("snippet_highlighted_words"), list):
            snippet = " ".join(str(x) for x in item["snippet_highlighted_words"])
        link = str(item.get("link") or "")
        if title or snippet:
            out.append({"title": title, "snippet": snippet[:800], "link": link})

    return out

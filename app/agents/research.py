"""ResearchAgent: mock research, or SerpAPI Google snippets when `SERPAPI_KEY` is set."""

from __future__ import annotations

import logging
from typing import Any

from app.config import settings
from app.utils.job_service import build_research_from_serp, mock_company_research
from app.utils.serpapi_client import SerpAPIError, fetch_company_snippets

logger = logging.getLogger(__name__)


async def run_research_agent(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Produce research notes per job.

    When `SERPAPI_KEY` is set, calls SerpAPI (Google organic) for company-focused queries.
    On SerpAPI errors, falls back to mock text for that job.
    """
    out: list[dict[str, Any]] = []
    use_serp = bool(settings.serpapi_key and settings.serpapi_key.strip())

    for j in jobs:
        if use_serp:
            try:
                company = str(j.get("company") or "")
                title = str(j.get("title") or "")
                snippets = await fetch_company_snippets(company=company, job_title=title)
                out.append(build_research_from_serp(j, snippets))
            except SerpAPIError as e:
                logger.warning("SerpAPI failed for %s: %s", j.get("company"), e)
                out.append(mock_company_research(j))
        else:
            out.append(mock_company_research(j))

    return out

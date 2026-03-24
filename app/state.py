"""
LangGraph shared state.

All agents read/write these keys. Keep payloads JSON-serializable dicts/lists
so they can be logged, persisted, and sent to Phi-3.5 as compact context.
"""

from typing import Annotated, Any, TypedDict

from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage


class CareerAgentState(TypedDict, total=False):
    """Stateful multi-agent graph state."""

    # Correlates with FastAPI session registry for GET /status.
    session_id: str
    # MatcherAgent inputs (from POST /find-jobs).
    search_query: str
    max_jobs: int
    # Parsed resume / user facts (skills, summary, preferences).
    user_profile: dict[str, Any]
    # Ranked job postings from MatcherAgent (mock or JSearch-backed).
    job_search_results: list[dict[str, Any]]
    # Per-job company research snippets.
    research_data: list[dict[str, Any]]
    # Generated cover letters keyed by job id or index.
    application_drafts: list[dict[str, Any]]
    # Short rolling summary of prior steps (keeps Phi-3.5 context small).
    step_summary: str
    # LangGraph message history for optional tooling / debugging.
    messages: Annotated[list[BaseMessage], add_messages]

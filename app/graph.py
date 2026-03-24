"""
LangGraph workflow: Matcher → summarize → Research → summarize → Coach → finalize.

Phi-3.5 optimization: `summarize_for_next_agent` compresses prior outputs so the
coach sees a small rolling summary plus structured JSON, not full raw payloads.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph

from app.agents.coach import run_coach_agent
from app.agents.matcher import run_matcher_agent
from app.agents.research import run_research_agent
from app.session_registry import touch_step, update_session
from app.state import CareerAgentState
from app.utils.ollama_client import OllamaClient
from app.utils.summarize import summarize_for_next_agent

logger = logging.getLogger(__name__)


def build_career_graph(ollama: OllamaClient) -> Any:
    """Compile the LangGraph; call with `await graph.ainvoke(initial_state)`."""

    async def matcher_node(state: CareerAgentState) -> dict[str, Any]:
        sid = state.get("session_id") or ""
        await touch_step(sid, "matcher", phase="running")
        jobs = await run_matcher_agent(
            ollama,
            user_profile=state.get("user_profile") or {},
            search_query=state.get("search_query") or "software engineer",
            max_jobs=int(state.get("max_jobs") or 6),
        )
        await update_session(sid, job_search_results=jobs)
        msg = AIMessage(content=f"matcher: selected {len(jobs)} jobs")
        return {"job_search_results": jobs, "messages": [msg]}

    async def summarize_after_matcher(state: CareerAgentState) -> dict[str, Any]:
        sid = state.get("session_id") or ""
        await touch_step(sid, "summarize_after_matcher", phase="running")
        summary = await summarize_for_next_agent(
            ollama,
            label="matcher",
            payload={"job_search_results": state.get("job_search_results") or []},
            previous_summary=state.get("step_summary") or "",
        )
        return {"step_summary": summary}

    async def research_node(state: CareerAgentState) -> dict[str, Any]:
        sid = state.get("session_id") or ""
        await touch_step(sid, "research", phase="running")
        jobs = state.get("job_search_results") or []
        research = await run_research_agent(jobs)
        await update_session(sid, research_data=research)
        msg = AIMessage(content=f"research: {len(research)} notes")
        return {"research_data": research, "messages": [msg]}

    async def summarize_after_research(state: CareerAgentState) -> dict[str, Any]:
        sid = state.get("session_id") or ""
        await touch_step(sid, "summarize_after_research", phase="running")
        summary = await summarize_for_next_agent(
            ollama,
            label="research",
            payload={"research_data": state.get("research_data") or []},
            previous_summary=state.get("step_summary") or "",
        )
        return {"step_summary": summary}

    async def coach_node(state: CareerAgentState) -> dict[str, Any]:
        sid = state.get("session_id") or ""
        await touch_step(sid, "coach", phase="running")
        drafts = await run_coach_agent(
            ollama,
            user_profile=state.get("user_profile") or {},
            jobs=state.get("job_search_results") or [],
            research=state.get("research_data") or [],
            step_summary=state.get("step_summary") or "",
        )
        await update_session(sid, application_drafts=drafts)
        msg = AIMessage(content=f"coach: {len(drafts)} drafts")
        return {"application_drafts": drafts, "messages": [msg]}

    async def finalize_node(state: CareerAgentState) -> dict[str, Any]:
        sid = state.get("session_id") or ""
        # Update data FIRST, then mark as completed to avoid race conditions with polling
        await update_session(
            sid,
            job_search_results=state.get("job_search_results"),
            research_data=state.get("research_data"),
            application_drafts=state.get("application_drafts"),
            last_error=None,
        )
        await touch_step(sid, "completed", phase="completed")
        return {}

    builder = StateGraph(CareerAgentState)
    builder.add_node("matcher", matcher_node)
    builder.add_node("summarize_after_matcher", summarize_after_matcher)
    builder.add_node("research", research_node)
    builder.add_node("summarize_after_research", summarize_after_research)
    builder.add_node("coach", coach_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "matcher")
    builder.add_edge("matcher", "summarize_after_matcher")
    builder.add_edge("summarize_after_matcher", "research")
    builder.add_edge("research", "summarize_after_research")
    builder.add_edge("summarize_after_research", "coach")
    builder.add_edge("coach", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile()

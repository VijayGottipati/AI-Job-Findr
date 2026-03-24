"""Compress prior agent outputs for the next Phi-3.5 call (small context windows)."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.utils.ollama_client import OllamaClient, OllamaConnectionError

logger = logging.getLogger(__name__)

SUMMARY_SYSTEM = """You are a compression assistant. Output a single JSON object only, no markdown.
Keys: "summary" (string, max 800 characters), "key_facts" (array of short strings, max 8 items).
Summarize the INPUT for the next specialist agent; drop fluff; keep facts useful for job matching and writing cover letters."""


async def summarize_for_next_agent(
    ollama: OllamaClient,
    *,
    label: str,
    payload: dict[str, Any],
    previous_summary: str,
) -> str:
    """
    Merge `previous_summary` with new structured `payload` into a short summary string.
    On failure, returns a truncated JSON string so the graph can continue.
    """
    body = {
        "step": label,
        "previous_summary": previous_summary[:2000],
        "new_data": payload,
    }
    user = json.dumps(body, ensure_ascii=False)[:12000]
    logger.info("Summarization stage '%s': sending %d characters to Ollama (previous summary len: %d)", 
                label, len(user), len(previous_summary))
    try:
        data = await ollama.chat_json(user, system=SUMMARY_SYSTEM, temperature=0.1)
        if isinstance(data, dict):
            parts = [str(data.get("summary", "")).strip()]
            facts = data.get("key_facts")
            if isinstance(facts, list):
                parts.extend(str(f) for f in facts[:8])
            return "\n".join(p for p in parts if p)[:2500]
    except (OllamaConnectionError, ValueError) as e:
        logger.warning("Summarization fallback: %s", e)

    # Fallback: deterministic tiny context
    return f"{label}: {json.dumps(payload, ensure_ascii=False)[:1500]}"

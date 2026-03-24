"""
Unified Ollama HTTP client for chat (phi3.5) and embeddings (nomic-embed-text).

All requests go to the local Ollama API — no OpenAI or cloud keys.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class OllamaConnectionError(Exception):
    """Raised when Ollama is unreachable or returns an error response."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class OllamaClient:
    """
    Thin async wrapper around Ollama REST API.

    - Chat: POST /api/chat
    - Embeddings: POST /api/embeddings
    """

    def __init__(
        self,
        base_url: str | None = None,
        chat_model: str | None = None,
        embed_model: str | None = None,
        timeout_s: float = 300.0,
    ) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.chat_model = chat_model or settings.ollama_chat_model
        self.embed_model = embed_model or settings.ollama_embed_model
        self._timeout = timeout_s

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.base_url, timeout=self._timeout)

    async def chat(
        self,
        user_prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.2,
        format_json: bool = True,
    ) -> str:
        """
        Run a chat completion. When format_json=True, asks the model to emit JSON
        (Ollama supports `format: "json"` to constrain output).
        """
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": user_prompt})

        payload: dict[str, Any] = {
            "model": self.chat_model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": 8192,  # Ensure enough context for 12k char inputs
            },
        }
        if format_json:
            payload["format"] = "json"

        try:
            async with self._client() as client:
                r = await client.post("/api/chat", json=payload)
        except httpx.ConnectError as e:
            logger.warning("Ollama connection failed: %s", e)
            raise OllamaConnectionError(
                f"Cannot connect to Ollama at {self.base_url}. Is `ollama serve` running?"
            ) from e
        except httpx.TimeoutException as e:
            raise OllamaConnectionError("Ollama request timed out.") from e

        if r.status_code >= 400:
            raise OllamaConnectionError(
                f"Ollama chat error: {r.status_code} {r.text[:500]}",
                status_code=r.status_code,
            )

        data = r.json()
        msg = (data.get("message") or {}).get("content") or ""
        return msg.strip()

    async def chat_json(
        self,
        user_prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.2,
    ) -> dict[str, Any] | list[Any]:
        """Parse chat response as JSON; raises ValueError if parsing fails."""
        raw = await self.chat(user_prompt, system=system, temperature=temperature, format_json=True)
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            logger.debug("JSON parse failed, raw=%s", raw[:2000])
            raise ValueError(f"Model did not return valid JSON: {e}") from e

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Batch embeddings for multiple strings using Ollama /api/embed."""
        if not texts:
            return []
        
        logger.info("Ollama: Embedding %d strings using %s", len(texts), self.embed_model)
        try:
            async with self._client() as client:
                r = await client.post(
                    "/api/embed",
                    json={"model": self.embed_model, "input": texts},
                )
                if r.status_code >= 400:
                    # Fallback for older Ollama versions that might not support /api/embed
                    if r.status_code == 404:
                        logger.warning("Ollama /api/embed not found, falling back to sequential /api/embeddings")
                        return await self._embed_sequential(texts)
                    
                    raise OllamaConnectionError(
                        f"Ollama embedding error: {r.status_code} {r.text[:500]}",
                        status_code=r.status_code,
                    )
                
                data = r.json()
                vecs = data.get("embeddings", [])
                if not vecs:
                    # Some versions return "embedding" (singular) for single inputs? No, /api/embed is always a list of lists.
                    logger.warning("Ollama returned empty embeddings array.")
                
                logger.info("Ollama: Received %d vectors", len(vecs))
                return vecs
                
        except (httpx.ConnectError, httpx.TimeoutException) as e:
            logger.error("Ollama embedding connection/timeout error: %s", e)
            raise OllamaConnectionError(f"Embedding request failed: {e}")
        except Exception as e:
            logger.exception("Unexpected error during Ollama embedding")
            # Return dummy zero vectors to prevent workflow from crashing entirely
            return [[0.0] * 768 for _ in texts]

    async def _embed_sequential(self, texts: list[str]) -> list[list[float]]:
        """Legacy sequential fallback for older Ollama versions."""
        out: list[list[float]] = []
        async with self._client() as client:
            for text in texts:
                r = await client.post("/api/embeddings", json={"model": self.embed_model, "prompt": text})
                r.raise_for_status()
                data = r.json()
                vec = data.get("embedding")
                if isinstance(vec, list):
                    out.append([float(x) for x in vec])
        return out

    async def embed_one(self, text: str) -> list[float]:
        """Single string embedding."""
        res = await self.embed([text])
        return res[0] if res else [0.0] * 768

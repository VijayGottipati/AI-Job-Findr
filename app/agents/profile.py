"""ProfileAgent: resume -> structured user_profile (Phi-3.5 JSON-only)."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError
from app.models.schemas import UserProfile
from app.utils.ollama_client import OllamaClient, OllamaConnectionError

logger = logging.getLogger(__name__)

PROFILE_SYSTEM = """You are a resume parser. Reply with ONE JSON object only. No markdown, no prose.
Schema keys (all required unless null allowed):
- "full_name": string or null
- "email": string or null
- "skills": array of strings (verbs/nouns, lowercase is fine)
- "summary": string (2-4 sentences)
- "years_experience": number or null
- "seniority": string (one of: intern, junior, mid, senior, lead, principal) or null
- "education": array of strings (degrees/schools short)
If text is noisy, infer cautiously; never invent employers not implied by the resume."""


async def run_profile_agent(ollama: OllamaClient, resume_text: str) -> dict[str, Any]:
    """
    Parse resume text into a normalized profile dict.
    
    Retries once on JSON or Validation errors.
    """
    clipped = resume_text.strip()[:12000]
    user_prompt = f"RESUME_TEXT:\n{clipped}"

    async def attempt(prompt: str, temperature: float) -> dict[str, Any]:
        data = await ollama.chat_json(prompt, system=PROFILE_SYSTEM, temperature=temperature)
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object, got {type(data).__name__}")
        # This will raise ValidationError if schema doesn't match
        profile = UserProfile.model_validate(data)
        return profile.model_dump()

    try:
        return await attempt(user_prompt, temperature=0.1)
    except (ValueError, ValidationError) as e:
        logger.warning("Profile Agent first attempt failed: %s. Retrying...", e)
        # Stricter retry
        retry_prompt = (
            f"Your previous response was invalid: {e}\n"
            "Return ONLY valid JSON matching the schema. Do not include any other text.\n"
            f"RESUME_TEXT:\n{clipped}"
        )
        try:
            return await attempt(retry_prompt, temperature=0.0)
        except (ValueError, ValidationError) as e2:
            logger.error("Profile Agent retry failed: %s", e2)
            raise ValueError(f"Failed to parse resume into a valid profile: {e2}") from e2

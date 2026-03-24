"""Strict Pydantic v2 models for API contracts and internal normalization."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserProfile(BaseModel):
    """Structured user facts extracted from a resume."""
    model_config = ConfigDict(extra="ignore", strict=False)

    full_name: str | None = None
    email: str | None = None
    skills: list[str] = Field(default_factory=list)
    summary: str = ""
    years_experience: float | None = None
    seniority: str | None = None
    education: list[str] = Field(default_factory=list)

    @field_validator("skills", "education", mode="before")
    @classmethod
    def _flatten_list(cls, v: Any) -> Any:
        """Flatten list of objects (common LLM over-formatting) into strings."""
        if not isinstance(v, list):
            return v
        out: list[str] = []
        for item in v:
            if isinstance(item, dict):
                # Join values: {"degree": "CS", "school": "MIT"} -> "CS MIT"
                vals = [str(x).strip() for x in item.values() if x]
                out.append(" ".join(vals))
            else:
                out.append(str(item))
        return out


class JobPosting(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)

    id: str
    title: str
    company: str
    location: str = ""
    description: str = ""
    employment_type: str = ""
    apply_link: str = ""
    match_score: float | None = None


class ApplicationDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    job_id: str
    company: str
    title: str
    cover_letter: str
    tone_notes: str | None = None


class ResumeUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    resume_text: str = Field(..., min_length=20)
    session_id: str | None = Field(None, description="Optional client-provided id for correlation")


class ResumeUploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    session_id: str
    profile: UserProfile
    message: str = "Profile extracted."


class FindJobsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    session_id: str
    search_query: str = Field(default="software engineer", min_length=2)
    max_jobs: int = Field(default=6, ge=1, le=20)


class FindJobsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    session_id: str
    status: Literal["started", "completed", "failed"] = "started"
    message: str = ""


class SessionStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    session_id: str
    phase: Literal["idle", "running", "completed", "failed"] = "idle"
    step: str = ""
    last_error: str | None = None
    user_profile: dict[str, Any] | None = None
    job_search_results: list[dict[str, Any]] | None = None
    research_data: list[dict[str, Any]] | None = None
    application_drafts: list[dict[str, Any]] | None = None

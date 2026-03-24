from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration; override via environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "phi3.5"
    ollama_embed_model: str = "nomic-embed-text"

    chroma_path: Path = Path(__file__).resolve().parent.parent / "chroma_data"
    chroma_collection_jobs: str = "job_listings"

    # JSearch (RapidAPI) — when set, MatcherAgent uses live search instead of mock.
    jsearch_rapidapi_key: str | None = None
    jsearch_rapidapi_host: str = "jsearch.p.rapidapi.com"
    jsearch_country: str = "us"

    # SerpAPI — when set, ResearchAgent uses Google snippets instead of mock text.
    serpapi_key: str | None = None


settings = Settings()

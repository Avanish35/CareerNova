from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = (
        "postgresql+psycopg://careernova:careernova-local@127.0.0.1:5432/careernova"
    )
    web_origin: str = "http://localhost:5173"
    supabase_url: str = ""
    openai_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    rag_provider: Literal["openai", "gemini"] = "openai"
    gemini_explanation_model: str = Field(default="gemini-3.1-flash-lite", pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}$")
    rag_explanation_model: str = Field(default="gpt-4.1-mini", min_length=1, max_length=100)
    rag_minimum_similarity: float = Field(default=0.25, ge=0, le=1)

    @field_validator("supabase_url")
    @classmethod
    def validate_supabase_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if value:
            parsed = urlsplit(value)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("SUPABASE_URL must be an HTTPS project origin")
        return value

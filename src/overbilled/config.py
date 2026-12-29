"""Settings, read from environment variables or a .env file."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OVERBILLED_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    model: str = "ollama_chat/qwen3.5:9b"
    ollama_base_url: str = "http://localhost:11434"
    context_tokens: int = Field(default=16384, ge=4096)
    max_output_tokens: int = Field(default=1024, ge=256)
    timeout_seconds: float = Field(default=300, gt=0)
    reasoning: Literal["none", "low", "medium", "high"] = "none"

    contract_access: Literal["search", "full"] = "search"
    max_steps: int = Field(default=16, ge=1)

    data_path: Path = Path("data")

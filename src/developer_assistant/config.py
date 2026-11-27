from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"
    github_token: SecretStr | None = None

    # Parent directory containing Git and non-Git projects.
    workspace_root: Path | None = None
    workspace_max_file_size_bytes: int = Field(default=1_000_000, gt=0)
    workspace_max_files: int = Field(default=500, gt=0)
    workspace_max_depth: int = Field(default=8, ge=0)
    workspace_max_repositories: int = Field(default=100, gt=0)
    workspace_max_scan_directories: int = Field(default=5000, gt=0)
    workspace_max_git_output_chars: int = Field(default=50_000, gt=0)
    workspace_git_timeout_seconds: float = Field(default=10.0, gt=0)

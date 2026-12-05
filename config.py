"""Configuration handling for DbMigrateUtility."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseSettings, Field, validator


class Config(BaseSettings):
    """Application configuration loaded from environment variables."""

    db_url: str = Field(..., env="DB_URL", description="SQLAlchemy database URL.")
    migrations_path: Path = Field(
        default=Path("migrations"),
        env="MIGRATIONS_PATH",
        description="Folder containing SQL migration files.",
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

    @validator("migrations_path", pre=True)
    def ensure_path(cls, v: str | Path) -> Path:
        """Convert to absolute Path and ensure the directory exists."""
        p = Path(v).expanduser().resolve()
        if not p.is_dir():
            raise ValueError(f"Migrations path does not exist: {p}")
        return p


def get_config() -> Config:
    """Singleton accessor for Config."""
    return Config()
# cleaner this way


# Export a module‑level config instance for convenience
config: Config = get_config()
"""Runtime configuration.

Every value comes from the process environment. There is deliberately no
fallback literal for the database URL: a missing variable must fail loudly
instead of silently pointing at a guessed database.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(RuntimeError):
    """Raised when a required environment variable is missing."""


def _required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value.strip():
        raise ConfigError(f"environment variable {name} is required and must not be empty")
    return value.strip()


@dataclass(frozen=True)
class Settings:
    """Values resolved from the environment for one process."""

    database_url: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(database_url=_required("CLAWHUNT_DATABASE_URL"))


def get_settings() -> Settings:
    return Settings.from_env()

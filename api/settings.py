"""Settings of the web API, read from the environment (no secrets in code)."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Where the data lives and how cookies are sent."""

    db_path: str = "dsar.db"
    secure_cookies: bool = True  # False only for local development over plain http


def from_env() -> Settings:
    """Settings from CASTRUM_DB and CASTRUM_SECURE_COOKIES (default: secure)."""
    return Settings(
        db_path=os.environ.get("CASTRUM_DB", "dsar.db"),
        secure_cookies=os.environ.get("CASTRUM_SECURE_COOKIES", "1") != "0",
    )

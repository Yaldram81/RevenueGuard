"""Application settings loaded from environment variables (never hardcoded secrets)."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    output_dir: Path
    db_path: Path
    db_provider: str
    session_ttl_seconds: int
    cookie_secure: bool
    cors_origins: tuple[str, ...]
    login_max_attempts: int
    login_window_seconds: int
    max_body_bytes: int

    @classmethod
    def from_env(cls, db_path: Path | None = None) -> "Settings":
        out = Path(os.environ.get("RG_OUTPUT", str(ROOT / "outputs"))).resolve()
        resolved_db = Path(db_path) if db_path else (out / "assurance.sqlite")
        origins_raw = os.environ.get("RG_CORS_ORIGINS", "http://127.0.0.1:3000,http://localhost:3000")
        origins = tuple(o.strip() for o in origins_raw.split(",") if o.strip())
        return cls(
            output_dir=out,
            db_path=resolved_db,
            db_provider=os.environ.get("RG_DB_PROVIDER", "sqlite").strip().lower(),
            session_ttl_seconds=int(os.environ.get("RG_SESSION_TTL_SECONDS", "3600")),
            cookie_secure=os.environ.get("RG_COOKIE_SECURE", "0") in {"1", "true", "True"},
            cors_origins=origins,
            login_max_attempts=int(os.environ.get("RG_LOGIN_MAX_ATTEMPTS", "5")),
            login_window_seconds=int(os.environ.get("RG_LOGIN_WINDOW_SECONDS", "300")),
            max_body_bytes=int(os.environ.get("RG_MAX_BODY_BYTES", "1048576")),
        )

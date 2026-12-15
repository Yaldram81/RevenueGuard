"""Password hashing, server-managed sessions, CSRF validation, rate limiting, and CSV safety."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
import hashlib
import hmac
import secrets
import time
from typing import Any

try:
    from argon2 import PasswordHasher as _Argon2Hasher
    from argon2.exceptions import VerifyMismatchError as _Argon2Mismatch

    _ARGON2 = _Argon2Hasher()
except ImportError:  # pragma: no cover - fallback when argon2-cffi is not installed
    _ARGON2 = None
    _Argon2Mismatch = Exception


def hash_password(password: str) -> str:
    """Hash password with Argon2id (if available) or memory-hard scrypt + CSPRNG salt."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters")
    if _ARGON2 is not None:
        return _ARGON2.hash(password)
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=8192, r=8, p=1, dklen=32)
    return f"scrypt$8192$8$1${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time password verification against Argon2id or scrypt hash."""
    if stored_hash.startswith("$argon2"):
        if _ARGON2 is None:
            return False
        try:
            return bool(_ARGON2.verify(stored_hash, password))
        except _Argon2Mismatch:
            return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    _, n_s, r_s, p_s, salt_hex, dk_hex = parts
    try:
        dk = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=32,
        )
    except ValueError:
        return False
    return hmac.compare_digest(dk.hex(), dk_hex)


def hash_session_token(raw_token: str) -> str:
    """Store only SHA-256 of session token in the database."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_session_tokens() -> tuple[str, str]:
    """Return (raw_session_token, csrf_token)."""
    return secrets.token_urlsafe(32), secrets.token_urlsafe(24)


@dataclass(frozen=True)
class Principal:
    user_id: str
    username: str
    role: str
    session_id: str
    csrf_token: str


class LoginRateLimiter:
    """In-memory sliding-window rate limiter keyed by client IP and username."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._failures[key]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        return q

    def is_blocked(self, key: str) -> bool:
        now = time.monotonic()
        return len(self._prune(key, now)) >= self.max_attempts

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        q = self._prune(key, now)
        q.append(now)

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)


_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection in CSV/TSV exports."""
    if value is None:
        return ""
    s = str(value)
    if s.startswith(_CSV_FORMULA_PREFIXES):
        return "'" + s
    return s

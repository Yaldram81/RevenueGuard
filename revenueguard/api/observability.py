"""Structured JSON logging, redacted error tracking, and in-process latency metrics."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import json
import logging
from typing import Any

logger = logging.getLogger("revenueguard.api")


class MetricsCollector:
    """Bounded in-memory HTTP request/error/latency collector for /api/v3/metrics."""

    def __init__(self, max_samples: int = 1000) -> None:
        self.total_requests = 0
        self.total_errors = 0
        self._latencies_ms: deque[float] = deque(maxlen=max_samples)

    def record(self, status_code: int, latency_ms: float) -> None:
        self.total_requests += 1
        if status_code >= 500:
            self.total_errors += 1
        self._latencies_ms.append(round(latency_ms, 2))

    def snapshot(self) -> dict[str, Any]:
        vals = sorted(self._latencies_ms)
        n = len(vals)
        p50 = vals[int(0.50 * (n - 1))] if n else 0.0
        p95 = vals[int(0.95 * (n - 1))] if n else 0.0
        return {
            "total_requests": self.total_requests,
            "total_server_errors": self.total_errors,
            "sample_size": n,
            "p50_latency_ms": p50,
            "p95_latency_ms": p95,
        }


def emit_structured_log(
    *,
    request_id: str,
    method: str,
    path: str,
    status_code: int,
    latency_ms: float,
    actor_user_id: str | None = None,
) -> None:
    """Emit sanitized JSON access log line (never logs cookies, passwords, or CSRF tokens)."""
    record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "request_id": request_id,
        "method": method,
        "path": path,
        "status_code": status_code,
        "latency_ms": round(latency_ms, 2),
        "actor_user_id": actor_user_id,
    }
    logger.info(json.dumps(record, separators=(",", ":")))

"""Structured JSON logging with correlation_id and zero PII."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

_LOGGER = logging.getLogger("hornada_justa")
if not _LOGGER.handlers:
    _HANDLER = logging.StreamHandler()
    _HANDLER.setFormatter(logging.Formatter("%(message)s"))
    _LOGGER.addHandler(_HANDLER)
_LOGGER.setLevel(logging.INFO)
_LOGGER.propagate = False


def log_event(
    level: str,
    operation: str,
    correlation_id: str,
    status: str,
    duration_ms: float | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Emit a single-line structured JSON log event without PII or secrets."""
    payload: dict[str, Any] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "level": level.upper(),
        "service": "hornada-justa-backend",
        "correlation_id": correlation_id,
        "operation": operation,
        "status": status,
    }
    if duration_ms is not None:
        payload["duration_ms"] = round(duration_ms, 3)
    if details:
        payload["details"] = details

    line = json.dumps(payload, ensure_ascii=False, default=str)
    if level.upper() == "ERROR":
        _LOGGER.error(line)
    elif level.upper() == "WARNING":
        _LOGGER.warning(line)
    else:
        _LOGGER.info(line)

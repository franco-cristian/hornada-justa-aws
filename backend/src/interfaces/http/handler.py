"""Thin API Gateway HTTP API v2 Lambda handler with CORS and RFC 7807 Problem Details."""

from __future__ import annotations

import base64
import json
import re
import time
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from backend.src.application.schemas import (
    GenerateDecisionRequestDTO,
    HealthResponseDTO,
    RecordActualSalesRequestDTO,
    SimulateWhatIfRequestDTO,
)
from backend.src.domain.exceptions import (
    DecisionAlreadyClosedError,
    DecisionNotFoundError,
    DomainValidationError,
    InferenceUnavailableError,
    ProductNotFoundError,
)
from backend.src.infrastructure.container import Container, get_container
from backend.src.infrastructure.logging import log_event

_PATCH_ACTUAL_RE = re.compile(r"^/api/v1/decisions/([^/]+)/actual$")


def _cors_headers(allow_origin: str, correlation_id: str, content_type: str = "application/json") -> dict[str, str]:
    return {
        "Content-Type": content_type,
        "Access-Control-Allow-Origin": allow_origin,
        "Access-Control-Allow-Methods": "GET,POST,PATCH,OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Correlation-Id",
        "Access-Control-Expose-Headers": "X-Correlation-Id",
        "X-Correlation-Id": correlation_id,
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    }


def _json_response(
    status_code: int,
    body: dict[str, Any],
    allow_origin: str,
    correlation_id: str,
) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": _cors_headers(allow_origin=allow_origin, correlation_id=correlation_id),
        "body": json.dumps(body, ensure_ascii=False),
    }


def _problem_response(
    status: int,
    problem_type: str,
    title: str,
    detail: str,
    instance: str,
    correlation_id: str,
    allow_origin: str,
) -> dict[str, Any]:
    body = {
        "type": problem_type,
        "title": title,
        "status": status,
        "detail": detail,
        "instance": instance,
        "correlation_id": correlation_id,
    }
    return {
        "statusCode": status,
        "headers": _cors_headers(
            allow_origin=allow_origin,
            correlation_id=correlation_id,
            content_type="application/problem+json",
        ),
        "body": json.dumps(body, ensure_ascii=False),
    }


def _extract_method_and_path(event: dict[str, Any]) -> tuple[str, str]:
    request_ctx = event.get("requestContext", {})
    http_ctx = request_ctx.get("http", {})
    method = str(http_ctx.get("method") or event.get("httpMethod") or "GET").upper()
    raw_path = str(event.get("rawPath") or http_ctx.get("path") or event.get("path") or "/")
    stage = str(request_ctx.get("stage") or "")
    if stage and stage != "$default" and raw_path.startswith(f"/{stage}/"):
        raw_path = raw_path[len(stage) + 1 :]
    normalized = raw_path.rstrip("/") or "/"
    return method, normalized


def _extract_correlation_id(event: dict[str, Any]) -> str:
    headers = {str(k).lower(): str(v) for k, v in (event.get("headers") or {}).items()}
    if "x-correlation-id" in headers and headers["x-correlation-id"].strip():
        return headers["x-correlation-id"].strip()
    req_id = event.get("requestContext", {}).get("requestId")
    return str(req_id) if req_id else f"corr-{uuid4().hex[:12]}"


def _parse_json_body(event: dict[str, Any]) -> dict[str, Any]:
    raw_body = event.get("body")
    if raw_body is None or raw_body == "":
        raise DomainValidationError("Request body is required.")
    if event.get("isBase64Encoded"):
        raw_body = base64.b64decode(raw_body).decode("utf-8")
    try:
        parsed = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise DomainValidationError(f"Invalid JSON payload: {exc.msg}") from exc
    if not isinstance(parsed, dict):
        raise DomainValidationError("Request JSON payload must be an object.")
    return parsed


def handle_request(event: dict[str, Any], container: Container) -> dict[str, Any]:
    """Route API Gateway HTTP API v2 event to the matching application use case."""
    start_ns = time.perf_counter_ns()
    allow_origin = container.settings.cors_allow_origin
    correlation_id = _extract_correlation_id(event)
    method, path = _extract_method_and_path(event)

    if method == "OPTIONS":
        return {
            "statusCode": 204,
            "headers": _cors_headers(allow_origin=allow_origin, correlation_id=correlation_id),
            "body": "",
        }

    try:
        if method == "GET" and path == "/health":
            health = HealthResponseDTO(
                status="ok",
                region=container.settings.aws_region,
                version=container.settings.app_version,
                sagemaker_endpoint=container.settings.sagemaker_endpoint_name,
                bedrock_model_id=container.settings.bedrock_model_id,
                bedrock_fallback_model_id=container.settings.bedrock_fallback_model_id,
            )
            return _json_response(200, health.model_dump(), allow_origin, correlation_id)

        if method == "GET" and path == "/api/v1/catalog":
            catalog = container.get_catalog.execute()
            return _json_response(200, catalog, allow_origin, correlation_id)

        if method == "GET" and path == "/api/v1/backtest":
            report = container.get_backtest_report.execute()
            return _json_response(200, report, allow_origin, correlation_id)

        if method == "GET" and path == "/api/v1/decisions":
            result = container.list_decisions.execute(limit=20)
            return _json_response(200, result.model_dump(), allow_origin, correlation_id)

        if method == "POST" and path == "/api/v1/decisions":
            body = _parse_json_body(event)
            dec_req = GenerateDecisionRequestDTO.model_validate(body)
            dec_resp = container.generate_decision.execute(
                request=dec_req, correlation_id=correlation_id
            )
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
            log_event(
                level="INFO",
                operation="generate_decision",
                correlation_id=correlation_id,
                status="ok",
                duration_ms=elapsed_ms,
                details={
                    "article": dec_resp.product_article,
                    "qty": dec_resp.recommended_quantity,
                },
            )
            return _json_response(200, dec_resp.model_dump(), allow_origin, correlation_id)

        if method == "POST" and path == "/api/v1/simulate":
            body = _parse_json_body(event)
            sim_req = SimulateWhatIfRequestDTO.model_validate(body)
            sim_resp = container.simulate_what_if.execute(
                request=sim_req, correlation_id=correlation_id
            )
            return _json_response(200, sim_resp.model_dump(), allow_origin, correlation_id)

        patch_match = _PATCH_ACTUAL_RE.match(path) if method == "PATCH" else None
        if patch_match:
            decision_id = patch_match.group(1)
            body = _parse_json_body(event)
            actual_req = RecordActualSalesRequestDTO.model_validate(body)
            actual_resp = container.record_actual_sales.execute(
                decision_id=decision_id, request=actual_req
            )
            return _json_response(200, actual_resp.model_dump(), allow_origin, correlation_id)

        return _problem_response(
            status=404,
            problem_type="https://hornada-justa.dev/errors/not-found",
            title="Route Not Found",
            detail=f"No handler registered for {method} {path}.",
            instance=path,
            correlation_id=correlation_id,
            allow_origin=allow_origin,
        )

    except ValidationError as exc:
        first_err = exc.errors()[0] if exc.errors() else {"msg": "Validation error"}
        loc = ".".join(str(part) for part in first_err.get("loc", ()))
        msg = f"{loc}: {first_err.get('msg')}" if loc else str(first_err.get("msg"))
        return _problem_response(
            status=422,
            problem_type="https://hornada-justa.dev/errors/validation-error",
            title="Unprocessable Entity",
            detail=msg,
            instance=path,
            correlation_id=correlation_id,
            allow_origin=allow_origin,
        )
    except DomainValidationError as exc:
        return _problem_response(
            status=422,
            problem_type="https://hornada-justa.dev/errors/domain-validation",
            title="Domain Validation Error",
            detail=str(exc),
            instance=path,
            correlation_id=correlation_id,
            allow_origin=allow_origin,
        )
    except (ProductNotFoundError, DecisionNotFoundError) as exc:
        return _problem_response(
            status=404,
            problem_type="https://hornada-justa.dev/errors/resource-not-found",
            title="Resource Not Found",
            detail=str(exc),
            instance=path,
            correlation_id=correlation_id,
            allow_origin=allow_origin,
        )
    except DecisionAlreadyClosedError as exc:
        return _problem_response(
            status=409,
            problem_type="https://hornada-justa.dev/errors/decision-already-closed",
            title="Decision Already Closed",
            detail=str(exc),
            instance=path,
            correlation_id=correlation_id,
            allow_origin=allow_origin,
        )
    except InferenceUnavailableError as exc:
        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
        log_event(
            level="ERROR",
            operation="inference_error",
            correlation_id=correlation_id,
            status="error",
            duration_ms=elapsed_ms,
            details={"reason": str(exc)},
        )
        return _problem_response(
            status=503,
            problem_type="https://hornada-justa.dev/errors/inference-unavailable",
            title="Demand Inference Unavailable",
            detail="Demand forecast service is temporarily unavailable. Retry shortly using correlation_id for diagnostics.",
            instance=path,
            correlation_id=correlation_id,
            allow_origin=allow_origin,
        )
    except Exception:  # noqa: BLE001 — HTTP boundary maps unhandled errors to RFC 7807
        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
        log_event(
            level="ERROR",
            operation="unhandled_error",
            correlation_id=correlation_id,
            status="error",
            duration_ms=elapsed_ms,
        )
        return _problem_response(
            status=500,
            problem_type="https://hornada-justa.dev/errors/internal-error",
            title="Internal Server Error",
            detail="An unexpected server error occurred. Use correlation_id for diagnostics.",
            instance=path,
            correlation_id=correlation_id,
            allow_origin=allow_origin,
        )


def lambda_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """AWS Lambda entrypoint for API Gateway HTTP API v2."""
    return handle_request(event=event, container=get_container())

"""Integration tests for API Gateway HTTP API v2 Lambda handler and RFC 7807 errors."""

from __future__ import annotations

import json
from typing import Any

from backend.src.application.use_cases import (
    GenerateDecisionUseCase,
    GetBacktestReportUseCase,
    GetCatalogUseCase,
    ListDecisionsUseCase,
    RecordActualSalesUseCase,
    SimulateWhatIfUseCase,
)
from backend.src.domain.entities import FeatureDriver, QuantileForecast
from backend.src.domain.exceptions import InferenceUnavailableError
from backend.src.infrastructure.config import Settings
from backend.src.infrastructure.container import Container
from backend.src.interfaces.http.handler import handle_request
from backend.tests.test_use_cases import (
    FakeCatalogPort,
    FakeInferencePort,
    FakeNarratorPort,
    InMemoryDecisionRepository,
)


def _build_test_container() -> Container:
    settings = Settings(
        aws_region="us-east-2",
        app_version="1.0.0",
        sagemaker_endpoint_name="hornada-justa-quantile-endpoint",
        sagemaker_connect_timeout_s=5,
        sagemaker_read_timeout_s=25,
        bedrock_model_id="zai.glm-4.7-flash",
        bedrock_fallback_model_id="deepseek.v3.2",
        bedrock_timeout_s=10,
        bedrock_max_tokens=600,
        bedrock_temperature=0.1,
        dynamodb_table_name="HornadaJustaDecisions",
        artifacts_bucket_name="hornada-justa-test-bucket",
        product_catalog_key="reports/product_catalog.json",
        backtest_report_key="reports/backtest_report.json",
        catalog_cache_ttl_s=300,
        cors_allow_origin="https://example.amplifyapp.com",
    )
    catalog = FakeCatalogPort()
    inference = FakeInferencePort()
    repo = InMemoryDecisionRepository()
    narrator = FakeNarratorPort(mode="valid")

    return Container(
        settings=settings,
        generate_decision=GenerateDecisionUseCase(inference, narrator, repo, catalog),
        simulate_what_if=SimulateWhatIfUseCase(inference, catalog),
        get_catalog=GetCatalogUseCase(catalog),
        get_backtest_report=GetBacktestReportUseCase(catalog),
        list_decisions=ListDecisionsUseCase(repo),
        record_actual_sales=RecordActualSalesUseCase(repo),
    )


def _apigw_event(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "version": "2.0",
        "rawPath": path,
        "headers": {"X-Correlation-Id": "test-corr-001"},
        "requestContext": {
            "requestId": "req-123",
            "stage": "$default",
            "http": {"method": method, "path": path},
        },
        "body": json.dumps(body) if body is not None else None,
        "isBase64Encoded": False,
    }


def test_http_routes_end_to_end_and_rfc7807_errors() -> None:
    container = _build_test_container()

    # CORS preflight
    opt_resp = handle_request(_apigw_event("OPTIONS", "/api/v1/decisions"), container)
    assert opt_resp["statusCode"] == 204
    assert opt_resp["headers"]["Access-Control-Allow-Origin"] == "https://example.amplifyapp.com"

    # GET /health + security headers
    health_resp = handle_request(_apigw_event("GET", "/health"), container)
    assert health_resp["statusCode"] == 200
    assert health_resp["headers"]["X-Content-Type-Options"] == "nosniff"
    assert health_resp["headers"]["Cache-Control"] == "no-store"
    assert json.loads(health_resp["body"])["region"] == "us-east-2"

    # GET /api/v1/catalog & /api/v1/backtest
    assert handle_request(_apigw_event("GET", "/api/v1/catalog"), container)["statusCode"] == 200
    assert handle_request(_apigw_event("GET", "/api/v1/backtest"), container)["statusCode"] == 200

    # POST /api/v1/decisions (200 OK)
    post_resp = handle_request(
        _apigw_event(
            "POST",
            "/api/v1/decisions",
            {
                "product_article": "TRADITIONAL BAGUETTE",
                "target_date": "2022-10-01",
                "unit_price": 1.20,
                "unit_cost": 0.48,
                "salvage_value": 0.0,
                "strategy": "newsvendor_optimal",
            },
        ),
        container,
    )
    assert post_resp["statusCode"] == 200
    decision_body = json.loads(post_resp["body"])
    decision_id = decision_body["decision_id"]
    assert decision_body["recommended_quantity"] == 200
    assert decision_body["telemetry"]["correlation_id"] == "test-corr-001"

    # POST /api/v1/simulate (200 OK)
    sim_resp = handle_request(
        _apigw_event(
            "POST",
            "/api/v1/simulate",
            {
                "unit_price": 1.20,
                "unit_cost": 0.48,
                "salvage_value": 0.12,
                "strategy": "waste_guard",
                "quantiles": decision_body["quantiles"],
            },
        ),
        container,
    )
    assert sim_resp["statusCode"] == 200
    assert len(json.loads(sim_resp["body"])["sensitivity_curve"]) == 9

    # GET /api/v1/decisions (200 OK)
    list_resp = handle_request(_apigw_event("GET", "/api/v1/decisions"), container)
    assert list_resp["statusCode"] == 200
    assert json.loads(list_resp["body"])["count"] == 1

    # PATCH /api/v1/decisions/{id}/actual (200 OK)
    patch_resp = handle_request(
        _apigw_event("PATCH", f"/api/v1/decisions/{decision_id}/actual", {"actual_sold_units": 190}),
        container,
    )
    assert patch_resp["statusCode"] == 200
    assert json.loads(patch_resp["body"])["actual_outcome"]["actual_waste_units"] == 10.0

    # Invalid domain margin -> 422 RFC 7807 Problem Details
    bad_margin = handle_request(
        _apigw_event(
            "POST",
            "/api/v1/decisions",
            {
                "product_article": "TRADITIONAL BAGUETTE",
                "target_date": "2022-10-01",
                "unit_price": 0.40,
                "unit_cost": 0.80,
            },
        ),
        container,
    )
    assert bad_margin["statusCode"] == 422
    assert bad_margin["headers"]["Content-Type"] == "application/problem+json"
    problem = json.loads(bad_margin["body"])
    assert problem["status"] == 422
    assert problem["correlation_id"] == "test-corr-001"

    # Duplicate PATCH on already closed decision -> 409 Conflict RFC 7807
    conflict_resp = handle_request(
        _apigw_event("PATCH", f"/api/v1/decisions/{decision_id}/actual", {"actual_sold_units": 195}),
        container,
    )
    assert conflict_resp["statusCode"] == 409
    assert conflict_resp["headers"]["Content-Type"] == "application/problem+json"
    assert conflict_resp["headers"]["X-Content-Type-Options"] == "nosniff"

    # Unknown decision PATCH -> 404 RFC 7807
    not_found = handle_request(
        _apigw_event("PATCH", "/api/v1/decisions/dec-missing/actual", {"actual_sold_units": 10}),
        container,
    )
    assert not_found["statusCode"] == 404
    assert not_found["headers"]["Content-Type"] == "application/problem+json"

    # Non-whitelisted display_currency -> 422 RFC 7807 (anti-prompt-injection)
    bad_currency = handle_request(
        _apigw_event(
            "POST",
            "/api/v1/decisions",
            {
                "product_article": "TRADITIONAL BAGUETTE",
                "target_date": "2022-10-01",
                "unit_price": 1.20,
                "unit_cost": 0.48,
                "display_currency": "HACK",
            },
        ),
        container,
    )
    assert bad_currency["statusCode"] == 422
    assert bad_currency["headers"]["Content-Type"] == "application/problem+json"


def test_http_503_sanitizes_internal_sagemaker_errors() -> None:
    class FailingInferencePort:
        def predict_quantiles(
            self,
            product_id: int,
            features: dict[str, float],
        ) -> tuple[QuantileForecast, tuple[FeatureDriver, ...], float]:
            raise InferenceUnavailableError(
                "SageMaker endpoint 'secret-internal-endpoint' failed: ClientError AccessDenied"
            )

    base = _build_test_container()
    failing_container = Container(
        settings=base.settings,
        generate_decision=GenerateDecisionUseCase(
            FailingInferencePort(),
            FakeNarratorPort(),
            InMemoryDecisionRepository(),
            FakeCatalogPort(),
        ),
        simulate_what_if=base.simulate_what_if,
        get_catalog=base.get_catalog,
        get_backtest_report=base.get_backtest_report,
        list_decisions=base.list_decisions,
        record_actual_sales=base.record_actual_sales,
    )

    resp = handle_request(
        _apigw_event(
            "POST",
            "/api/v1/decisions",
            {
                "product_article": "TRADITIONAL BAGUETTE",
                "target_date": "2022-10-01",
                "unit_price": 1.20,
                "unit_cost": 0.48,
            },
        ),
        failing_container,
    )
    assert resp["statusCode"] == 503
    assert resp["headers"]["Content-Type"] == "application/problem+json"
    assert resp["headers"]["X-Content-Type-Options"] == "nosniff"
    body = json.loads(resp["body"])
    assert "secret-internal-endpoint" not in body["detail"]
    assert "ClientError" not in body["detail"]
    assert "temporarily unavailable" in body["detail"]

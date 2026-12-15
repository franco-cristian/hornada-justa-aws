"""Application use case unit tests using in-memory port fakes and Bedrock fallback tests."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest
from botocore.exceptions import ClientError

from backend.src.application.guardrails import (
    GuardrailViolationError,
    NumericalFidelityValidator,
)
from backend.src.application.schemas import (
    GenerateDecisionRequestDTO,
    RecordActualSalesRequestDTO,
    SimulateWhatIfRequestDTO,
)
from backend.src.application.use_cases import (
    GenerateDecisionUseCase,
    GetBacktestReportUseCase,
    GetCatalogUseCase,
    ListDecisionsUseCase,
    RecordActualSalesUseCase,
    SimulateWhatIfUseCase,
)
from backend.src.domain.entities import (
    ActualOutcome,
    CopilotNarrative,
    DecisionRecord,
    FeatureDriver,
    OptimizationResult,
    ProductionParameters,
    QuantileForecast,
)
from backend.src.domain.exceptions import (
    DecisionAlreadyClosedError,
    DecisionNotFoundError,
    ProductNotFoundError,
)
from backend.src.infrastructure.bedrock_adapter import (
    BedrockConverseAdapter,
    CircuitBreakerState,
    _build_user_prompt,
)
from backend.src.infrastructure.dynamodb_repository import DynamoDBDecisionRepository


class FakeInferencePort:
    def __init__(self) -> None:
        self.calls = 0

    def predict_quantiles(
        self,
        product_id: int,
        features: dict[str, float],
    ) -> tuple[QuantileForecast, tuple[FeatureDriver, ...], float]:
        self.calls += 1
        forecast = QuantileForecast(120, 140, 155, 170, 185, 200, 215, 235, 260)
        drivers = (
            FeatureDriver("lag_7", 0.35, features["lag_7"]),
            FeatureDriver("rolling_mean_7", 0.25, features["rolling_mean_7"]),
            FeatureDriver("day_of_week", 0.15, features["day_of_week"]),
        )
        return forecast, drivers, 12.5


class FakeNarratorPort:
    def __init__(self, mode: str = "valid") -> None:
        self.mode = mode

    def generate_narrative(
        self,
        params: ProductionParameters,
        optimization: OptimizationResult,
        forecast: QuantileForecast,
        top_drivers: tuple[FeatureDriver, ...],
        display_currency: str = "EUR",
        fx_rate: float = 1.0,
    ) -> tuple[CopilotNarrative, float]:
        if self.mode == "raise":
            raise RuntimeError("Bedrock unavailable")
        if self.mode == "hallucinate":
            return (
                CopilotNarrative(
                    headline="Hornea 999 unidades hoy para evitar quiebres.",
                    action_steps=(
                        "Producir 999 unidades temprano.",
                        "Comparar contra ayer.",
                        "Monitorear caja.",
                    ),
                    risk_explanation="Riesgo calculado.",
                    operational_tip="Vigilar clima.",
                    source="bedrock",
                    model_id="fake-llm",
                ),
                45.0,
            )
        qty = optimization.recommended_quantity
        return (
            CopilotNarrative(
                headline=f"Hornea {qty} unidades de {params.product_article.title()} hoy ({display_currency}).",
                action_steps=(
                    f"Prepara exactamente {qty} unidades para cubrir la demanda prevista.",
                    f"Evita exceso frente al baseline de {optimization.baseline_naive_quantity} uds.",
                    "Revisa rotación a mediodía.",
                ),
                risk_explanation=f"Con cuantil {optimization.effective_quantile:.0%} y tasa {fx_rate}, equilibras quiebre y merma.",
                operational_tip="Considera eventos locales y demanda censurada.",
                source="bedrock",
                model_id="zai.glm-4.7-flash",
            ),
            85.0,
        )


class InMemoryDecisionRepository:
    def __init__(self) -> None:
        self._items: list[DecisionRecord] = []

    def save(self, record: DecisionRecord) -> None:
        self._items.insert(0, record)

    def list_recent(self, limit: int = 20) -> list[DecisionRecord]:
        return self._items[:limit]

    def get_by_id(self, decision_id: str) -> DecisionRecord | None:
        return next((item for item in self._items if item.decision_id == decision_id), None)

    def update_actual_outcome(self, decision_id: str, outcome: ActualOutcome) -> DecisionRecord:
        for idx, item in enumerate(self._items):
            if item.decision_id == decision_id:
                updated = DecisionRecord(
                    **{**item.__dict__, "actual_outcome": outcome}
                )
                self._items[idx] = updated
                return updated
        raise DecisionNotFoundError(f"Decision '{decision_id}' not found.")


class FakeCatalogPort:
    def get_catalog(self) -> dict[str, Any]:
        return {
            "generated_at": "2026-12-14T00:00:00+00:00",
            "model_version": "1.0.0",
            "recent_history_days": 28,
            "products": [
                {
                    "product_id": 0,
                    "article": "TRADITIONAL BAGUETTE",
                    "display_name": "Traditional Baguette",
                    "unit_price_eur": 1.2,
                    "suggested_unit_cost_eur": 0.48,
                    "default_salvage_value_eur": 0.0,
                    "next_suggested_date": "2022-10-01",
                    "recent_history": [{"date": f"2022-09-{i + 1:02d}", "quantity": 180.0} for i in range(28)],
                }
            ],
            "censored_demand_note": "Observed sales only.",
        }

    def get_backtest_report(self) -> dict[str, Any]:
        return {
            "generated_at": "2026-12-14T00:00:00+00:00",
            "model_version": "1.0.0",
            "test_horizon_days": 56,
            "test_start_date": "2022-08-04",
            "test_end_date": "2022-09-30",
            "global_summary": {"incremental_profit_eur": 1533.37},
            "products": [],
            "methodology_limitations": {"censored_demand": "Observed sales != latent demand."},
        }

    def get_product(self, product_article: str) -> dict[str, Any]:
        norm = product_article.strip().upper()
        for prod in self.get_catalog()["products"]:
            if prod["article"] == norm:
                return dict(prod)
        raise ProductNotFoundError(f"Unknown product {product_article}")


def test_generate_decision_and_record_actual_sales() -> None:
    repo = InMemoryDecisionRepository()
    catalog = FakeCatalogPort()
    inference = FakeInferencePort()
    narrator = FakeNarratorPort(mode="valid")

    gen_uc = GenerateDecisionUseCase(
        inference_port=inference,
        narrator_port=narrator,
        repository_port=repo,
        catalog_port=catalog,
        clock_fn=lambda: "2026-12-14T18:00:00+00:00",
    )
    req = GenerateDecisionRequestDTO(
        product_article="traditional baguette",
        target_date=date(2022, 10, 1),
        unit_price=1.20,
        unit_cost=0.48,
        salvage_value=0.0,
        strategy="newsvendor_optimal",
    )
    resp = gen_uc.execute(req, correlation_id="corr-123")

    assert resp.recommended_quantity == 200
    assert resp.critical_fractile == pytest.approx(0.60)
    assert resp.narrative is not None
    assert resp.narrative.source == "bedrock"
    assert resp.telemetry.correlation_id == "corr-123"

    list_uc = ListDecisionsUseCase(repository_port=repo)
    listed = list_uc.execute()
    assert listed.count == 1

    patch_uc = RecordActualSalesUseCase(
        repository_port=repo,
        clock_fn=lambda: "2026-12-14T22:00:00+00:00",
    )
    updated = patch_uc.execute(resp.decision_id, RecordActualSalesRequestDTO(actual_sold_units=195.0))
    assert updated.actual_outcome is not None
    assert updated.actual_outcome.actual_waste_units == pytest.approx(5.0)
    assert updated.actual_outcome.actual_stockout_units == pytest.approx(0.0)


def test_hallucinated_bedrock_number_triggers_deterministic_fallback() -> None:
    repo = InMemoryDecisionRepository()
    gen_uc = GenerateDecisionUseCase(
        inference_port=FakeInferencePort(),
        narrator_port=FakeNarratorPort(mode="hallucinate"),
        repository_port=repo,
        catalog_port=FakeCatalogPort(),
    )
    req = GenerateDecisionRequestDTO(
        product_article="TRADITIONAL BAGUETTE",
        target_date=date(2022, 10, 1),
        unit_price=1.20,
        unit_cost=0.48,
    )
    resp = gen_uc.execute(req, correlation_id="corr-guardrail")
    assert resp.recommended_quantity == 200
    assert resp.narrative is not None
    assert resp.narrative.source == "deterministic_fallback"
    assert "200" in resp.narrative.headline


def test_bedrock_adapter_circuit_breaker_and_fidelity_validator() -> None:
    class FailingBedrockClient:
        def __init__(self) -> None:
            self.calls = 0

        def converse(self, **_kwargs: Any) -> dict[str, Any]:
            self.calls += 1
            raise ClientError(
                error_response={"Error": {"Code": "ThrottlingException", "Message": "Rate limit"}},
                operation_name="Converse",
            )

    client = FailingBedrockClient()
    breaker = CircuitBreakerState(failure_threshold=3, recovery_timeout_s=60.0)
    adapter = BedrockConverseAdapter(
        model_id="zai.glm-4.7-flash",
        fallback_model_id="",
        bedrock_client=client,
        circuit_breaker=breaker,
    )

    params = ProductionParameters("TRADITIONAL BAGUETTE", "2022-10-01", 1.2, 0.48, 0.0)
    forecast = QuantileForecast(120, 140, 155, 170, 185, 200, 215, 235, 260)
    opt = OptimizationResult("newsvendor_optimal", 200, 0.6, 0.6, 40.0, 0.72, 0.48, 126.0, 180, 0.0)

    # First 3 failures open the circuit; 4th call must short-circuit without calling Bedrock.
    for _ in range(4):
        narrative, _ = adapter.generate_narrative(params, opt, forecast, ())
        assert narrative.source == "deterministic_fallback"
        assert "200" in narrative.headline

    assert client.calls == 3

    with pytest.raises(GuardrailViolationError):
        NumericalFidelityValidator.extract_and_validate(
            raw_text=json.dumps(
                {
                    "headline": "Hornea 150 unidades hoy.",
                    "action_steps": ["Paso 1", "Paso 2", "Paso 3"],
                    "risk_explanation": "Explicación suficiente de riesgo.",
                    "operational_tip": "Consejo operativo suficiente.",
                }
            ),
            optimization=opt,
            model_id="zai.glm-4.7-flash",
        )


def test_simulate_catalog_and_backtest_use_cases() -> None:
    catalog = FakeCatalogPort()
    inference = FakeInferencePort()
    sim_uc = SimulateWhatIfUseCase(inference_port=inference, catalog_port=catalog)

    resp = sim_uc.execute(
        SimulateWhatIfRequestDTO(
            unit_price=1.50,
            unit_cost=0.60,
            salvage_value=0.10,
            strategy="newsvendor_optimal",
            product_article="TRADITIONAL BAGUETTE",
        ),
        correlation_id="corr-sim",
    )
    assert resp.recommended_quantity > 0
    assert len(resp.sensitivity_curve) == 9
    assert inference.calls == 1

    # Direct quantiles must NOT call SageMaker inference at all.
    resp_direct = sim_uc.execute(
        SimulateWhatIfRequestDTO(
            unit_price=1.50,
            unit_cost=0.60,
            salvage_value=0.0,
            quantiles=resp.quantiles,
        ),
        correlation_id="corr-sim-2",
    )
    assert inference.calls == 1
    assert len(resp_direct.sensitivity_curve) == 9

    assert GetCatalogUseCase(catalog).execute()["model_version"] == "1.0.0"
    assert GetBacktestReportUseCase(catalog).execute()["test_horizon_days"] == 56


def test_negative_waste_phrasing_and_display_currency_fallback() -> None:
    from backend.src.application.guardrails import DeterministicCopilotNarrator

    params = ProductionParameters("TRADITIONAL BAGUETTE", "2022-10-01", 1.20, 0.48, 0.0)
    forecast = QuantileForecast(120, 140, 155, 170, 185, 200, 215, 235, 260)
    opt = OptimizationResult("newsvendor_optimal", 200, 0.6, 0.6, 40.0, 0.72, 0.48, 126.0, 170, -14.5)

    narrator = DeterministicCopilotNarrator()
    narrative = narrator.build_fallback(
        params=params,
        optimization=opt,
        forecast=forecast,
        top_drivers=(),
        display_currency="ARS",
        fx_rate=1100.0,
    )
    assert "reducir la merma" not in narrative.action_steps[1].lower()
    assert "-14.5" not in narrative.action_steps[1]
    assert "sumar 14.5 unidades de cobertura adicional" in narrative.action_steps[1]
    assert "ARS $" in narrative.headline


def test_guardrail_rejects_directive_negative_waste_and_mode_contradictions() -> None:
    opt_reduce = OptimizationResult(
        "newsvendor_optimal", 200, 0.6, 0.6, 40.0, 0.72, 0.48, 126.0, 220, 15.0
    )

    with pytest.raises(GuardrailViolationError):
        NumericalFidelityValidator.extract_and_validate(
            raw_text=json.dumps(
                {
                    "headline": "Hornear exactamente 999 unidades hoy para cubrir la demanda (200).",
                    "action_steps": ["Paso 1", "Paso 2", "Paso 3"],
                    "risk_explanation": "Explicación suficiente de riesgo.",
                    "operational_tip": "Consejo operativo suficiente.",
                }
            ),
            optimization=opt_reduce,
            model_id="zai.glm-4.7-flash",
        )

    with pytest.raises(GuardrailViolationError):
        NumericalFidelityValidator.extract_and_validate(
            raw_text=json.dumps(
                {
                    "headline": "Hornea 200 unidades hoy.",
                    "action_steps": [
                        "Hornea 200 unidades.",
                        "Permite reducir la merma en -5.0 unidades.",
                        "Revisa ventas.",
                    ],
                    "risk_explanation": "Explicación suficiente de riesgo.",
                    "operational_tip": "Consejo operativo suficiente.",
                }
            ),
            optimization=opt_reduce,
            model_id="zai.glm-4.7-flash",
        )

    with pytest.raises(GuardrailViolationError):
        NumericalFidelityValidator.extract_and_validate(
            raw_text=json.dumps(
                {
                    "headline": "Hornea 200 unidades hoy.",
                    "action_steps": [
                        "Hornea 200 unidades.",
                        "Suma 15 unidades de cobertura adicional frente a la semana pasada.",
                        "Revisa ventas.",
                    ],
                    "risk_explanation": "Explicación suficiente de riesgo.",
                    "operational_tip": "Consejo operativo suficiente.",
                }
            ),
            optimization=opt_reduce,
            model_id="zai.glm-4.7-flash",
        )

    with pytest.raises(GuardrailViolationError):
        NumericalFidelityValidator.extract_and_validate(
            raw_text=json.dumps(
                {
                    "headline": "Hornea 200 unidades hoy.",
                    "action_steps": [
                        "Hornea 200 unidades.",
                        "Reduce la producción en 5.5 unidades respecto a la semana anterior.",
                        "Revisa ventas.",
                    ],
                    "risk_explanation": "Explicación suficiente de riesgo.",
                    "operational_tip": "Consejo operativo suficiente.",
                }
            ),
            optimization=opt_reduce,
            model_id="zai.glm-4.7-flash",
        )

    params = ProductionParameters("TRADITIONAL BAGUETTE", "2022-10-01", 1.2, 0.48, 0.0)
    forecast = QuantileForecast(120, 140, 155, 170, 185, 200, 215, 235, 260)
    drivers = (FeatureDriver("rolling_mean_7", 0.3512, 166.4286),)
    prompt_str = _build_user_prompt(params, opt_reduce, forecast, drivers)
    assert "166.4286" not in prompt_str
    assert "166.4" in prompt_str


def test_dynamodb_conditional_update_raises_already_closed() -> None:
    class ConditionalFailTable:
        def query(self, **_kwargs: Any) -> dict[str, Any]:
            return {"Items": [{"PK": "DECISION#BAGUETTE", "SK": "TS#1#dec-1"}]}

        def update_item(self, **_kwargs: Any) -> dict[str, Any]:
            raise ClientError(
                error_response={"Error": {"Code": "ConditionalCheckFailedException", "Message": "Closed"}},
                operation_name="UpdateItem",
            )

    class FakeDdbResource:
        def Table(self, _name: str) -> ConditionalFailTable:
            return ConditionalFailTable()

    repo = DynamoDBDecisionRepository(table_name="Test", dynamodb_resource=FakeDdbResource())
    outcome = ActualOutcome(190.0, "2026-12-14T22:00:00+00:00", 120.0, 10.0, 0.0, 100.0, 20.0, 20.0, 10.0)
    with pytest.raises(DecisionAlreadyClosedError):
        repo.update_actual_outcome("dec-1", outcome)

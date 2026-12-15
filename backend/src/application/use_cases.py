"""Application use cases orchestrating domain services and segregated ports."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from backend.src.application.guardrails import (
    DeterministicCopilotNarrator,
    NumericalFidelityValidator,
)
from backend.src.application.ports import (
    ArtifactCatalogPort,
    CopilotNarratorPort,
    DecisionRepositoryPort,
    QuantileInferencePort,
)
from backend.src.application.schemas import (
    DecisionListResponseDTO,
    DecisionResponseDTO,
    GenerateDecisionRequestDTO,
    QuantilesMapDTO,
    RecordActualSalesRequestDTO,
    SensitivityPointDTO,
    SimulateTelemetryDTO,
    SimulateWhatIfRequestDTO,
    SimulateWhatIfResponseDTO,
)
from backend.src.domain.entities import (
    DecisionRecord,
    DecisionTelemetry,
    ProductionParameters,
    QuantileForecast,
)
from backend.src.domain.exceptions import (
    DecisionAlreadyClosedError,
    DecisionNotFoundError,
)
from backend.src.domain.feature_builder import DomainFeatureBuilder
from backend.src.domain.newsvendor import NewsvendorOptimizer


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class GenerateDecisionUseCase:
    """Orchestrates feature build -> SageMaker quantiles -> Newsvendor -> Bedrock -> DynamoDB."""

    def __init__(
        self,
        inference_port: QuantileInferencePort,
        narrator_port: CopilotNarratorPort,
        repository_port: DecisionRepositoryPort,
        catalog_port: ArtifactCatalogPort,
        optimizer: NewsvendorOptimizer | None = None,
        clock_fn: Callable[[], str] | None = None,
    ) -> None:
        self._inference = inference_port
        self._narrator = narrator_port
        self._repository = repository_port
        self._catalog = catalog_port
        self._optimizer = optimizer or NewsvendorOptimizer()
        self._clock_fn = clock_fn or _utc_now_iso
        self._fallback_narrator = DeterministicCopilotNarrator()

    def execute(
        self,
        request: GenerateDecisionRequestDTO,
        correlation_id: str,
    ) -> DecisionResponseDTO:
        """Run complete decision pipeline and persist result."""
        total_start_ns = time.perf_counter_ns()
        product_entry = self._catalog.get_product(request.product_article)
        product_id = int(product_entry["product_id"])
        canonical_article = str(product_entry["article"])

        if request.recent_history is not None:
            history_quantities = list(request.recent_history)
        else:
            history_quantities = [
                float(item["quantity"]) for item in product_entry["recent_history"]
            ]

        params = ProductionParameters(
            product_article=canonical_article,
            target_date=request.target_date.isoformat(),
            unit_price=request.unit_price,
            unit_cost=request.unit_cost,
            salvage_value=request.salvage_value,
            strategy=request.strategy,
        )

        features = DomainFeatureBuilder.build_features(
            recent_quantities=history_quantities,
            target_date=params.target_date,
            product_id=product_id,
        )
        baseline_naive_qty = max(0, round(features["lag_7"]))

        forecast, top_drivers, sagemaker_ms = self._inference.predict_quantiles(
            product_id=product_id,
            features=features,
        )
        optimization = self._optimizer.optimize(
            params=params,
            forecast=forecast,
            baseline_naive_quantity=baseline_naive_qty,
        )

        narrative = None
        bedrock_ms = 0.0
        if request.include_narrative:
            try:
                candidate, bedrock_ms = self._narrator.generate_narrative(
                    params=params,
                    optimization=optimization,
                    forecast=forecast,
                    top_drivers=top_drivers,
                    display_currency=request.display_currency,
                    fx_rate=request.fx_rate,
                )
                NumericalFidelityValidator.validate_narrative(
                    narrative=candidate,
                    expected_quantity=optimization.recommended_quantity,
                    waste_reduction_units=optimization.estimated_waste_reduction_units,
                )
                narrative = candidate
            except Exception:  # noqa: BLE001 — narrator failure must fall back deterministically
                narrative = self._fallback_narrator.build_fallback(
                    params=params,
                    optimization=optimization,
                    forecast=forecast,
                    top_drivers=top_drivers,
                    display_currency=request.display_currency,
                    fx_rate=request.fx_rate,
                )

        total_ms = round((time.perf_counter_ns() - total_start_ns) / 1_000_000.0, 3)
        record = DecisionRecord(
            decision_id=f"dec-{uuid4().hex[:12]}",
            created_at=self._clock_fn(),
            product_article=canonical_article,
            target_date=params.target_date,
            strategy=optimization.strategy,
            unit_price=params.unit_price,
            unit_cost=params.unit_cost,
            salvage_value=params.salvage_value,
            recommended_quantity=optimization.recommended_quantity,
            critical_fractile=optimization.critical_fractile,
            effective_quantile=optimization.effective_quantile,
            stockout_probability_pct=optimization.stockout_probability_pct,
            expected_underage_cost_unit=optimization.expected_underage_cost_unit,
            expected_overage_cost_unit=optimization.expected_overage_cost_unit,
            expected_profit_at_p50=optimization.expected_profit_at_p50,
            baseline_naive_quantity=optimization.baseline_naive_quantity,
            estimated_waste_reduction_units=optimization.estimated_waste_reduction_units,
            quantiles=forecast,
            top_drivers=top_drivers,
            narrative=narrative,
            telemetry=DecisionTelemetry(
                sagemaker_ms=round(sagemaker_ms, 3),
                bedrock_ms=round(bedrock_ms, 3),
                total_ms=total_ms,
                correlation_id=correlation_id,
            ),
            actual_outcome=None,
        )

        self._repository.save(record)
        return DecisionResponseDTO.from_domain(record)


class SimulateWhatIfUseCase:
    """Instantaneous deterministic Newsvendor simulation without calling Bedrock."""

    def __init__(
        self,
        inference_port: QuantileInferencePort,
        catalog_port: ArtifactCatalogPort,
        optimizer: NewsvendorOptimizer | None = None,
    ) -> None:
        self._inference = inference_port
        self._catalog = catalog_port
        self._optimizer = optimizer or NewsvendorOptimizer()

    def execute(
        self,
        request: SimulateWhatIfRequestDTO,
        correlation_id: str,
    ) -> SimulateWhatIfResponseDTO:
        """Recalculate optimal quantity and sensitivity curve in milliseconds."""
        start_ns = time.perf_counter_ns()

        if request.quantiles is not None:
            forecast = QuantileForecast.from_raw_mapping(request.quantiles.model_dump())
            article = (request.product_article or "SIMULATED").strip().upper()
            target_date_str = request.target_date.isoformat() if request.target_date else "2026-01-01"
            baseline_qty = round(forecast.p50)
        else:
            product_entry = self._catalog.get_product(str(request.product_article))
            article = str(product_entry["article"])
            product_id = int(product_entry["product_id"])
            target_date_str = (
                request.target_date.isoformat()
                if request.target_date is not None
                else str(product_entry["next_suggested_date"])
            )
            history = [float(item["quantity"]) for item in product_entry["recent_history"]]
            features = DomainFeatureBuilder.build_features(
                recent_quantities=history,
                target_date=target_date_str,
                product_id=product_id,
            )
            baseline_qty = max(0, round(features["lag_7"]))
            forecast, _, _ = self._inference.predict_quantiles(
                product_id=product_id,
                features=features,
            )

        params = ProductionParameters(
            product_article=article,
            target_date=target_date_str,
            unit_price=request.unit_price,
            unit_cost=request.unit_cost,
            salvage_value=request.salvage_value,
            strategy=request.strategy,
        )

        optimization = self._optimizer.optimize(
            params=params,
            forecast=forecast,
            baseline_naive_quantity=baseline_qty,
        )
        curve = self._optimizer.build_sensitivity_curve(params=params, forecast=forecast)
        elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 3)

        return SimulateWhatIfResponseDTO(
            strategy=optimization.strategy,
            recommended_quantity=optimization.recommended_quantity,
            critical_fractile=optimization.critical_fractile,
            effective_quantile=optimization.effective_quantile,
            stockout_probability_pct=optimization.stockout_probability_pct,
            expected_underage_cost_unit=optimization.expected_underage_cost_unit,
            expected_overage_cost_unit=optimization.expected_overage_cost_unit,
            expected_profit_at_p50=optimization.expected_profit_at_p50,
            quantiles=QuantilesMapDTO(**forecast.as_dict()),
            sensitivity_curve=[SensitivityPointDTO.from_domain(pt) for pt in curve],
            telemetry=SimulateTelemetryDTO(
                computation_ms=elapsed_ms,
                correlation_id=correlation_id,
            ),
        )


class GetCatalogUseCase:
    """Returns Top-5 product catalog with real recent lags for 1-click UI preloading."""

    def __init__(self, catalog_port: ArtifactCatalogPort) -> None:
        self._catalog = catalog_port

    def execute(self) -> dict[str, Any]:
        return self._catalog.get_catalog()


class GetBacktestReportUseCase:
    """Returns walk-forward backtest report loaded from S3 artifact store."""

    def __init__(self, catalog_port: ArtifactCatalogPort) -> None:
        self._catalog = catalog_port

    def execute(self) -> dict[str, Any]:
        return self._catalog.get_backtest_report()


class ListDecisionsUseCase:
    """Lists recent persisted baking decisions ordered newest first."""

    def __init__(self, repository_port: DecisionRepositoryPort) -> None:
        self._repository = repository_port

    def execute(self, limit: int = 20) -> DecisionListResponseDTO:
        records = self._repository.list_recent(limit=limit)
        items = [DecisionResponseDTO.from_domain(rec) for rec in records]
        return DecisionListResponseDTO(items=items, count=len(items))


class RecordActualSalesUseCase:
    """Records end-of-day sales and evaluates realized profit/waste vs. naive baseline."""

    def __init__(
        self,
        repository_port: DecisionRepositoryPort,
        optimizer: NewsvendorOptimizer | None = None,
        clock_fn: Callable[[], str] | None = None,
    ) -> None:
        self._repository = repository_port
        self._optimizer = optimizer or NewsvendorOptimizer()
        self._clock_fn = clock_fn or _utc_now_iso

    def execute(
        self,
        decision_id: str,
        request: RecordActualSalesRequestDTO,
    ) -> DecisionResponseDTO:
        existing = self._repository.get_by_id(decision_id)
        if existing is None:
            raise DecisionNotFoundError(f"Decision '{decision_id}' not found.")
        if existing.actual_outcome is not None:
            raise DecisionAlreadyClosedError(
                f"Decision '{decision_id}' already has a recorded actual outcome."
            )

        outcome = self._optimizer.evaluate_actual_outcome(
            recommended_quantity=existing.recommended_quantity,
            baseline_naive_quantity=existing.baseline_naive_quantity,
            actual_sold_units=request.actual_sold_units,
            unit_price=existing.unit_price,
            unit_cost=existing.unit_cost,
            salvage_value=existing.salvage_value,
            recorded_at=self._clock_fn(),
        )
        updated = self._repository.update_actual_outcome(decision_id=decision_id, outcome=outcome)
        return DecisionResponseDTO.from_domain(updated)

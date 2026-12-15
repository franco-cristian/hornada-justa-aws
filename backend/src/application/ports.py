"""Segregated application ports (Interface Segregation & Dependency Inversion)."""

from __future__ import annotations

from typing import Any, Protocol

from backend.src.domain.entities import (
    ActualOutcome,
    CopilotNarrative,
    DecisionRecord,
    FeatureDriver,
    OptimizationResult,
    ProductionParameters,
    QuantileForecast,
)


class QuantileInferencePort(Protocol):
    """Port for demand quantile prediction (e.g., Amazon SageMaker Serverless)."""

    def predict_quantiles(
        self,
        product_id: int,
        features: dict[str, float],
    ) -> tuple[QuantileForecast, tuple[FeatureDriver, ...], float]:
        """Return (QuantileForecast, top_drivers, inference_latency_ms)."""
        ...


class CopilotNarratorPort(Protocol):
    """Port for generating executive Spanish explanations (e.g., Amazon Bedrock)."""

    def generate_narrative(
        self,
        params: ProductionParameters,
        optimization: OptimizationResult,
        forecast: QuantileForecast,
        top_drivers: tuple[FeatureDriver, ...],
        display_currency: str = "EUR",
        fx_rate: float = 1.0,
    ) -> tuple[CopilotNarrative, float]:
        """Return (CopilotNarrative, narrator_latency_ms)."""
        ...


class DecisionRepositoryPort(Protocol):
    """Port for decision persistence and end-of-day actuals tracking."""

    def save(self, record: DecisionRecord) -> None:
        """Persist a new decision record."""
        ...

    def list_recent(self, limit: int = 20) -> list[DecisionRecord]:
        """Return the most recent decisions ordered newest first."""
        ...

    def get_by_id(self, decision_id: str) -> DecisionRecord | None:
        """Fetch a single decision by ID or return None if missing."""
        ...

    def update_actual_outcome(self, decision_id: str, outcome: ActualOutcome) -> DecisionRecord:
        """Attach end-of-day ActualOutcome to an existing decision and return updated record."""
        ...


class ArtifactCatalogPort(Protocol):
    """Port for loading Top-5 product catalog and walk-forward backtest report."""

    def get_catalog(self) -> dict[str, Any]:
        """Return full product_catalog.json payload."""
        ...

    def get_backtest_report(self) -> dict[str, Any]:
        """Return full backtest_report.json payload."""
        ...

    def get_product(self, product_article: str) -> dict[str, Any]:
        """Return a single catalog entry matching product_article or raise ProductNotFoundError."""
        ...

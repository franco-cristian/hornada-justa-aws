"""Immutable domain entities and value objects for Hornada Justa."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

StrategyName = Literal["newsvendor_optimal", "waste_guard"]
NarrativeSource = Literal["bedrock", "deterministic_fallback"]

QUANTILE_LEVELS: tuple[float, ...] = (0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90)
QUANTILE_KEYS: tuple[str, ...] = tuple(f"p{round(q * 100)}" for q in QUANTILE_LEVELS)


@dataclass(frozen=True)
class ProductionParameters:
    """Validated economic parameters for a single product's daily baking decision."""

    product_article: str
    target_date: str
    unit_price: float
    unit_cost: float
    salvage_value: float = 0.0
    strategy: StrategyName = "newsvendor_optimal"

    def __post_init__(self) -> None:
        from backend.src.domain.exceptions import DomainValidationError

        if not self.product_article.strip():
            raise DomainValidationError("product_article cannot be empty.")
        values = (self.unit_price, self.unit_cost, self.salvage_value)
        if any(not math.isfinite(val) for val in values):
            raise DomainValidationError("Economic parameters must be finite numbers.")
        if self.salvage_value < 0.0:
            raise DomainValidationError("salvage_value must be non-negative.")
        if self.unit_cost < self.salvage_value:
            raise DomainValidationError("unit_cost must be greater than or equal to salvage_value.")
        if self.unit_price <= self.unit_cost:
            raise DomainValidationError("unit_price must be strictly greater than unit_cost.")


@dataclass(frozen=True)
class QuantileForecast:
    """Monotonically non-decreasing non-negative demand quantiles P10..P90."""

    p10: float
    p20: float
    p30: float
    p40: float
    p50: float
    p60: float
    p70: float
    p80: float
    p90: float

    def __post_init__(self) -> None:
        from backend.src.domain.exceptions import DomainValidationError

        raw = self.as_tuple()
        if any(not math.isfinite(v) or v < 0.0 for v in raw):
            raise DomainValidationError("All quantile values must be finite and non-negative.")
        if any(raw[i] > raw[i + 1] for i in range(len(raw) - 1)):
            raise DomainValidationError("Quantiles must be monotonically non-decreasing (P10 <= ... <= P90).")

    @classmethod
    def from_raw_mapping(cls, raw: dict[str, float]) -> QuantileForecast:
        """Normalize raw quantile dictionary, clamp >= 0, and enforce monotonicity."""
        from backend.src.domain.exceptions import DomainValidationError

        normalized = {str(k).strip().lower(): float(v) for k, v in raw.items()}
        missing = [key for key in QUANTILE_KEYS if key not in normalized]
        if missing:
            raise DomainValidationError(f"Missing required quantile keys: {missing}")

        vals = [normalized[key] for key in QUANTILE_KEYS]
        if any(not math.isfinite(val) for val in vals):
            raise DomainValidationError("All quantile predictions must be finite numbers.")

        monotonic: list[float] = []
        running_max = 0.0
        for val in vals:
            running_max = max(running_max, val, 0.0)
            monotonic.append(round(running_max, 4))

        return cls(*monotonic)

    def as_tuple(self) -> tuple[float, ...]:
        """Return ordered tuple (p10, ..., p90)."""
        return (
            self.p10,
            self.p20,
            self.p30,
            self.p40,
            self.p50,
            self.p60,
            self.p70,
            self.p80,
            self.p90,
        )

    def as_dict(self) -> dict[str, float]:
        """Return ordered dict {'p10': ..., ..., 'p90': ...}."""
        return dict(zip(QUANTILE_KEYS, self.as_tuple()))


@dataclass(frozen=True)
class FeatureDriver:
    """Single explanatory feature importance entry returned by ML inference."""

    feature: str
    importance: float
    value: float


@dataclass(frozen=True)
class SensitivityPoint:
    """Expected economic outcome across the P10-P90 distribution at quantile q."""

    quantile: float
    quantity: int
    expected_profit: float
    stockout_probability_pct: float
    expected_waste_units: float


@dataclass(frozen=True)
class OptimizationResult:
    """Deterministic Newsvendor optimization outcome computed in pure Python."""

    strategy: StrategyName
    recommended_quantity: int
    critical_fractile: float
    effective_quantile: float
    stockout_probability_pct: float
    expected_underage_cost_unit: float
    expected_overage_cost_unit: float
    expected_profit_at_p50: float
    baseline_naive_quantity: int
    estimated_waste_reduction_units: float


@dataclass(frozen=True)
class CopilotNarrative:
    """Structured Spanish executive explanation validated against domain numbers."""

    headline: str
    action_steps: tuple[str, str, str]
    risk_explanation: str
    operational_tip: str
    source: NarrativeSource
    model_id: str


@dataclass(frozen=True)
class ActualOutcome:
    """Realized end-of-day economic comparison once actual units sold are recorded."""

    actual_sold_units: float
    recorded_at: str
    actual_net_profit_eur: float
    actual_waste_units: float
    actual_stockout_units: float
    naive_net_profit_eur: float
    naive_waste_units: float
    realized_savings_vs_naive_eur: float
    realized_waste_reduction_units: float


@dataclass(frozen=True)
class DecisionTelemetry:
    """Latency and correlation telemetry for observability."""

    sagemaker_ms: float
    bedrock_ms: float
    total_ms: float
    correlation_id: str


@dataclass(frozen=True)
class DecisionRecord:
    """Aggregate root representing a persisted baking decision."""

    decision_id: str
    created_at: str
    product_article: str
    target_date: str
    strategy: StrategyName
    unit_price: float
    unit_cost: float
    salvage_value: float
    recommended_quantity: int
    critical_fractile: float
    effective_quantile: float
    stockout_probability_pct: float
    expected_underage_cost_unit: float
    expected_overage_cost_unit: float
    expected_profit_at_p50: float
    baseline_naive_quantity: int
    estimated_waste_reduction_units: float
    quantiles: QuantileForecast
    top_drivers: tuple[FeatureDriver, ...]
    narrative: CopilotNarrative | None
    telemetry: DecisionTelemetry
    actual_outcome: ActualOutcome | None = None

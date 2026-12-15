"""Strict Pydantic v2 DTOs aligned 1:1 with contracts/openapi.yaml."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from backend.src.domain.entities import (
    ActualOutcome,
    CopilotNarrative,
    DecisionRecord,
    NarrativeSource,
    SensitivityPoint,
    StrategyName,
)

DisplayCurrency = Annotated[
    Literal["EUR", "USD", "ARS", "MXN", "BRL", "COP"],
    BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
]


class _StrictDTO(BaseModel):
    """Base DTO forbidding extra fields and enforcing immutability."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class HealthResponseDTO(_StrictDTO):
    status: str
    region: str
    version: str
    sagemaker_endpoint: str
    bedrock_model_id: str
    bedrock_fallback_model_id: str


class QuantilesMapDTO(_StrictDTO):
    p10: float = Field(ge=0.0)
    p20: float = Field(ge=0.0)
    p30: float = Field(ge=0.0)
    p40: float = Field(ge=0.0)
    p50: float = Field(ge=0.0)
    p60: float = Field(ge=0.0)
    p70: float = Field(ge=0.0)
    p80: float = Field(ge=0.0)
    p90: float = Field(ge=0.0)


class FeatureDriverDTO(_StrictDTO):
    feature: str
    importance: float
    value: float


class CopilotNarrativeDTO(_StrictDTO):
    headline: str = Field(min_length=1)
    action_steps: tuple[str, str, str]
    risk_explanation: str = Field(min_length=1)
    operational_tip: str = Field(min_length=1)
    source: NarrativeSource
    model_id: str


class DecisionTelemetryDTO(_StrictDTO):
    sagemaker_ms: float
    bedrock_ms: float
    total_ms: float
    correlation_id: str


class ActualOutcomeDTO(_StrictDTO):
    actual_sold_units: float = Field(ge=0.0)
    recorded_at: str
    actual_net_profit_eur: float
    actual_waste_units: float
    actual_stockout_units: float
    naive_net_profit_eur: float
    naive_waste_units: float
    realized_savings_vs_naive_eur: float
    realized_waste_reduction_units: float

    @classmethod
    def from_domain(cls, outcome: ActualOutcome) -> ActualOutcomeDTO:
        return cls(
            actual_sold_units=outcome.actual_sold_units,
            recorded_at=outcome.recorded_at,
            actual_net_profit_eur=outcome.actual_net_profit_eur,
            actual_waste_units=outcome.actual_waste_units,
            actual_stockout_units=outcome.actual_stockout_units,
            naive_net_profit_eur=outcome.naive_net_profit_eur,
            naive_waste_units=outcome.naive_waste_units,
            realized_savings_vs_naive_eur=outcome.realized_savings_vs_naive_eur,
            realized_waste_reduction_units=outcome.realized_waste_reduction_units,
        )


class GenerateDecisionRequestDTO(_StrictDTO):
    product_article: str = Field(min_length=1, max_length=100)
    target_date: date
    unit_price: float = Field(gt=0.0, le=10000.0)
    unit_cost: float = Field(ge=0.0, le=10000.0)
    salvage_value: float = Field(default=0.0, ge=0.0, le=10000.0)
    strategy: StrategyName = "newsvendor_optimal"
    recent_history: list[float] | None = Field(default=None, min_length=28, max_length=365)
    include_narrative: bool = True
    display_currency: DisplayCurrency = "EUR"
    fx_rate: float = Field(default=1.0, gt=0.0, le=100000.0)

    @model_validator(mode="after")
    def validate_history_values(self) -> GenerateDecisionRequestDTO:
        if self.recent_history is not None and any(
            val < 0.0 or val > 100000.0 for val in self.recent_history
        ):
            raise ValueError("recent_history values must be between 0 and 100000.")
        return self


class DecisionResponseDTO(_StrictDTO):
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
    quantiles: QuantilesMapDTO
    top_drivers: list[FeatureDriverDTO]
    narrative: CopilotNarrativeDTO | None
    telemetry: DecisionTelemetryDTO
    actual_outcome: ActualOutcomeDTO | None = None

    @classmethod
    def from_domain(cls, record: DecisionRecord) -> DecisionResponseDTO:
        narrative_dto = (
            CopilotNarrativeDTO(
                headline=record.narrative.headline,
                action_steps=record.narrative.action_steps,
                risk_explanation=record.narrative.risk_explanation,
                operational_tip=record.narrative.operational_tip,
                source=record.narrative.source,
                model_id=record.narrative.model_id,
            )
            if record.narrative is not None
            else None
        )
        return cls(
            decision_id=record.decision_id,
            created_at=record.created_at,
            product_article=record.product_article,
            target_date=record.target_date,
            strategy=record.strategy,
            unit_price=record.unit_price,
            unit_cost=record.unit_cost,
            salvage_value=record.salvage_value,
            recommended_quantity=record.recommended_quantity,
            critical_fractile=record.critical_fractile,
            effective_quantile=record.effective_quantile,
            stockout_probability_pct=record.stockout_probability_pct,
            expected_underage_cost_unit=record.expected_underage_cost_unit,
            expected_overage_cost_unit=record.expected_overage_cost_unit,
            expected_profit_at_p50=record.expected_profit_at_p50,
            baseline_naive_quantity=record.baseline_naive_quantity,
            estimated_waste_reduction_units=record.estimated_waste_reduction_units,
            quantiles=QuantilesMapDTO(**record.quantiles.as_dict()),
            top_drivers=[
                FeatureDriverDTO(
                    feature=driver.feature,
                    importance=driver.importance,
                    value=driver.value,
                )
                for driver in record.top_drivers
            ],
            narrative=narrative_dto,
            telemetry=DecisionTelemetryDTO(
                sagemaker_ms=record.telemetry.sagemaker_ms,
                bedrock_ms=record.telemetry.bedrock_ms,
                total_ms=record.telemetry.total_ms,
                correlation_id=record.telemetry.correlation_id,
            ),
            actual_outcome=(
                ActualOutcomeDTO.from_domain(record.actual_outcome)
                if record.actual_outcome is not None
                else None
            ),
        )


class DecisionListResponseDTO(_StrictDTO):
    items: list[DecisionResponseDTO]
    count: int


class SimulateWhatIfRequestDTO(_StrictDTO):
    unit_price: float = Field(gt=0.0, le=10000.0)
    unit_cost: float = Field(ge=0.0, le=10000.0)
    salvage_value: float = Field(default=0.0, ge=0.0, le=10000.0)
    strategy: StrategyName = "newsvendor_optimal"
    quantiles: QuantilesMapDTO | None = None
    product_article: str | None = None
    target_date: date | None = None

    @model_validator(mode="after")
    def validate_source_of_quantiles(self) -> SimulateWhatIfRequestDTO:
        if self.quantiles is None and not (self.product_article and self.product_article.strip()):
            raise ValueError("Provide either 'quantiles' or 'product_article' to run simulation.")
        return self


class SensitivityPointDTO(_StrictDTO):
    quantile: float
    quantity: int
    expected_profit: float
    stockout_probability_pct: float
    expected_waste_units: float

    @classmethod
    def from_domain(cls, point: SensitivityPoint) -> SensitivityPointDTO:
        return cls(
            quantile=point.quantile,
            quantity=point.quantity,
            expected_profit=point.expected_profit,
            stockout_probability_pct=point.stockout_probability_pct,
            expected_waste_units=point.expected_waste_units,
        )


class SimulateTelemetryDTO(_StrictDTO):
    computation_ms: float
    correlation_id: str


class SimulateWhatIfResponseDTO(_StrictDTO):
    strategy: StrategyName
    recommended_quantity: int
    critical_fractile: float
    effective_quantile: float
    stockout_probability_pct: float
    expected_underage_cost_unit: float
    expected_overage_cost_unit: float
    expected_profit_at_p50: float
    quantiles: QuantilesMapDTO
    sensitivity_curve: list[SensitivityPointDTO]
    telemetry: SimulateTelemetryDTO


class RecordActualSalesRequestDTO(_StrictDTO):
    actual_sold_units: float = Field(ge=0.0, le=100000.0)


def domain_narrative_from_dict(payload: dict[str, Any], source: NarrativeSource, model_id: str) -> CopilotNarrative:
    """Helper converting validated narrative dict into domain CopilotNarrative."""
    steps = payload["action_steps"]
    return CopilotNarrative(
        headline=str(payload["headline"]).strip(),
        action_steps=(str(steps[0]).strip(), str(steps[1]).strip(), str(steps[2]).strip()),
        risk_explanation=str(payload["risk_explanation"]).strip(),
        operational_tip=str(payload["operational_tip"]).strip(),
        source=source,
        model_id=model_id,
    )

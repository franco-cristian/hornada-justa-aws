"""Post-response numerical fidelity guardrails and deterministic Spanish fallback narrator."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.src.domain.entities import (
    CopilotNarrative,
    FeatureDriver,
    OptimizationResult,
    ProductionParameters,
    QuantileForecast,
)

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)
_PRODUCTION_DIRECTIVE_RE = re.compile(
    r"(?:hornea|horneá|hornear|producir|preparar|recomiendo|recomendamos|cantidad\s+óptima(?:\s+de)?)"
    r"\s+(?:exactamente\s+|aproximadamente\s+|unos\s+)?(\d+)\b",
    re.IGNORECASE,
)
_NEGATIVE_WASTE_PHRASE_RE = re.compile(
    r"reducir\s+(?:la\s+)?merma\s+(?:estimada\s+)?en\s+-\d",
    re.IGNORECASE,
)
_PRODUCTION_WASTE_CONFUSION_RE = re.compile(
    r"reduc(?:e|ir)\s+(?:la\s+)?producci[oó]n\s+en\s+\d+(?:[.,]\d+)?",
    re.IGNORECASE,
)

_FEATURE_LABELS_ES: dict[str, str] = {
    "lag_1": "venta de ayer",
    "lag_7": "venta del mismo día la semana pasada",
    "lag_14": "venta de hace dos semanas",
    "rolling_mean_7": "promedio móvil de 7 días",
    "rolling_std_7": "variabilidad reciente de 7 días",
    "rolling_mean_28": "tendencia base de 28 días",
    "rolling_max_7": "pico máximo de la última semana",
    "day_of_week": "día de la semana",
    "is_weekend": "efecto fin de semana",
    "day_of_month": "día del mes",
    "month": "estacionalidad mensual",
    "sin_dow": "ciclo semanal",
    "cos_dow": "ciclo semanal",
    "sin_month": "ciclo anual",
    "cos_month": "ciclo anual",
    "product_id": "perfil histórico del producto",
}


def _format_grouped_number(
    value: float,
    decimals: int,
    thousands_sep: str,
    decimal_sep: str,
) -> str:
    raw = f"{value:,.{decimals}f}"
    # Replace placeholders so swapping ',' and '.' never collides.
    return raw.replace(",", "__TH__").replace(".", decimal_sep).replace("__TH__", thousands_sep)


def format_display_amount(amount_eur: float, display_currency: str = "EUR", fx_rate: float = 1.0) -> str:
    """Format an EUR-canonical monetary amount aligned 1:1 with the frontend currency formatter."""
    code = display_currency.strip().upper() or "EUR"
    converted = amount_eur * fx_rate

    if code == "EUR":
        return f"{_format_grouped_number(converted, 2, '.', ',')} €"
    if code == "BRL":
        return f"R$ {_format_grouped_number(converted, 2, '.', ',')}"
    if code == "ARS":
        return f"ARS ${_format_grouped_number(converted, 0, '.', ',')}"
    if code == "COP":
        return f"COP ${_format_grouped_number(converted, 0, '.', ',')}"
    if code == "USD":
        return f"USD ${_format_grouped_number(converted, 2, ',', '.')}"
    if code == "MXN":
        return f"MXN ${_format_grouped_number(converted, 2, ',', '.')}"
    return f"{code} {_format_grouped_number(converted, 2, ',', '.')}"


def describe_waste_delta(
    waste_reduction_units: float,
    baseline_naive_quantity: int,
) -> str:
    """Describe expected waste delta vs. naive baseline without negative-reduction phrasing."""
    if waste_reduction_units > 0.0:
        return (
            f"Comparado con repetir la semana pasada ({baseline_naive_quantity} uds), "
            f"esta meta permite reducir la merma estimada en {waste_reduction_units:.1f} unidades."
        )
    if waste_reduction_units < 0.0:
        return (
            f"Comparado con repetir la semana pasada ({baseline_naive_quantity} uds), "
            f"esta meta permite sumar {abs(waste_reduction_units):.1f} unidades de cobertura adicional "
            "para evitar quiebres de stock."
        )
    return (
        f"Mantiene el mismo balance de unidades que repetir la semana pasada ({baseline_naive_quantity} uds)."
    )


class _RawLLMJSON(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str = Field(min_length=5)
    action_steps: list[str] = Field(min_length=3, max_length=3)
    risk_explanation: str = Field(min_length=10)
    operational_tip: str = Field(min_length=10)

    @field_validator("headline", "risk_explanation", "operational_tip")
    @classmethod
    def non_blank_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Narrative field cannot be blank.")
        return cleaned

    @field_validator("action_steps")
    @classmethod
    def non_blank_steps(cls, steps: list[str]) -> list[str]:
        cleaned = [step.strip() for step in steps]
        if any(not step for step in cleaned):
            raise ValueError("All 3 action_steps must be non-empty.")
        return cleaned


class GuardrailViolationError(ValueError):
    """Raised when an LLM output fails structural JSON or numerical fidelity checks."""


class NumericalFidelityValidator:
    """Validates Bedrock JSON structure and ensures the recommended quantity and sign logic stay intact."""

    @staticmethod
    def extract_and_validate(
        raw_text: str,
        optimization: OptimizationResult,
        model_id: str,
    ) -> CopilotNarrative:
        """Parse raw LLM response, verify schema, and enforce exact numerical consistency."""
        match = _JSON_BLOCK_RE.search(raw_text.strip())
        if not match:
            raise GuardrailViolationError("LLM response did not contain a valid JSON object.")

        try:
            parsed_raw: Any = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise GuardrailViolationError(f"Invalid JSON returned by LLM: {exc}") from exc

        try:
            validated = _RawLLMJSON.model_validate(parsed_raw)
        except Exception as exc:
            raise GuardrailViolationError(f"LLM JSON schema mismatch: {exc}") from exc

        narrative = CopilotNarrative(
            headline=validated.headline,
            action_steps=(
                validated.action_steps[0],
                validated.action_steps[1],
                validated.action_steps[2],
            ),
            risk_explanation=validated.risk_explanation,
            operational_tip=validated.operational_tip,
            source="bedrock",
            model_id=model_id,
        )
        NumericalFidelityValidator.validate_narrative(
            narrative=narrative,
            expected_quantity=optimization.recommended_quantity,
            waste_reduction_units=optimization.estimated_waste_reduction_units,
        )
        return narrative

    @staticmethod
    def validate_narrative(
        narrative: CopilotNarrative,
        expected_quantity: int,
        waste_reduction_units: float | None = None,
    ) -> None:
        """Verify exact recommended_quantity, forbid negative waste phrasing, and check mode coherence."""
        qty_token = str(expected_quantity)
        full_text = " ".join(
            [
                narrative.headline,
                *narrative.action_steps,
                narrative.risk_explanation,
                narrative.operational_tip,
            ]
        )

        if not re.search(rf"\b{re.escape(qty_token)}\b", full_text):
            raise GuardrailViolationError(
                f"LLM narrative omitted exact recommended_quantity ({expected_quantity})."
            )

        if _NEGATIVE_WASTE_PHRASE_RE.search(full_text):
            raise GuardrailViolationError(
                "LLM narrative emitted forbidden negative waste reduction phrasing."
            )

        if _PRODUCTION_WASTE_CONFUSION_RE.search(full_text):
            raise GuardrailViolationError(
                "LLM narrative must state 'reduce la merma estimada en X unidades', never 'reduce la producción en X'."
            )

        directive_targets = [
            int(match.group(1))
            for match in _PRODUCTION_DIRECTIVE_RE.finditer(
                narrative.headline + " " + " ".join(narrative.action_steps)
            )
        ]
        if any(val != expected_quantity for val in directive_targets):
            raise GuardrailViolationError(
                f"LLM narrative contradicted recommended_quantity={expected_quantity} "
                f"with directive values {directive_targets}."
            )

        if waste_reduction_units is not None:
            lowered = full_text.lower()
            if waste_reduction_units > 0.0 and "cobertura adicional" in lowered:
                raise GuardrailViolationError(
                    "LLM narrative mentioned 'cobertura adicional' while mode is REDUCE_MERMA."
                )
            if waste_reduction_units < 0.0 and (
                "reducir la merma" in lowered or "reduce la merma" in lowered
            ):
                raise GuardrailViolationError(
                    "LLM narrative mentioned 'reducir la merma' while mode is AUMENTA_COBERTURA."
                )


class DeterministicCopilotNarrator:
    """Pure Python fallback narrator using verified domain numbers in neutral baker Spanish."""

    MODEL_ID: str = "deterministic-newsvendor-v1"

    def build_fallback(
        self,
        params: ProductionParameters,
        optimization: OptimizationResult,
        forecast: QuantileForecast,
        top_drivers: tuple[FeatureDriver, ...],
        display_currency: str = "EUR",
        fx_rate: float = 1.0,
    ) -> CopilotNarrative:
        """Build an actionable Spanish explanation free of statistical jargon."""
        qty = optimization.recommended_quantity
        product_label = params.product_article.title()
        stockout_pct = optimization.stockout_probability_pct
        service_pct = round(100.0 - stockout_pct, 1)
        low_sales = round(forecast.p10)
        central_sales = round(forecast.p50)
        high_sales = round(forecast.p90)

        profit_str = format_display_amount(optimization.expected_profit_at_p50, display_currency, fx_rate)
        price_str = format_display_amount(params.unit_price, display_currency, fx_rate)
        cost_str = format_display_amount(params.unit_cost, display_currency, fx_rate)
        salvage_str = format_display_amount(params.salvage_value, display_currency, fx_rate)
        cu_str = format_display_amount(optimization.expected_underage_cost_unit, display_currency, fx_rate)
        co_str = format_display_amount(optimization.expected_overage_cost_unit, display_currency, fx_rate)

        driver_names = [
            _FEATURE_LABELS_ES.get(driver.feature, driver.feature)
            for driver in top_drivers[:2]
        ]
        drivers_phrase = " y ".join(driver_names) if driver_names else "la demanda reciente"

        headline = (
            f"Hornea {qty} unidades de {product_label} para el {params.target_date}, "
            f"proyectando una ganancia central de {profit_str}."
        )

        waste_step = describe_waste_delta(
            waste_reduction_units=optimization.estimated_waste_reduction_units,
            baseline_naive_quantity=optimization.baseline_naive_quantity,
        )

        action_steps = (
            (
                f"Programa una hornada base de {qty} unidades de {product_label} "
                f"(rango probable de ventas: {low_sales} a {high_sales} uds)."
            ),
            waste_step,
            f"Revisa el ritmo de salida a media mañana considerando que el cálculo se apoya en {drivers_phrase}.",
        )

        risk_explanation = (
            f"Con un precio de venta de {price_str}, costo de {cost_str} y recupero de {salvage_str}, "
            f"dejar de vender una unidad cuesta {cu_str} frente a {co_str} por unidad sobrante; por eso "
            f"buscamos una protección contra agotamiento del {service_pct:.1f}% "
            f"({stockout_pct:.1f}% probabilidad de quiebre, ventas centrales estimadas de {central_sales} uds)."
        )

        operational_tip = (
            "Si notas mayor afluencia por clima o eventos del barrio antes del mediodía, evalúa una segunda "
            "hornada corta; recuerda que el sistema aprende de ventas registradas (en días en que se agota el stock "
            "pudo existir demanda adicional no capturada)."
        )

        return CopilotNarrative(
            headline=headline,
            action_steps=action_steps,
            risk_explanation=risk_explanation,
            operational_tip=operational_tip,
            source="deterministic_fallback",
            model_id=self.MODEL_ID,
        )

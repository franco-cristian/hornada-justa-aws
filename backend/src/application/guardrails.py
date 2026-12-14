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
    r"(?:hornear|producir|preparar|recomiendo|recomendamos|cantidad\s+óptima(?:\s+de)?)"
    r"\s+(\d+)\b",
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
    """Validates Bedrock JSON structure and ensures the recommended quantity is never altered."""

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
        )
        return narrative

    @staticmethod
    def validate_narrative(narrative: CopilotNarrative, expected_quantity: int) -> None:
        """Verify that narrative mentions expected_quantity and does not contradict it."""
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

        directive_targets = [
            int(match.group(1))
            for match in _PRODUCTION_DIRECTIVE_RE.finditer(narrative.headline + " " + " ".join(narrative.action_steps))
        ]
        if any(val != expected_quantity for val in directive_targets):
            raise GuardrailViolationError(
                f"LLM narrative contradicted recommended_quantity={expected_quantity} "
                f"with directive values {directive_targets}."
            )


class DeterministicCopilotNarrator:
    """Pure Python fallback narrator using verified domain numbers in professional Spanish."""

    MODEL_ID: str = "deterministic-newsvendor-v1"

    def build_fallback(
        self,
        params: ProductionParameters,
        optimization: OptimizationResult,
        forecast: QuantileForecast,
        top_drivers: tuple[FeatureDriver, ...],
    ) -> CopilotNarrative:
        """Build an actionable Spanish explanation guaranteed 100% numerically faithful."""
        qty = optimization.recommended_quantity
        product_label = params.product_article.title()
        stockout_pct = optimization.stockout_probability_pct
        service_pct = round(100.0 - stockout_pct, 1)
        p10 = round(forecast.p10)
        p50 = round(forecast.p50)
        p90 = round(forecast.p90)
        waste_red = optimization.estimated_waste_reduction_units

        driver_names = [
            _FEATURE_LABELS_ES.get(driver.feature, driver.feature)
            for driver in top_drivers[:2]
        ]
        drivers_phrase = " y ".join(driver_names) if driver_names else "la demanda reciente"

        headline = (
            f"Hornea {qty} unidades de {product_label} para el {params.target_date}, "
            f"logrando un beneficio esperado de {optimization.expected_profit_at_p50:.2f} € en el escenario mediano."
        )

        if waste_red >= 0.0:
            waste_step = (
                f"Comparado con repetir la semana pasada ({optimization.baseline_naive_quantity} uds), "
                f"esta meta reduce la merma esperada en {waste_red:.1f} unidades."
            )
        else:
            waste_step = (
                f"Aumenta ligeramente frente al método tradicional ({optimization.baseline_naive_quantity} uds) "
                f"para capturar ventas con margen unitario de {optimization.expected_underage_cost_unit:.2f} €."
            )

        action_steps = (
            f"Programa una hornada base de {qty} unidades de {product_label} (rango probable P10–P90: {p10} a {p90} uds).",
            waste_step,
            f"Monitorea el ritmo de salida a media mañana considerando que el pronóstico se apoya en {drivers_phrase}.",
        )

        risk_explanation = (
            f"Con un precio de {params.unit_price:.2f} €, costo de {params.unit_cost:.2f} € y recupero de "
            f"{params.salvage_value:.2f} €, perder una venta cuesta {optimization.expected_underage_cost_unit:.2f} € "
            f"frente a {optimization.expected_overage_cost_unit:.2f} € por unidad sobrante; por eso apuntamos al "
            f"percentil {optimization.effective_quantile:.0%} ({service_pct:.1f}% nivel de servicio y "
            f"{stockout_pct:.1f}% riesgo de quiebre, mediana esperada P50 = {p50} uds)."
        )

        operational_tip = (
            "Si notas demanda extraordinaria por clima o evento local antes del mediodía, evalúa una segunda "
            "hornada corta; recuerda que el modelo aprende de ventas observadas (demanda censurada en días con quiebre)."
        )

        return CopilotNarrative(
            headline=headline,
            action_steps=action_steps,
            risk_explanation=risk_explanation,
            operational_tip=operational_tip,
            source="deterministic_fallback",
            model_id=self.MODEL_ID,
        )

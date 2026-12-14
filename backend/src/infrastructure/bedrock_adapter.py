"""Amazon Bedrock Converse API adapter with numerical guardrails, Circuit Breaker & fallback."""

from __future__ import annotations

import json
import time
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from backend.src.application.guardrails import (
    DeterministicCopilotNarrator,
    GuardrailViolationError,
    NumericalFidelityValidator,
)
from backend.src.domain.entities import (
    CopilotNarrative,
    FeatureDriver,
    OptimizationResult,
    ProductionParameters,
    QuantileForecast,
)

SYSTEM_PROMPT = """Eres el copiloto operativo de "Hornada Justa", experto en planificación diaria de panaderías artesanales.
REGLAS INVIOLABLES:
1. NUNCA recalcules, redondees ni modifiques la cantidad óptima recomendada ni las cifras financieras recibidas.
2. Responde ÚNICAMENTE con un objeto JSON válido (sin texto adicional fuera del JSON) en español profesional.
3. Estructura exacta requerida:
{
  "headline": "Una sola frase ejecutiva indicando exactamente la cantidad recomendada a hornear y el motivo principal.",
  "action_steps": [
    "Acción concreta 1 mencionando la cantidad exacta.",
    "Acción concreta 2 sobre control de merma o comparación vs método tradicional.",
    "Acción concreta 3 sobre monitoreo operativo durante la jornada."
  ],
  "risk_explanation": "Explicación clara del equilibrio entre riesgo de quiebre de stock y riesgo de merma usando los costos unitarios dados.",
  "operational_tip": "Advertencia operativa breve (incluyendo cautela por clima/eventos o demanda censurada)."
}"""


def _build_user_prompt(
    params: ProductionParameters,
    optimization: OptimizationResult,
    forecast: QuantileForecast,
    top_drivers: tuple[FeatureDriver, ...],
) -> str:
    """Build structured JSON context with precomputed deterministic domain metrics."""
    payload = {
        "producto": params.product_article,
        "fecha_objetivo": params.target_date,
        "estrategia": optimization.strategy,
        "cantidad_optima_recomendada": optimization.recommended_quantity,
        "precio_unitario_eur": params.unit_price,
        "costo_unitario_eur": params.unit_cost,
        "valor_recupero_eur": params.salvage_value,
        "costo_faltante_cu_eur": optimization.expected_underage_cost_unit,
        "costo_sobrante_co_eur": optimization.expected_overage_cost_unit,
        "razon_critica_q_star": optimization.critical_fractile,
        "cuantil_efectivo": optimization.effective_quantile,
        "probabilidad_quiebre_pct": optimization.stockout_probability_pct,
        "beneficio_esperado_p50_eur": optimization.expected_profit_at_p50,
        "baseline_semana_anterior_uds": optimization.baseline_naive_quantity,
        "reduccion_merma_estimada_uds": optimization.estimated_waste_reduction_units,
        "cuantiles_demanda": forecast.as_dict(),
        "variables_mas_influyentes": [
            {"feature": d.feature, "importance": d.importance, "value": d.value}
            for d in top_drivers
        ],
    }
    return (
        "Genera la explicación ejecutiva en JSON usando EXCLUSIVAMENTE estas cifras verificadas "
        f"(debes mencionar la cantidad exacta {optimization.recommended_quantity}):\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )


class CircuitBreakerState:
    """Simple in-memory Circuit Breaker shared across warm Lambda invocations."""

    def __init__(self, failure_threshold: int = 3, recovery_timeout_s: float = 60.0) -> None:
        self._failure_threshold = failure_threshold
        self._recovery_timeout_s = recovery_timeout_s
        self._consecutive_failures = 0
        self._open_until_monotonic = 0.0

    def allow_request(self) -> bool:
        if self._consecutive_failures < self._failure_threshold:
            return True
        return time.monotonic() >= self._open_until_monotonic

    def record_success(self) -> None:
        self._consecutive_failures = 0
        self._open_until_monotonic = 0.0

    def record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self._failure_threshold:
            self._open_until_monotonic = time.monotonic() + self._recovery_timeout_s


class BedrockConverseAdapter:
    """Invokes Amazon Bedrock Converse API in us-east-2 with fallback model & deterministic backup."""

    def __init__(
        self,
        model_id: str = "zai.glm-4.7-flash",
        fallback_model_id: str = "deepseek.v3.2",
        region_name: str = "us-east-2",
        timeout_s: int = 10,
        max_tokens: int = 600,
        temperature: float = 0.1,
        bedrock_client: Any | None = None,
        circuit_breaker: CircuitBreakerState | None = None,
    ) -> None:
        self._model_id = model_id
        self._fallback_model_id = fallback_model_id
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._client = bedrock_client or boto3.client(
            "bedrock-runtime",
            region_name=region_name,
            config=Config(
                connect_timeout=3,
                read_timeout=timeout_s,
                retries={"max_attempts": 1, "mode": "standard"},
            ),
        )
        self._circuit = circuit_breaker or CircuitBreakerState()
        self._fallback_narrator = DeterministicCopilotNarrator()

    def generate_narrative(
        self,
        params: ProductionParameters,
        optimization: OptimizationResult,
        forecast: QuantileForecast,
        top_drivers: tuple[FeatureDriver, ...],
    ) -> tuple[CopilotNarrative, float]:
        """Call Bedrock Converse with numerical fidelity check; never raises on Bedrock failure."""
        start_ns = time.perf_counter_ns()
        if not self._circuit.allow_request():
            elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 3)
            return (
                self._fallback_narrator.build_fallback(params, optimization, forecast, top_drivers),
                elapsed_ms,
            )

        user_prompt = _build_user_prompt(params, optimization, forecast, top_drivers)
        candidate_models = [self._model_id]
        if self._fallback_model_id and self._fallback_model_id != self._model_id:
            candidate_models.append(self._fallback_model_id)

        for model in candidate_models:
            try:
                response = self._client.converse(
                    modelId=model,
                    system=[{"text": SYSTEM_PROMPT}],
                    messages=[{"role": "user", "content": [{"text": user_prompt}]}],
                    inferenceConfig={
                        "maxTokens": self._max_tokens,
                        "temperature": self._temperature,
                    },
                )
                raw_text = self._extract_converse_text(response)
                narrative = NumericalFidelityValidator.extract_and_validate(
                    raw_text=raw_text,
                    optimization=optimization,
                    model_id=model,
                )
                self._circuit.record_success()
                elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 3)
                return narrative, elapsed_ms
            except (ClientError, BotoCoreError, GuardrailViolationError, KeyError, ValueError):
                continue

        self._circuit.record_failure()
        elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 3)
        return (
            self._fallback_narrator.build_fallback(params, optimization, forecast, top_drivers),
            elapsed_ms,
        )

    @staticmethod
    def _extract_converse_text(response: dict[str, Any]) -> str:
        """Extract assistant text from Bedrock Converse API response structure."""
        content_blocks = response["output"]["message"]["content"]
        text_parts = [str(block["text"]) for block in content_blocks if "text" in block]
        combined = "\n".join(text_parts).strip()
        if not combined:
            raise ValueError("Bedrock Converse returned empty text content.")
        return combined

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
    describe_waste_delta,
    format_display_amount,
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
2. Expresa todos los montos monetarios en la moneda indicada en `moneda_visualizacion` usando exactamente los importes formateados provistos en el contexto.
3. PROHIBIDO usar jerga estadística o académica: NO escribas "cuantil", "P10", "P50", "P90", "demanda censurada", "fractil crítico" ni "estrategia newsvendor". Habla de "rango probable de ventas", "protección contra agotamiento" y "ventas registradas".
4. Coherencia estricta con `modo_comparativo`:
   - Si `modo_comparativo == "REDUCE_MERMA"`, di siempre "reduce la merma estimada en `magnitud_cambio_uds` unidades", NUNCA digas "reduce la producción en X unidades" (ya que `magnitud_cambio_uds` es reducción de merma esperada, no diferencia de hornada), y está PROHIBIDO mencionar "cobertura adicional".
   - Si `modo_comparativo == "AUMENTA_COBERTURA"`, explica que se suman `magnitud_cambio_uds` unidades de cobertura adicional para evitar quiebres de stock y está PROHIBIDO mencionar "reducir la merma".
   - Si `modo_comparativo == "NEUTRO"`, indica que mantiene el mismo balance de unidades que la semana pasada.
   - NUNCA redactes "reducir la merma en -X".
5. Usa español neutro en imperativo directo ("Hornea", "Compara", "Revisa").
6. Responde ÚNICAMENTE con un objeto JSON válido (sin texto adicional fuera del JSON):
{
  "headline": "Una sola frase ejecutiva indicando exactamente la cantidad recomendada a hornear y el motivo principal.",
  "action_steps": [
    "Acción concreta 1 mencionando la cantidad exacta y el rango probable de ventas.",
    "Acción concreta 2 coherente con modo_comparativo y magnitud_cambio_uds frente a la semana pasada.",
    "Acción concreta 3 sobre seguimiento operativo durante la jornada."
  ],
  "risk_explanation": "Explicación clara y llana de protección contra agotamiento vs. pérdida por sobrante usando los montos unitarios dados.",
  "operational_tip": "Advertencia operativa breve sobre clima/eventos del barrio y ventas registradas."
}"""


def _build_user_prompt(
    params: ProductionParameters,
    optimization: OptimizationResult,
    forecast: QuantileForecast,
    top_drivers: tuple[FeatureDriver, ...],
    display_currency: str = "EUR",
    fx_rate: float = 1.0,
) -> str:
    """Build structured JSON context with precomputed deterministic domain metrics."""
    currency = display_currency.strip().upper() or "EUR"
    waste_delta = optimization.estimated_waste_reduction_units
    if waste_delta > 0.0:
        comparative_mode = "REDUCE_MERMA"
    elif waste_delta < 0.0:
        comparative_mode = "AUMENTA_COBERTURA"
    else:
        comparative_mode = "NEUTRO"

    payload = {
        "producto": params.product_article,
        "fecha_objetivo": params.target_date,
        "moneda_visualizacion": currency,
        "cantidad_optima_recomendada": optimization.recommended_quantity,
        "precio_venta": format_display_amount(params.unit_price, currency, fx_rate),
        "costo_unitario": format_display_amount(params.unit_cost, currency, fx_rate),
        "valor_recupero": format_display_amount(params.salvage_value, currency, fx_rate),
        "ganancia_perdida_por_faltante": format_display_amount(
            optimization.expected_underage_cost_unit, currency, fx_rate
        ),
        "perdida_por_sobrante": format_display_amount(
            optimization.expected_overage_cost_unit, currency, fx_rate
        ),
        "proteccion_contra_agotamiento_pct": round(optimization.effective_quantile * 100.0, 1),
        "probabilidad_quiebre_pct": optimization.stockout_probability_pct,
        "beneficio_esperado_central": format_display_amount(
            optimization.expected_profit_at_p50, currency, fx_rate
        ),
        "baseline_semana_anterior_uds": optimization.baseline_naive_quantity,
        "diferencia_produccion_vs_tradicional_uds": (
            optimization.recommended_quantity - optimization.baseline_naive_quantity
        ),
        "modo_comparativo": comparative_mode,
        "magnitud_cambio_uds": abs(round(waste_delta, 1)),
        "comparativa_vs_tradicional": describe_waste_delta(
            waste_delta,
            optimization.baseline_naive_quantity,
        ),
        "rango_probable_ventas": {
            "escenario_bajo_uds": round(forecast.p10),
            "escenario_central_uds": round(forecast.p50),
            "escenario_alto_uds": round(forecast.p90),
        },
        "factores_principales": [
            {"factor": d.feature, "peso": round(d.importance, 3), "valor": round(d.value, 1)}
            for d in top_drivers
        ],
    }
    return (
        f"Genera la explicación ejecutiva en JSON en moneda {currency} usando EXCLUSIVAMENTE estas cifras "
        f"verificadas (debes mencionar la cantidad exacta {optimization.recommended_quantity} y respetar "
        f"modo_comparativo={comparative_mode}):\n"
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
        display_currency: str = "EUR",
        fx_rate: float = 1.0,
    ) -> tuple[CopilotNarrative, float]:
        """Call Bedrock Converse with numerical fidelity check; never raises on Bedrock failure."""
        start_ns = time.perf_counter_ns()
        if not self._circuit.allow_request():
            elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 3)
            return (
                self._fallback_narrator.build_fallback(
                    params, optimization, forecast, top_drivers, display_currency, fx_rate
                ),
                elapsed_ms,
            )

        user_prompt = _build_user_prompt(
            params, optimization, forecast, top_drivers, display_currency, fx_rate
        )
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
            self._fallback_narrator.build_fallback(
                params, optimization, forecast, top_drivers, display_currency, fx_rate
            ),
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

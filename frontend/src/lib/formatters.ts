import { DecisionResponse } from "@/lib/api/schemas";

const eurFormatter = new Intl.NumberFormat("es-ES", {
  style: "currency",
  currency: "EUR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const numberFormatter = new Intl.NumberFormat("es-ES", {
  maximumFractionDigits: 1,
});

const integerFormatter = new Intl.NumberFormat("es-ES", {
  maximumFractionDigits: 0,
});

export function formatEur(value: number): string {
  return eurFormatter.format(value);
}

export function formatUnits(value: number): string {
  return numberFormatter.format(value);
}

export function formatInt(value: number): string {
  return integerFormatter.format(value);
}

export function formatPercent(value: number, decimals = 1): string {
  return `${value.toFixed(decimals).replace(".", ",")} %`;
}

export function formatShortDate(isoDate: string): string {
  const parts = isoDate.split("T")[0]?.split("-");
  if (!parts || parts.length !== 3) {
    return isoDate;
  }
  const [year, month, day] = parts;
  return `${day}/${month}/${year}`;
}

export function formatDateTimeEs(isoDateTime: string): string {
  const date = new Date(isoDateTime);
  if (Number.isNaN(date.getTime())) {
    return isoDateTime;
  }
  return new Intl.DateTimeFormat("es-ES", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function humanizeFeatureName(feature: string): string {
  const labels: Record<string, string> = {
    lag_1: "Venta del día anterior",
    lag_7: "Mismo día semana pasada",
    lag_14: "Mismo día hace 2 semanas",
    rolling_mean_7: "Promedio últimos 7 días",
    rolling_std_7: "Variabilidad últimos 7 días",
    rolling_mean_28: "Tendencia últimos 28 días",
    rolling_max_7: "Pico máximo últimos 7 días",
    day_of_week: "Día de la semana",
    is_weekend: "Efecto fin de semana",
    day_of_month: "Día del mes",
    month: "Mes del año",
    sin_dow: "Ciclo semanal (seno)",
    cos_dow: "Ciclo semanal (coseno)",
    sin_month: "Estacionalidad anual (seno)",
    cos_month: "Estacionalidad anual (coseno)",
    product_id: "Perfil del producto",
  };
  return labels[feature] ?? feature;
}

export interface BakingOrderExportOverrides {
  isSimulated?: boolean;
  recommendedQuantity?: number;
  unitPriceEur?: number;
  unitCostEur?: number;
  salvageValueEur?: number;
  strategy?: "newsvendor_optimal" | "waste_guard";
  criticalFractile?: number;
  effectiveQuantile?: number;
  stockoutProbabilityPct?: number;
  expectedProfitAtP50Eur?: number;
}

export function buildBakingOrderMarkdown(
  decision: DecisionResponse,
  formatAmount: (amountEur: number) => string = formatEur,
  overrides?: BakingOrderExportOverrides
): string {
  const isSimulated = Boolean(overrides?.isSimulated);
  const strategy = overrides?.strategy ?? decision.strategy;
  const recommendedQty = overrides?.recommendedQuantity ?? decision.recommended_quantity;
  const unitPrice = overrides?.unitPriceEur ?? decision.unit_price;
  const unitCost = overrides?.unitCostEur ?? decision.unit_cost;
  const salvageValue = overrides?.salvageValueEur ?? decision.salvage_value;
  const criticalFractile = overrides?.criticalFractile ?? decision.critical_fractile;
  const effectiveQuantile = overrides?.effectiveQuantile ?? decision.effective_quantile;
  const stockoutPct = overrides?.stockoutProbabilityPct ?? decision.stockout_probability_pct;
  const profitAtP50 = overrides?.expectedProfitAtP50Eur ?? decision.expected_profit_at_p50;

  const strategyLabel =
    strategy === "newsvendor_optimal"
      ? "Newsvendor Óptimo (máximo beneficio esperado)"
      : "Guardián de Merma (tope conservador q <= 0,65)";

  const steps = decision.narrative
    ? decision.narrative.action_steps.map((step, i) => `${i + 1}. ${step}`).join("\n")
    : "1. Hornear la cantidad óptima calculada por el dominio determinista.";

  const deltaVsNaive = recommendedQty - decision.baseline_naive_quantity;
  const deltaText =
    deltaVsNaive < 0
      ? `-${Math.abs(deltaVsNaive)} uds vs. semana pasada`
      : `+${deltaVsNaive} uds vs. semana pasada`;

  const lines = [
    `# Orden de Horneado — ${decision.product_article}`,
    "",
    `- **Estado del plan:** ${isSimulated ? "Simulación What-If activa (valores vigentes de simulación)" : "Decisión guardada"}`,
    `- **Fecha objetivo:** ${decision.target_date}`,
    `- **ID de decisión base:** \`${decision.decision_id}\``,
    `- **Estrategia:** ${strategyLabel}`,
    `- **Cantidad recomendada a hornear:** **${recommendedQty} unidades**`,
    `- **Referencia tradicional (semana pasada):** ${decision.baseline_naive_quantity} unidades`,
    `- **Diferencia vs. semana pasada:** ${deltaText}`,
    "",
    "## Parámetros Económicos y Riesgo",
    "",
    `- Precio de venta unitario: ${formatAmount(unitPrice)}`,
    `- Costo por unidad: ${formatAmount(unitCost)}`,
    `- Valor de recupero por sobrante: ${formatAmount(salvageValue)}`,
    `- Razón crítica (q*): ${(criticalFractile * 100).toFixed(1)} % (cuantil efectivo ${(effectiveQuantile * 100).toFixed(1)} %)`,
    `- Probabilidad estimada de agotamiento: ${stockoutPct.toFixed(1)} %`,
    `- Beneficio esperado en escenario mediano (P50): ${formatAmount(profitAtP50)}`,
    "",
    "## Distribución de Demanda SageMaker (P10–P90)",
    "",
    `| P10 | P20 | P30 | P40 | P50 | P60 | P70 | P80 | P90 |`,
    `| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |`,
    `| ${decision.quantiles.p10.toFixed(0)} | ${decision.quantiles.p20.toFixed(0)} | ${decision.quantiles.p30.toFixed(0)} | ${decision.quantiles.p40.toFixed(0)} | ${decision.quantiles.p50.toFixed(0)} | ${decision.quantiles.p60.toFixed(0)} | ${decision.quantiles.p70.toFixed(0)} | ${decision.quantiles.p80.toFixed(0)} | ${decision.quantiles.p90.toFixed(0)} |`,
    "",
    "## Plan del Copiloto",
    "",
    isSimulated
      ? `> **Nota:** Esta guía narrativa corresponde al cálculo previo (${decision.recommended_quantity} uds). Actualiza la guía con IA si deseas regenerar el texto para ${recommendedQty} uds.`
      : "",
    decision.narrative ? `**${decision.narrative.headline}**` : "",
    "",
    steps,
    "",
    decision.narrative ? `> **Balance riesgo/merma:** ${decision.narrative.risk_explanation}` : "",
    decision.narrative ? `> **Tip operativo:** ${decision.narrative.operational_tip}` : "",
    "",
    `---`,
    `_Generado por Hornada Justa (BakeOps AI) · Correlation ID: ${decision.telemetry.correlation_id}_`,
  ];

  return lines.join("\n");
}

export function triggerTextDownload(filename: string, content: string, mimeType: string): void {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

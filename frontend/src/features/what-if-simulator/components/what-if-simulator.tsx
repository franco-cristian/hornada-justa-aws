"use client";

import * as React from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SlidersHorizontal, Zap } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useCurrency } from "@/context/currency-context";
import { SimulateResponse } from "@/lib/api/schemas";
import { formatInt, formatPercent } from "@/lib/formatters";

interface WhatIfSimulatorProps {
  simulation: SimulateResponse | null;
  baselineNaiveQuantity: number;
  isSimulating: boolean;
  error: string | null;
}

interface CurveChartDatum {
  label: string;
  quantity: number;
  expectedProfitDisplay: number;
  expectedProfitEur: number;
  wasteUnits: number;
  stockoutPct: number;
}

export function WhatIfSimulator({
  simulation,
  baselineNaiveQuantity,
  isSimulating,
  error,
}: WhatIfSimulatorProps): React.JSX.Element {
  const { config, toDisplay, formatEurValue } = useCurrency();

  if (!simulation) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <SlidersHorizontal className="h-4 w-4 text-bakery-amber" aria-hidden="true" />
            Simulador What-If en Tiempo Real
          </CardTitle>
          <CardDescription>
            Calcula una hornada primero para simular variaciones de precio, costo, recupero o estrategia al instante.
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  const chartData: CurveChartDatum[] = simulation.sensitivity_curve.map((pt) => ({
    label: `P${Math.round(pt.quantile * 100)}`,
    quantity: pt.quantity,
    expectedProfitDisplay: toDisplay(pt.expected_profit),
    expectedProfitEur: pt.expected_profit,
    wasteUnits: pt.expected_waste_units,
    stockoutPct: pt.stockout_probability_pct,
  }));

  const optimalLabel =
    chartData.reduce<CurveChartDatum | null>((best, item) => {
      if (!best) return item;
      const itemDiff = Math.abs(item.quantity - simulation.recommended_quantity);
      const bestDiff = Math.abs(best.quantity - simulation.recommended_quantity);
      return itemDiff < bestDiff ? item : best;
    }, null)?.label ?? "P50";

  const naiveLabel =
    chartData.reduce<CurveChartDatum | null>((best, item) => {
      if (!best) return item;
      const itemDiff = Math.abs(item.quantity - baselineNaiveQuantity);
      const bestDiff = Math.abs(best.quantity - baselineNaiveQuantity);
      return itemDiff < bestDiff ? item : best;
    }, null)?.label;

  return (
    <Card>
      <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2">
            <SlidersHorizontal className="h-4 w-4 text-bakery-amber" aria-hidden="true" />
            Simulador What-If (Recálculo Determinista Instantáneo)
          </CardTitle>
          <CardDescription>
            Ajusta los precios o la estrategia a la izquierda para simular la cantidad óptima sin volver a consultar la IA generativa.
          </CardDescription>
        </div>
        <Badge variant={isSimulating ? "amber" : "emerald"}>
          <Zap className="h-3 w-3" aria-hidden="true" />
          {isSimulating ? "Simulando..." : "Recálculo instantáneo"}
        </Badge>
      </CardHeader>

      <CardContent className="space-y-4">
        {error ? (
          <p className="rounded-xl border border-[#FECDD3] bg-[#FFF1F2] px-3 py-2 text-xs font-medium text-[#881337]">
            {error}
          </p>
        ) : null}

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-xl border border-bakery-border bg-[#FAF8F5] p-3">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-bakery-muted">
              Óptimo Simulado
            </p>
            <p className="mt-1 font-mono text-lg font-bold text-bakery-ink">
              {formatInt(simulation.recommended_quantity)} uds
            </p>
          </div>
          <div className="rounded-xl border border-bakery-border bg-[#FAF8F5] p-3">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-bakery-muted">
              Percentil Crítico q*
            </p>
            <p className="mt-1 font-mono text-lg font-bold text-bakery-amber">
              {formatPercent(simulation.critical_fractile * 100)}
            </p>
          </div>
          <div className="rounded-xl border border-bakery-border bg-[#FAF8F5] p-3">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-bakery-muted">
              Cuantil Aplicado
            </p>
            <p className="mt-1 font-mono text-lg font-bold text-bakery-ink">
              {formatPercent(simulation.effective_quantile * 100)}
            </p>
          </div>
          <div className="rounded-xl border border-bakery-border bg-[#FAF8F5] p-3">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-bakery-muted">
              Beneficio Mediano (P50)
            </p>
            <p className="mt-1 font-mono text-lg font-bold text-bakery-emerald">
              {formatEurValue(simulation.expected_profit_at_p50)}
            </p>
          </div>
        </div>

        <div className="h-[280px] w-full">
          <ResponsiveContainer width="100%" height="100%" minWidth={0} debounce={50}>
            <ComposedChart data={chartData} margin={{ top: 16, right: 16, left: 4, bottom: 8 }}>
              <CartesianGrid stroke="#E7E2D8" strokeDasharray="3 3" />
              <XAxis
                dataKey="label"
                tick={{ fill: "#57534E", fontSize: 12 }}
                axisLine={{ stroke: "#D6CFC2" }}
              />
              <YAxis
                yAxisId="left"
                tick={{ fill: "#57534E", fontSize: 11 }}
                axisLine={{ stroke: "#D6CFC2" }}
                label={{
                  value: "Unidades",
                  angle: -90,
                  position: "insideLeft",
                  fill: "#57534E",
                  fontSize: 11,
                }}
              />
              <YAxis
                yAxisId="right"
                orientation="right"
                tick={{ fill: "#047857", fontSize: 11 }}
                axisLine={{ stroke: "#A7F3D0" }}
                label={{
                  value: `Ganancia Esperada (${config.symbol})`,
                  angle: 90,
                  position: "insideRight",
                  fill: "#047857",
                  fontSize: 11,
                }}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#FFFFFF",
                  borderColor: "#E7E2D8",
                  borderRadius: "12px",
                  fontSize: "12px",
                }}
                formatter={(
                  value: number | string,
                  name: string,
                  entry: { payload?: CurveChartDatum }
                ) => {
                  const num = typeof value === "number" ? value : Number(value);
                  if (name === "expectedProfitDisplay") {
                    const eurVal = entry.payload?.expectedProfitEur ?? num;
                    return [formatEurValue(eurVal), "Ganancia esperada"];
                  }
                  if (name === "quantity") {
                    return [`${formatInt(num)} uds`, "Demanda por cuantil"];
                  }
                  return [String(value), name];
                }}
                labelFormatter={(label) => `Cuantil ${label}`}
              />
              <Bar
                yAxisId="left"
                dataKey="quantity"
                name="quantity"
                fill="#FDE68A"
                stroke="#D97706"
                radius={[6, 6, 0, 0]}
                barSize={26}
                isAnimationActive={false}
              />
              <Line
                yAxisId="right"
                type="monotone"
                dataKey="expectedProfitDisplay"
                name="expectedProfitDisplay"
                stroke="#047857"
                strokeWidth={3}
                dot={{ r: 4, fill: "#047857" }}
                activeDot={{ r: 6 }}
                isAnimationActive={false}
              />
              <ReferenceLine
                yAxisId="left"
                x={optimalLabel}
                stroke="#B45309"
                strokeWidth={2}
                strokeDasharray="4 4"
                label={{
                  value: `Óptimo Q* (${simulation.recommended_quantity})`,
                  position: "top",
                  fill: "#92400E",
                  fontSize: 11,
                  fontWeight: 700,
                }}
              />
              {naiveLabel && naiveLabel !== optimalLabel ? (
                <ReferenceLine
                  yAxisId="left"
                  x={naiveLabel}
                  stroke="#BE123C"
                  strokeWidth={1.5}
                  strokeDasharray="2 3"
                  label={{
                    value: `Naive (${baselineNaiveQuantity})`,
                    position: "insideTopLeft",
                    fill: "#BE123C",
                    fontSize: 10,
                    fontWeight: 600,
                  }}
                />
              ) : null}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </CardContent>
    </Card>
  );
}

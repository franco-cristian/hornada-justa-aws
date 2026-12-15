"use client";

import * as React from "react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Award, BarChart3, CalendarRange, TrendingDown, TrendingUp } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrency } from "@/context/currency-context";
import { apiClient } from "@/lib/api/client";
import { BacktestReportResponse } from "@/lib/api/schemas";
import { formatInt, formatPercent, formatShortDate } from "@/lib/formatters";

type ComparisonMetric = "profit" | "waste";

interface ComparisonChartDatum {
  name: string;
  baselineDisplay: number;
  hornadaDisplay: number;
  baselineEur: number;
  hornadaEur: number;
}

interface TimeSeriesPoint {
  dateLabel: string;
  actual: number;
  naiveQty: number;
  optimalQty: number;
  p10: number;
  bandHeight: number;
  p90: number;
}

export function BacktestAnalytics(): React.JSX.Element {
  const { toDisplay, formatEurValue } = useCurrency();

  const [report, setReport] = React.useState<BacktestReportResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [metricMode, setMetricMode] = React.useState<ComparisonMetric>("profit");
  const [selectedProductId, setSelectedProductId] = React.useState<number>(0);

  const loadBacktest = React.useCallback((signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    apiClient
      .getBacktestReport(signal)
      .then((res) => {
        setReport(res);
        if (res.products[0]) {
          setSelectedProductId(res.products[0].product_id);
        }
      })
      .catch((err: unknown) => {
        if (signal?.aborted) return;
        setError(
          err instanceof Error
            ? err.message
            : "No se pudo cargar el reporte de backtest."
        );
      })
      .finally(() => {
        if (!signal?.aborted) {
          setLoading(false);
        }
      });
  }, []);

  React.useEffect(() => {
    const controller = new AbortController();
    loadBacktest(controller.signal);
    return () => controller.abort();
  }, [loadBacktest]);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
        </div>
        <Skeleton className="h-80 w-full" />
      </div>
    );
  }

  if (error || !report) {
    return (
      <Alert variant="error" title="Error al cargar evidencia de backtest">
        <p>{error ?? "Reporte no disponible."}</p>
        <Button size="sm" variant="outline" className="mt-2" onClick={() => loadBacktest()}>
          Reintentar
        </Button>
      </Alert>
    );
  }

  const g = report.global_summary;
  const avgServiceLevelPct = (1 - g.hornada_stockout_rate) * 100;
  const baseServiceLevelPct = (1 - g.baseline_stockout_rate) * 100;

  const comparisonData: ComparisonChartDatum[] = report.products.map((prod) => ({
    name: prod.article.replace("TRADITIONAL ", "TRAD. "),
    baselineDisplay:
      metricMode === "profit"
        ? toDisplay(prod.baseline_net_profit_eur)
        : prod.baseline_waste_units,
    hornadaDisplay:
      metricMode === "profit"
        ? toDisplay(prod.hornada_net_profit_eur)
        : prod.hornada_waste_units,
    baselineEur: prod.baseline_net_profit_eur,
    hornadaEur: prod.hornada_net_profit_eur,
  }));

  const selectedProduct =
    report.products.find((p) => p.product_id === selectedProductId) ?? report.products[0];

  const timeSeriesData: TimeSeriesPoint[] = (selectedProduct?.daily_series ?? []).map((pt) => ({
    dateLabel: formatShortDate(pt.date).slice(0, 5),
    actual: pt.actual,
    naiveQty: pt.naive_qty,
    optimalQty: pt.optimal_qty,
    p10: pt.p10,
    bandHeight: Math.max(0, pt.p90 - pt.p10),
    p90: pt.p90,
  }));

  return (
    <div className="space-y-6">
      {/* 4 HIGH-IMPACT KPI CARDS */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="border-bakery-emerald/40 bg-gradient-to-br from-white to-[#ECFDF5]">
          <CardContent className="p-5">
            <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-bakery-emerald">
              <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />
              Ganancia Incremental Real
            </p>
            <p className="mt-2 font-display text-2xl xl:text-[26px] font-bold tracking-tight tabular-nums text-bakery-ink">
              +{formatEurValue(g.incremental_profit_eur)}
            </p>
            <p className="mt-1 text-xs font-semibold text-bakery-emerald">
              +{formatPercent(g.incremental_profit_pct)} vs. repetir semana pasada
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-bakery-amber">
              <TrendingDown className="h-3.5 w-3.5" aria-hidden="true" />
              Reducción de Merma
            </p>
            <p className="mt-2 font-display text-2xl xl:text-[26px] font-bold tracking-tight tabular-nums text-bakery-ink">
              -{formatInt(g.waste_reduction_units)} uds
            </p>
            <p className="mt-1 text-xs font-semibold text-bakery-amber">
              {formatPercent(g.waste_reduction_pct)} menos pan desperdiciado
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-bakery-muted">
              <Award className="h-3.5 w-3.5 text-bakery-amber" aria-hidden="true" />
              Nivel de Servicio Promedio
            </p>
            <p className="mt-2 font-display text-2xl xl:text-[26px] font-bold tracking-tight tabular-nums text-bakery-ink">
              {formatPercent(avgServiceLevelPct)}
            </p>
            <p className="mt-1 text-xs text-bakery-muted">
              vs. {formatPercent(baseServiceLevelPct)} en regla tradicional
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-5">
            <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-bakery-muted">
              <CalendarRange className="h-3.5 w-3.5 text-bakery-amber" aria-hidden="true" />
              Horizonte Evaluado
            </p>
            <p className="mt-2 font-display text-2xl xl:text-[26px] font-bold tracking-tight tabular-nums text-bakery-ink">
              {report.test_horizon_days} días
            </p>
            <p className="mt-1 font-mono text-[11px] text-bakery-muted">
              {formatShortDate(report.test_start_date)} – {formatShortDate(report.test_end_date)} (sin leakage)
            </p>
          </CardContent>
        </Card>
      </div>

      {/* TOP-5 PRODUCT COMPARISON BAR CHART */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-bakery-amber" aria-hidden="true" />
              Comparativa Top 5 Productos: Hornada Justa vs. Repetir Semana Pasada
            </CardTitle>
            <CardDescription>
              Evaluación out-of-sample walk-forward sobre días reales de apertura en French Bakery Daily Sales.
            </CardDescription>
          </div>
          <div className="flex gap-1.5">
            <Button
              size="sm"
              variant={metricMode === "profit" ? "primary" : "outline"}
              onClick={() => setMetricMode("profit")}
            >
              Ganancia Neta
            </Button>
            <Button
              size="sm"
              variant={metricMode === "waste" ? "primary" : "outline"}
              onClick={() => setMetricMode("waste")}
            >
              Merma (unidades)
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          <div className="h-[310px] w-full">
            <ResponsiveContainer width="100%" height="100%" minWidth={0} debounce={50}>
              <BarChart data={comparisonData} margin={{ top: 12, right: 16, left: 8, bottom: 8 }}>
                <CartesianGrid stroke="#E7E2D8" strokeDasharray="3 3" />
                <XAxis dataKey="name" tick={{ fill: "#1C1917", fontSize: 11 }} />
                <YAxis tick={{ fill: "#57534E", fontSize: 11 }} />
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
                    entry: { payload?: ComparisonChartDatum }
                  ) => {
                    const num = typeof value === "number" ? value : Number(value);
                    const formatted =
                      metricMode === "profit"
                        ? formatEurValue(
                            name === "hornadaDisplay"
                              ? (entry.payload?.hornadaEur ?? num)
                              : (entry.payload?.baselineEur ?? num)
                          )
                        : `${formatInt(num)} uds`;
                    return [
                      formatted,
                      name === "hornadaDisplay"
                        ? "Hornada Justa (Newsvendor)"
                        : "Baseline Naive (t-7)",
                    ];
                  }}
                />
                <Legend
                  formatter={(val) =>
                    val === "hornadaDisplay"
                      ? "Hornada Justa (Newsvendor)"
                      : "Repetir semana pasada (t-7)"
                  }
                />
                <Bar
                  dataKey="baselineDisplay"
                  fill="#D6CFC2"
                  radius={[6, 6, 0, 0]}
                  isAnimationActive={false}
                />
                <Bar
                  dataKey="hornadaDisplay"
                  fill={metricMode === "profit" ? "#047857" : "#B45309"}
                  radius={[6, 6, 0, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      {/* DAILY 28-DAY UNCERTAINTY BAND + ACTUAL VS DECISIONS */}
      {selectedProduct ? (
        <Card>
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle>
                Serie Diaria (Últimos 28 Días de Test) — Banda P10–P90 vs. Venta Real
              </CardTitle>
              <CardDescription>
                Inspecciona cómo la recomendación Newsvendor navega la banda probabilística frente a la regla ingenua.
              </CardDescription>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {report.products.map((prod) => (
                <button
                  key={prod.product_id}
                  type="button"
                  onClick={() => setSelectedProductId(prod.product_id)}
                  className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                    prod.product_id === selectedProduct.product_id
                      ? "border-bakery-amber bg-[#FEF3C7] text-[#92400E]"
                      : "border-bakery-border bg-[#FAF8F5] text-bakery-muted hover:text-bakery-ink"
                  }`}
                >
                  {prod.article}
                </button>
              ))}
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Badge variant="emerald" className="font-mono">
                Ganancia incremental: {selectedProduct.incremental_profit_eur >= 0 ? "+" : ""}
                {formatEurValue(selectedProduct.incremental_profit_eur)}
              </Badge>
              <Badge variant="amber" className="font-mono">
                Reducción merma: {formatPercent(selectedProduct.waste_reduction_pct)}
              </Badge>
              <Badge variant="outline" className="font-mono">
                MAE P50: {selectedProduct.p50_mae.toFixed(1)} uds · Pinball:{" "}
                {selectedProduct.mean_pinball_loss.toFixed(2)}
              </Badge>
            </div>

            <div className="h-[310px] w-full">
              <ResponsiveContainer width="100%" height="100%" minWidth={0} debounce={50}>
                <ComposedChart data={timeSeriesData} margin={{ top: 10, right: 16, left: 4, bottom: 8 }}>
                  <CartesianGrid stroke="#E7E2D8" strokeDasharray="3 3" />
                  <XAxis dataKey="dateLabel" tick={{ fill: "#57534E", fontSize: 11 }} />
                  <YAxis tick={{ fill: "#57534E", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#FFFFFF",
                      borderColor: "#E7E2D8",
                      borderRadius: "12px",
                      fontSize: "12px",
                    }}
                  />
                  <Legend />
                  <Area
                    type="monotone"
                    dataKey="p10"
                    stackId="band"
                    stroke="none"
                    fill="transparent"
                    name="Piso P10"
                    legendType="none"
                    isAnimationActive={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="bandHeight"
                    stackId="band"
                    stroke="none"
                    fill="#FDE68A"
                    fillOpacity={0.55}
                    name="Banda Incertidumbre P10–P90"
                    isAnimationActive={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="actual"
                    stroke="#1C1917"
                    strokeWidth={2.5}
                    dot={{ r: 2.5 }}
                    name="Venta Real"
                    isAnimationActive={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="optimalQty"
                    stroke="#047857"
                    strokeWidth={2.5}
                    dot={false}
                    name="Hornada Justa (Q*)"
                    isAnimationActive={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="naiveQty"
                    stroke="#BE123C"
                    strokeWidth={1.5}
                    strokeDasharray="4 4"
                    dot={false}
                    name="Baseline Naive (t-7)"
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* CENSORED DEMAND RIGOR CALLOUT */}
      <Alert variant="warning" title="Nota Metodológica de Rigor Científico: Demanda Censurada">
        <p>{report.methodology_limitations.censored_demand}</p>
      </Alert>
    </div>
  );
}

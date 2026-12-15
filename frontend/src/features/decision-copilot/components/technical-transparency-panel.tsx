"use client";

import * as React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChevronDown, ChevronUp, Cpu, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { useCurrency } from "@/context/currency-context";
import { DecisionResponse, SimulateResponse } from "@/lib/api/schemas";
import { formatPercent, humanizeFeatureName } from "@/lib/formatters";

interface TechnicalTransparencyPanelProps {
  decision: DecisionResponse | null;
  simulation: SimulateResponse | null;
  expandSignal?: number;
}

export function TechnicalTransparencyPanel({
  decision,
  simulation,
  expandSignal = 0,
}: TechnicalTransparencyPanelProps): React.JSX.Element {
  const [open, setOpen] = React.useState(false);
  const containerRef = React.useRef<HTMLDivElement | null>(null);
  const { formatEurValue } = useCurrency();

  React.useEffect(() => {
    if (expandSignal > 0) {
      setOpen(true);
      setTimeout(() => {
        containerRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 60);
    }
  }, [expandSignal]);

  const effectiveQ = simulation?.effective_quantile ?? decision?.effective_quantile ?? 0;
  const criticalQ = simulation?.critical_fractile ?? decision?.critical_fractile ?? 0;
  const cu = simulation?.expected_underage_cost_unit ?? decision?.expected_underage_cost_unit ?? 0;
  const co = simulation?.expected_overage_cost_unit ?? decision?.expected_overage_cost_unit ?? 0;

  const quantileEntries = decision
    ? [
        { key: "P10", value: decision.quantiles.p10 },
        { key: "P20", value: decision.quantiles.p20 },
        { key: "P30", value: decision.quantiles.p30 },
        { key: "P40", value: decision.quantiles.p40 },
        { key: "P50", value: decision.quantiles.p50 },
        { key: "P60", value: decision.quantiles.p60 },
        { key: "P70", value: decision.quantiles.p70 },
        { key: "P80", value: decision.quantiles.p80 },
        { key: "P90", value: decision.quantiles.p90 },
      ]
    : [];

  const driverData = (decision?.top_drivers ?? []).map((driver) => ({
    label: humanizeFeatureName(driver.feature),
    importancePct: Number((driver.importance * 100).toFixed(1)),
    rawValue: driver.value,
  }));

  return (
    <div ref={containerRef} id="arquitectura-aws-panel">
      <Card className="overflow-hidden border-[#DDD5C7]">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((prev) => !prev)}
          className="flex w-full items-center justify-between gap-3 bg-[#F6F2EA] px-5 py-3.5 text-left transition-colors hover:bg-[#EFE9DC] cursor-pointer"
        >
          <div className="flex items-center gap-2.5">
            <Cpu className="h-4 w-4 text-bakery-amber" aria-hidden="true" />
            <div>
              <p className="text-sm font-bold text-bakery-ink">
                Transparencia Técnica & Arquitectura AWS
              </p>
              <p className="text-[11px] text-bakery-muted">
                Detalles del modelo probabilístico, fórmula Newsvendor y telemetría AWS
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {decision ? (
              <Badge variant="outline" className="hidden sm:inline-flex font-mono">
                {decision.telemetry.correlation_id}
              </Badge>
            ) : null}
            {open ? (
              <ChevronUp className="h-4 w-4 text-bakery-muted" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4 text-bakery-muted" aria-hidden="true" />
            )}
          </div>
        </button>

        {open ? (
          <CardContent className="space-y-5 border-t border-bakery-border bg-white pt-5">
            {/* 4-Step Architecture Flow */}
            <div>
              <p className="mb-2 text-xs font-bold uppercase tracking-wider text-bakery-muted">
                Flujo Inviolable en AWS us-east-2 (Ohio)
              </p>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
                {[
                  { step: "1. SageMaker Predice", detail: "Cuantiles P10–P90 (Serverless)" },
                  { step: "2. Dominio Calcula", detail: "Newsvendor puro en Python" },
                  { step: "3. Bedrock Explica", detail: "Converse JSON + Guardrail" },
                  { step: "4. DynamoDB Registra", detail: "Single-Table Audit Trail" },
                ].map((item) => (
                  <div
                    key={item.step}
                    className="rounded-xl border border-bakery-border bg-[#FAF8F5] px-3 py-2"
                  >
                    <p className="text-xs font-bold text-bakery-ink">{item.step}</p>
                    <p className="text-[11px] text-bakery-muted">{item.detail}</p>
                  </div>
                ))}
              </div>
            </div>

            {decision ? (
              <>
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="space-y-2 rounded-xl border border-bakery-border bg-[#FAF8F5] p-3.5">
                    <p className="flex items-center gap-1.5 text-xs font-bold text-bakery-ink">
                      <ShieldCheck className="h-3.5 w-3.5 text-bakery-emerald" aria-hidden="true" />
                      Fórmula Newsvendor (us-east-2 · Dominio Python)
                    </p>
                    <dl className="grid grid-cols-2 gap-y-1.5 text-xs">
                      <dt className="text-bakery-muted">Costo faltante (c_u = p - c):</dt>
                      <dd className="text-right font-mono font-semibold">{formatEurValue(cu)}</dd>
                      <dt className="text-bakery-muted">Costo sobrante (c_o = c - s):</dt>
                      <dd className="text-right font-mono font-semibold">{formatEurValue(co)}</dd>
                      <dt className="text-bakery-muted">Razón crítica q* = c_u/(c_u+c_o):</dt>
                      <dd className="text-right font-mono font-semibold text-bakery-amber">
                        {formatPercent(criticalQ * 100)}
                      </dd>
                      <dt className="text-bakery-muted">Cuantil aplicado (estrategia):</dt>
                      <dd className="text-right font-mono font-semibold">
                        {formatPercent(effectiveQ * 100)}
                      </dd>
                    </dl>
                  </div>

                  <div className="space-y-2 rounded-xl border border-bakery-border bg-[#FAF8F5] p-3.5">
                    <p className="text-xs font-bold text-bakery-ink">
                      Telemetría AWS (us-east-2)
                    </p>
                    <dl className="grid grid-cols-2 gap-y-1.5 text-xs">
                      <dt className="text-bakery-muted">SageMaker Serverless:</dt>
                      <dd className="text-right font-mono font-semibold">
                        {decision.telemetry.sagemaker_ms.toFixed(1)} ms
                      </dd>
                      <dt className="text-bakery-muted">Amazon Bedrock Converse:</dt>
                      <dd className="text-right font-mono font-semibold">
                        {decision.telemetry.bedrock_ms.toFixed(1)} ms
                      </dd>
                      <dt className="text-bakery-muted">Total End-to-End Lambda:</dt>
                      <dd className="text-right font-mono font-semibold">
                        {decision.telemetry.total_ms.toFixed(1)} ms
                      </dd>
                      <dt className="text-bakery-muted">Modelo / Fuente narrativa:</dt>
                      <dd className="text-right font-mono font-semibold">
                        {decision.narrative
                          ? `${decision.narrative.model_id} (${decision.narrative.source})`
                          : "Omitida"}
                      </dd>
                    </dl>
                  </div>
                </div>

                <div>
                  <p className="mb-2 text-xs font-bold uppercase tracking-wider text-bakery-muted">
                    Vector Completo de Cuantiles SageMaker (Unidades)
                  </p>
                  <div className="grid grid-cols-3 gap-2 sm:grid-cols-9">
                    {quantileEntries.map((entry) => (
                      <div
                        key={entry.key}
                        className="rounded-lg border border-bakery-border bg-[#FAF8F5] px-2 py-1.5 text-center"
                      >
                        <p className="font-mono text-[10px] font-semibold text-bakery-muted">
                          {entry.key}
                        </p>
                        <p className="font-mono text-xs font-bold text-bakery-ink">
                          {entry.value.toFixed(1)}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                {driverData.length > 0 ? (
                  <div>
                    <p className="mb-2 text-xs font-bold uppercase tracking-wider text-bakery-muted">
                      Variables Más Influyentes del Modelo (Importancia Global GBDT)
                    </p>
                    <div className="h-[160px] w-full">
                      <ResponsiveContainer width="100%" height="100%" minWidth={0} debounce={50}>
                        <BarChart
                          data={driverData}
                          layout="vertical"
                          margin={{ top: 4, right: 24, left: 16, bottom: 4 }}
                        >
                          <CartesianGrid stroke="#E7E2D8" strokeDasharray="3 3" horizontal={false} />
                          <XAxis
                            type="number"
                            tick={{ fill: "#57534E", fontSize: 11 }}
                            unit="%"
                          />
                          <YAxis
                            type="category"
                            dataKey="label"
                            width={170}
                            tick={{ fill: "#1C1917", fontSize: 11 }}
                          />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "#FFFFFF",
                              borderColor: "#E7E2D8",
                              borderRadius: "10px",
                              fontSize: "12px",
                            }}
                            formatter={(val: number | string) => [`${val} %`, "Importancia"]}
                          />
                          <Bar
                            dataKey="importancePct"
                            fill="#B45309"
                            radius={[0, 6, 6, 0]}
                            barSize={18}
                            isAnimationActive={false}
                          />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                ) : null}
              </>
            ) : (
              <p className="rounded-xl border border-bakery-border bg-[#FAF8F5] p-3 text-xs text-bakery-muted">
                Calcula una hornada arriba para inspeccionar la telemetría real de SageMaker, Bedrock, DynamoDB y el vector de cuantiles P10–P90.
              </p>
            )}
          </CardContent>
        ) : null}
      </Card>
    </div>
  );
}

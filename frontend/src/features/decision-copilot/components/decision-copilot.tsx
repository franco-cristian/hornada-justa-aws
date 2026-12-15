"use client";

import * as React from "react";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Croissant,
  Download,
  FileJson,
  Info,
  Loader2,
  RefreshCw,
  Sparkles,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Slider } from "@/components/ui/slider";
import { TooltipInfo } from "@/components/ui/tooltip-info";
import { useCurrency } from "@/context/currency-context";
import { TechnicalTransparencyPanel } from "@/features/decision-copilot/components/technical-transparency-panel";
import { WhatIfSimulator } from "@/features/what-if-simulator/components/what-if-simulator";
import { ApiClientError, apiClient } from "@/lib/api/client";
import {
  CatalogProduct,
  DecisionResponse,
  SimulateResponse,
  StrategyName,
} from "@/lib/api/schemas";
import { SupportedCurrency } from "@/lib/currency";
import {
  buildBakingOrderMarkdown,
  formatInt,
  formatPercent,
  formatUnits,
  triggerTextDownload,
} from "@/lib/formatters";

export interface CopilotPersistedState {
  products: CatalogProduct[];
  catalogLoaded: boolean;
  selectedArticle: string;
  targetDate: string;
  unitPriceEur: number;
  unitCostEur: number;
  salvageValueEur: number;
  strategy: StrategyName;
  decision: DecisionResponse | null;
  decisionCurrency: SupportedCurrency | null;
  simulation: SimulateResponse | null;
}

interface DecisionCopilotProps {
  state: CopilotPersistedState;
  setState: React.Dispatch<React.SetStateAction<CopilotPersistedState>>;
  onDecisionCreated?: () => void;
  expandArchitectureSignal?: number;
}

const LOADING_STEPS = [
  "Consultando demanda esperada por cuantiles...",
  "Calculando cantidad óptima Newsvendor...",
  "Redactando plan operativo con IA...",
] as const;

export function DecisionCopilot({
  state,
  setState,
  onDecisionCreated,
  expandArchitectureSignal = 0,
}: DecisionCopilotProps): React.JSX.Element {
  const { currency, rate, config, sliderBounds, toDisplay, toEur, formatEurValue } = useCurrency();

  const {
    products,
    catalogLoaded,
    selectedArticle,
    targetDate,
    unitPriceEur,
    unitCostEur,
    salvageValueEur,
    strategy,
    decision,
    decisionCurrency,
    simulation,
  } = state;

  const [catalogLoading, setCatalogLoading] = React.useState(!catalogLoaded);
  const [catalogError, setCatalogError] = React.useState<string | null>(null);

  const [isCalculating, setIsCalculating] = React.useState(false);
  const [loadingStepIndex, setLoadingStepIndex] = React.useState(0);
  const [decisionError, setDecisionError] = React.useState<string | null>(null);

  const [isSimulating, setIsSimulating] = React.useState(false);
  const [simulationError, setSimulationError] = React.useState<string | null>(null);

  const applyProductPreset = React.useCallback(
    (product: CatalogProduct) => {
      setState((prev) => ({
        ...prev,
        selectedArticle: product.article,
        targetDate: product.next_suggested_date,
        unitPriceEur: product.unit_price_eur,
        unitCostEur: product.suggested_unit_cost_eur,
        salvageValueEur: product.default_salvage_value_eur,
      }));
      setDecisionError(null);
      setSimulationError(null);
    },
    [setState]
  );

  React.useEffect(() => {
    if (catalogLoaded) {
      setCatalogLoading(false);
      return;
    }
    const controller = new AbortController();
    setCatalogLoading(true);
    apiClient
      .getCatalog(controller.signal)
      .then((res) => {
        setState((prev) => {
          const first = res.products[0];
          if (!prev.selectedArticle && first) {
            return {
              ...prev,
              products: res.products,
              catalogLoaded: true,
              selectedArticle: first.article,
              targetDate: first.next_suggested_date,
              unitPriceEur: first.unit_price_eur,
              unitCostEur: first.suggested_unit_cost_eur,
              salvageValueEur: first.default_salvage_value_eur,
            };
          }
          return {
            ...prev,
            products: res.products,
            catalogLoaded: true,
          };
        });
        setCatalogError(null);
      })
      .catch((err: unknown) => {
        if (err instanceof ApiClientError && err.status === 0 && controller.signal.aborted) {
          return;
        }
        setCatalogError(
          err instanceof Error ? err.message : "No se pudo cargar el catálogo de productos."
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setCatalogLoading(false);
        }
      });

    return () => controller.abort();
  }, [catalogLoaded, setState]);

  React.useEffect(() => {
    if (!isCalculating) {
      setLoadingStepIndex(0);
      return;
    }
    const interval = setInterval(() => {
      setLoadingStepIndex((prev) => (prev + 1) % LOADING_STEPS.length);
    }, 1800);
    return () => clearInterval(interval);
  }, [isCalculating]);

  const selectedProduct = React.useMemo(
    () => products.find((p) => p.article === selectedArticle) ?? null,
    [products, selectedArticle]
  );

  const isCustomCalendarDate = Boolean(
    selectedProduct && targetDate && targetDate !== selectedProduct.next_suggested_date
  );

  const displayPrice = toDisplay(unitPriceEur);
  const displayCost = toDisplay(unitCostEur);
  const displaySalvage = toDisplay(salvageValueEur);

  const economicValidationError = React.useMemo(() => {
    if (!Number.isFinite(unitPriceEur) || unitPriceEur <= 0) {
      return "El precio de venta debe ser mayor a 0.";
    }
    if (!Number.isFinite(unitCostEur) || unitCostEur < 0) {
      return "El costo por unidad no puede ser negativo.";
    }
    if (!Number.isFinite(salvageValueEur) || salvageValueEur < 0) {
      return "El valor de recupero no puede ser negativo.";
    }
    if (unitCostEur < salvageValueEur) {
      return "El costo por unidad debe ser mayor o igual al valor de recupero.";
    }
    if (unitPriceEur <= unitCostEur) {
      return "El precio de venta debe ser estrictamente mayor al costo por unidad.";
    }
    return null;
  }, [unitPriceEur, unitCostEur, salvageValueEur]);

  const underageUnitEur = Math.max(0, unitPriceEur - unitCostEur);
  const overageUnitEur = Math.max(0, unitCostEur - salvageValueEur);

  const isProductOrDateChanged = Boolean(
    decision &&
      (decision.product_article !== selectedArticle || decision.target_date !== targetDate)
  );

  const isEconomicsOrStrategyChanged = Boolean(
    decision &&
      !isProductOrDateChanged &&
      (Math.abs(unitPriceEur - decision.unit_price) > 0.005 ||
        Math.abs(unitCostEur - decision.unit_cost) > 0.005 ||
        Math.abs(salvageValueEur - decision.salvage_value) > 0.005 ||
        strategy !== decision.strategy)
  );

  const isCurrencyChanged = Boolean(
    decision && decisionCurrency !== null && decisionCurrency !== currency
  );

  const handleCalculateDecision = async (): Promise<void> => {
    if (!selectedArticle || !targetDate || economicValidationError) {
      return;
    }
    const requestCurrency = currency;
    setIsCalculating(true);
    setDecisionError(null);
    setSimulationError(null);

    try {
      const result = await apiClient.generateDecision({
        product_article: selectedArticle,
        target_date: targetDate,
        unit_price: Number(unitPriceEur.toFixed(4)),
        unit_cost: Number(unitCostEur.toFixed(4)),
        salvage_value: Number(salvageValueEur.toFixed(4)),
        strategy,
        include_narrative: true,
        display_currency: requestCurrency,
        fx_rate: Number(rate.toFixed(4)),
      });

      const initialSim = await apiClient.simulateWhatIf({
        unit_price: result.unit_price,
        unit_cost: result.unit_cost,
        salvage_value: result.salvage_value,
        strategy: result.strategy,
        quantiles: result.quantiles,
      });

      setState((prev) => ({
        ...prev,
        decision: result,
        decisionCurrency: requestCurrency,
        simulation: initialSim,
      }));
      onDecisionCreated?.();
    } catch (err: unknown) {
      setDecisionError(
        err instanceof Error ? err.message : "Ocurrió un error al calcular la recomendación."
      );
    } finally {
      setIsCalculating(false);
    }
  };

  // Real-time debounced What-If recalculation (250ms) only for the active product & date.
  React.useEffect(() => {
    if (!decision || isProductOrDateChanged || economicValidationError) {
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      setIsSimulating(true);
      setSimulationError(null);
      apiClient
        .simulateWhatIf(
          {
            unit_price: Number(unitPriceEur.toFixed(4)),
            unit_cost: Number(unitCostEur.toFixed(4)),
            salvage_value: Number(salvageValueEur.toFixed(4)),
            strategy,
            quantiles: decision.quantiles,
          },
          controller.signal
        )
        .then((simResult) => {
          setState((prev) => ({ ...prev, simulation: simResult }));
        })
        .catch((err: unknown) => {
          if (controller.signal.aborted) return;
          setSimulationError(
            err instanceof Error ? err.message : "No se pudo simular el escenario What-If."
          );
        })
        .finally(() => {
          if (!controller.signal.aborted) {
            setIsSimulating(false);
          }
        });
    }, 250);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [
    decision,
    isProductOrDateChanged,
    unitPriceEur,
    unitCostEur,
    salvageValueEur,
    strategy,
    economicValidationError,
    setState,
  ]);

  const activeSimulation = isProductOrDateChanged ? null : simulation;
  const displayedQuantity =
    activeSimulation?.recommended_quantity ?? decision?.recommended_quantity ?? 0;
  const activeStockoutPct =
    activeSimulation?.stockout_probability_pct ?? decision?.stockout_probability_pct ?? 0;
  const stockoutDaysOutOfTen = Math.max(0, Math.round((activeStockoutPct / 100) * 10));

  const integerDeltaVsNaive = decision
    ? displayedQuantity - decision.baseline_naive_quantity
    : 0;

  const staleGuideMessage = React.useMemo(() => {
    if (!decision) return "";
    if (isEconomicsOrStrategyChanged && isCurrencyChanged) {
      return `Simulaste nuevos precios (${formatInt(displayedQuantity)} uds) y cambiaste la moneda a ${currency}. La guía inferior corresponde al cálculo previo (${formatInt(decision.recommended_quantity)} uds en ${decisionCurrency}).`;
    }
    if (isEconomicsOrStrategyChanged) {
      return `Simulaste nuevos precios (${formatInt(displayedQuantity)} uds). La guía inferior corresponde al cálculo previo (${formatInt(decision.recommended_quantity)} uds).`;
    }
    if (isCurrencyChanged) {
      return `Cambiaste la moneda a ${currency}. La guía inferior se redactó originalmente en ${decisionCurrency}.`;
    }
    return "";
  }, [
    decision,
    isEconomicsOrStrategyChanged,
    isCurrencyChanged,
    displayedQuantity,
    currency,
    decisionCurrency,
  ]);

  const handleExportMarkdown = (): void => {
    if (!decision) return;
    const overrides =
      isEconomicsOrStrategyChanged && activeSimulation
        ? {
            isSimulated: true,
            recommendedQuantity: activeSimulation.recommended_quantity,
            unitPriceEur,
            unitCostEur,
            salvageValueEur,
            strategy: activeSimulation.strategy,
            criticalFractile: activeSimulation.critical_fractile,
            effectiveQuantile: activeSimulation.effective_quantile,
            stockoutProbabilityPct: activeSimulation.stockout_probability_pct,
            expectedProfitAtP50Eur: activeSimulation.expected_profit_at_p50,
          }
        : undefined;

    const md = buildBakingOrderMarkdown(decision, formatEurValue, overrides);
    triggerTextDownload(
      `orden-hornada-${decision.product_article.toLowerCase().replace(/\s+/g, "-")}-${decision.target_date}.md`,
      md,
      "text/markdown;charset=utf-8"
    );
  };

  const handleExportJson = (): void => {
    if (!decision) return;
    const isSimulated = Boolean(isEconomicsOrStrategyChanged && activeSimulation);
    const activePrice = isSimulated ? unitPriceEur : decision.unit_price;
    const activeCost = isSimulated ? unitCostEur : decision.unit_cost;
    const activeSalvage = isSimulated ? salvageValueEur : decision.salvage_value;
    const activeProfit = isSimulated
      ? (activeSimulation?.expected_profit_at_p50 ?? decision.expected_profit_at_p50)
      : decision.expected_profit_at_p50;

    const exportPayload = {
      ...decision,
      is_simulated_what_if: isSimulated,
      recommended_quantity: isSimulated
        ? (activeSimulation?.recommended_quantity ?? decision.recommended_quantity)
        : decision.recommended_quantity,
      strategy: isSimulated ? strategy : decision.strategy,
      unit_price: Number(activePrice.toFixed(4)),
      unit_cost: Number(activeCost.toFixed(4)),
      salvage_value: Number(activeSalvage.toFixed(4)),
      critical_fractile: isSimulated
        ? (activeSimulation?.critical_fractile ?? decision.critical_fractile)
        : decision.critical_fractile,
      effective_quantile: isSimulated
        ? (activeSimulation?.effective_quantile ?? decision.effective_quantile)
        : decision.effective_quantile,
      stockout_probability_pct: isSimulated
        ? (activeSimulation?.stockout_probability_pct ?? decision.stockout_probability_pct)
        : decision.stockout_probability_pct,
      expected_profit_at_p50: Number(activeProfit.toFixed(2)),
      display_context: {
        currency,
        fx_rate_vs_eur: rate,
        unit_price_display: formatEurValue(activePrice),
        unit_cost_display: formatEurValue(activeCost),
        salvage_value_display: formatEurValue(activeSalvage),
        expected_profit_at_p50_display: formatEurValue(activeProfit),
      },
    };
    triggerTextDownload(
      `decision-${decision.decision_id}${isSimulated ? "-simulada" : ""}.json`,
      JSON.stringify(exportPayload, null, 2),
      "application/json;charset=utf-8"
    );
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* LEFT COLUMN — CONTROLS & SCENARIO PRESETS */}
      <div className="space-y-5 lg:col-span-5">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Croissant className="h-4 w-4 text-bakery-amber" aria-hidden="true" />
              1. Escenario Real de Panadería (Top 5)
            </CardTitle>
            <CardDescription>
              Selecciona un producto horneado con historial real precargado en 1 clic o ajusta los costos del día.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            {catalogError ? (
              <Alert variant="error" title="Error cargando catálogo">
                {catalogError}
              </Alert>
            ) : null}

            {catalogLoading ? (
              <div className="space-y-2.5">
                <Skeleton className="h-14 w-full" />
                <Skeleton className="h-14 w-full" />
                <Skeleton className="h-14 w-full" />
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-2">
                {products.map((product) => {
                  const selected = product.article === selectedArticle;
                  return (
                    <button
                      key={product.product_id}
                      type="button"
                      onClick={() => applyProductPreset(product)}
                      className={`flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-left transition-all cursor-pointer ${
                        selected
                          ? "border-bakery-amber bg-[#FFFBEB] shadow-sm"
                          : "border-bakery-border bg-[#FAF8F5] hover:bg-white"
                      }`}
                    >
                      <div>
                        <p className="text-sm font-bold text-bakery-ink">{product.display_name}</p>
                        <p className="text-xs text-bakery-muted">
                          Promedio reciente:{" "}
                          <span className="font-mono font-semibold text-bakery-ink">
                            {formatUnits(product.recent_stats.mean_daily_units)} uds/día
                          </span>
                        </p>
                      </div>
                      <div className="text-right">
                        <Badge variant={selected ? "amber" : "outline"} className="font-mono">
                          {formatEurValue(product.unit_price_eur)}
                        </Badge>
                        <p className="mt-1 text-[10px] font-medium text-bakery-muted">
                          1-clic preset
                        </p>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}

            {/* Target Date */}
            <div className="space-y-1.5">
              <label
                htmlFor="target-date-input"
                className="flex items-center gap-1.5 text-xs font-semibold text-bakery-ink"
              >
                <Calendar className="h-3.5 w-3.5 text-bakery-amber" aria-hidden="true" />
                Fecha objetivo de horneado
              </label>
              <input
                id="target-date-input"
                type="date"
                value={targetDate}
                onChange={(e) =>
                  setState((prev) => ({ ...prev, targetDate: e.target.value }))
                }
                className="w-full rounded-xl border border-bakery-border bg-[#FAF8F5] px-3 py-2 font-mono text-sm text-bakery-ink"
              />
              <p className="text-[11px] leading-relaxed text-bakery-muted">
                Fecha sugerida: día siguiente al cierre del historial real (30/09/2022) para comparar contra el mismo día de semana.
              </p>
              {isCustomCalendarDate ? (
                <p className="flex items-start gap-1.5 rounded-lg border border-bakery-border bg-[#FAF8F5] px-2.5 py-1.5 text-[11px] text-bakery-ink">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-bakery-amber" aria-hidden="true" />
                  Simulación de calendario: evalúa la estacionalidad de esta fecha usando la última ventana histórica registrada.
                </p>
              ) : null}
            </div>

            {/* Strategy Selector */}
            <div className="space-y-2">
              <div className="flex items-center gap-1.5">
                <span className="text-xs font-semibold text-bakery-ink">
                  Estrategia operativa
                </span>
                <TooltipInfo
                  label="Explicación de estrategias"
                  description="Newsvendor Óptimo equilibra el margen perdido por faltar contra la pérdida por sobrar; Guardián de Merma prioriza reducir sobrantes al cierre."
                />
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() =>
                    setState((prev) => ({ ...prev, strategy: "newsvendor_optimal" }))
                  }
                  className={`rounded-xl border p-3 text-left transition-all cursor-pointer ${
                    strategy === "newsvendor_optimal"
                      ? "border-bakery-amber bg-[#FFFBEB]"
                      : "border-bakery-border bg-[#FAF8F5] hover:bg-white"
                  }`}
                >
                  <p className="text-xs font-bold text-bakery-ink">Newsvendor Óptimo</p>
                  <p className="mt-0.5 text-[11px] text-bakery-muted">
                    Maximiza beneficio esperado según margen.
                  </p>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setState((prev) => ({ ...prev, strategy: "waste_guard" }))
                  }
                  className={`rounded-xl border p-3 text-left transition-all cursor-pointer ${
                    strategy === "waste_guard"
                      ? "border-bakery-amber bg-[#FFFBEB]"
                      : "border-bakery-border bg-[#FAF8F5] hover:bg-white"
                  }`}
                >
                  <p className="text-xs font-bold text-bakery-ink">Guardián de Merma</p>
                  <p className="mt-0.5 text-[11px] text-bakery-muted">
                    Política conservadora contra desperdicio.
                  </p>
                </button>
              </div>
            </div>

            {/* Economic Sliders */}
            <div className="space-y-4 rounded-xl border border-bakery-border bg-[#FAF8F5] p-4">
              <Slider
                id="unit-price-slider"
                label="Precio de venta"
                value={displayPrice}
                min={sliderBounds.priceMin}
                max={sliderBounds.priceMax}
                step={sliderBounds.step}
                unitLabel={config.symbol}
                onChange={(val) =>
                  setState((prev) => ({ ...prev, unitPriceEur: toEur(val) }))
                }
              />
              <Slider
                id="unit-cost-slider"
                label="Costo por unidad"
                value={displayCost}
                min={sliderBounds.costMin}
                max={sliderBounds.costMax}
                step={sliderBounds.step}
                unitLabel={config.symbol}
                onChange={(val) =>
                  setState((prev) => ({ ...prev, unitCostEur: toEur(val) }))
                }
              />
              <Slider
                id="salvage-value-slider"
                label="Valor de recupero si sobra"
                value={displaySalvage}
                min={0}
                max={Math.max(0, displayCost)}
                step={sliderBounds.step}
                unitLabel={config.symbol}
                hint="Por ejemplo, venta con descuento al cierre o pan rallado."
                onChange={(val) =>
                  setState((prev) => ({ ...prev, salvageValueEur: toEur(val) }))
                }
              />

              <div className="grid grid-cols-2 gap-2 border-t border-bakery-border pt-3 text-xs">
                <div className="rounded-lg bg-white px-2.5 py-2 border border-bakery-border">
                  <p className="text-[10px] font-semibold uppercase text-bakery-muted">
                    Ganancia perdida si falta
                  </p>
                  <p className="font-mono text-sm font-bold text-bakery-emerald">
                    {formatEurValue(underageUnitEur)}
                  </p>
                </div>
                <div className="rounded-lg bg-white px-2.5 py-2 border border-bakery-border">
                  <p className="text-[10px] font-semibold uppercase text-bakery-muted">
                    Pérdida si sobra
                  </p>
                  <p className="font-mono text-sm font-bold text-bakery-crimson">
                    {formatEurValue(overageUnitEur)}
                  </p>
                </div>
              </div>

              {economicValidationError ? (
                <Alert variant="error" title="Revisar precios (venta > costo >= recupero >= 0)">
                  {economicValidationError}
                </Alert>
              ) : null}
            </div>

            <Button
              size="lg"
              className="w-full"
              disabled={isCalculating || catalogLoading || !selectedArticle || Boolean(economicValidationError)}
              onClick={handleCalculateDecision}
            >
              {isCalculating ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Calculando horneado...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                  Calcular Hornada con IA
                </>
              )}
            </Button>

            {isCalculating ? (
              <Alert variant="info" title="Preparando tu recomendación">
                <p className="font-medium">{LOADING_STEPS[loadingStepIndex]}</p>
                <p className="mt-0.5 text-[11px] text-bakery-muted">
                  Si es la primera consulta del día, el servicio puede demorar unos segundos adicionales.
                </p>
              </Alert>
            ) : null}

            {decisionError ? (
              <Alert variant="error" title="No se pudo calcular la hornada">
                {decisionError}
              </Alert>
            ) : null}
          </CardContent>
        </Card>
      </div>

      {/* RIGHT COLUMN — HERO DECISION + BEDROCK COPILOT + WHAT-IF + TRANSPARENCY */}
      <div className="space-y-5 lg:col-span-7">
        {isProductOrDateChanged ? (
          <Alert variant="warning" title="Producto o fecha actualizados">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <p>
                Seleccionaste un nuevo producto o fecha. Presiona «Calcular Hornada con IA» para actualizar la predicción.
              </p>
              <Button
                size="sm"
                variant="primary"
                disabled={isCalculating || Boolean(economicValidationError)}
                onClick={handleCalculateDecision}
                className="shrink-0"
              >
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                Calcular Hornada con IA
              </Button>
            </div>
          </Alert>
        ) : null}

        {!decision && !isCalculating ? (
          <Card className="border-dashed border-2 border-[#D6CFC2] bg-[#FAF8F5]">
            <CardContent className="flex flex-col items-center justify-center py-16 text-center">
              <div className="mb-4 rounded-2xl bg-[#FEF3C7] p-4 text-bakery-amber">
                <Croissant className="h-8 w-8" aria-hidden="true" />
              </div>
              <h3 className="font-display text-2xl font-bold text-bakery-ink">
                Tu plan de horneado óptimo aparece aquí
              </h3>
              <p className="mt-2 max-w-md text-sm text-bakery-muted">
                Elige uno de los 5 productos reales a la izquierda y presiona{" "}
                <strong className="text-bakery-ink">Calcular Hornada con IA</strong> para estimar cuántas unidades hornear y recibir tu plan paso a paso.
              </p>
            </CardContent>
          </Card>
        ) : null}

        {isCalculating && !decision ? (
          <Card>
            <CardContent className="space-y-4 p-6">
              <Skeleton className="h-8 w-48" />
              <Skeleton className="h-20 w-72" />
              <Skeleton className="h-28 w-full" />
              <Skeleton className="h-52 w-full" />
            </CardContent>
          </Card>
        ) : null}

        {decision ? (
          <>
            {/* HERO DECISION CARD */}
            <Card className="border-bakery-amber/40 bg-gradient-to-br from-white via-white to-[#FFFBEB]">
              <CardContent className="space-y-4 p-6">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="amber">{decision.product_article}</Badge>
                      <Badge variant="outline" className="font-mono">
                        {decision.target_date}
                      </Badge>
                      {isEconomicsOrStrategyChanged ? (
                        <Badge variant="amber">Simulación What-If activa</Badge>
                      ) : null}
                    </div>
                    <p className="pt-2 text-xs font-bold uppercase tracking-wider text-bakery-muted">
                      PRODUCCIÓN RECOMENDADA PARA HOY
                    </p>
                    <h2 className="font-display text-4xl font-bold tracking-tight text-bakery-ink sm:text-5xl">
                      Hornea {formatInt(displayedQuantity)} unidades
                    </h2>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <Button variant="outline" size="sm" onClick={handleExportMarkdown}>
                      <Download className="h-3.5 w-3.5" aria-hidden="true" />
                      Exportar Orden (.md)
                    </Button>
                    <Button variant="outline" size="sm" onClick={handleExportJson}>
                      <FileJson className="h-3.5 w-3.5" aria-hidden="true" />
                      Exportar JSON
                    </Button>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 pt-2 sm:grid-cols-3">
                  <div className="rounded-xl border border-bakery-border bg-white/90 p-3.5">
                    <p className="text-[11px] font-semibold text-bakery-muted">
                      Riesgo de agotamiento
                    </p>
                    <p className="mt-1 text-sm font-bold text-bakery-ink">
                      Se agotan aprox. {stockoutDaysOutOfTen} de cada 10 días
                    </p>
                    <p className="font-mono text-xs text-bakery-muted">
                      ({formatPercent(activeStockoutPct)} prob. quiebre)
                    </p>
                  </div>

                  <div className="rounded-xl border border-bakery-border bg-white/90 p-3.5">
                    <p className="text-[11px] font-semibold text-bakery-muted">
                      Diferencia vs. semana pasada
                    </p>
                    <p
                      className={`mt-1 flex items-center gap-1 text-sm font-bold ${
                        integerDeltaVsNaive <= 0 ? "text-bakery-emerald" : "text-bakery-amber"
                      }`}
                    >
                      {integerDeltaVsNaive <= 0 ? (
                        <TrendingDown className="h-4 w-4 shrink-0" aria-hidden="true" />
                      ) : (
                        <TrendingUp className="h-4 w-4 shrink-0" aria-hidden="true" />
                      )}
                      {integerDeltaVsNaive < 0
                        ? `-${formatInt(Math.abs(integerDeltaVsNaive))} uds vs. semana pasada`
                        : integerDeltaVsNaive > 0
                          ? `+${formatInt(integerDeltaVsNaive)} uds vs. semana pasada`
                          : "Igual a semana pasada"}
                    </p>
                    <p className="font-mono text-xs text-bakery-muted">
                      {!isEconomicsOrStrategyChanged && !isProductOrDateChanged
                        ? decision.estimated_waste_reduction_units >= 0
                          ? `Merma est. evitada: ${decision.estimated_waste_reduction_units.toFixed(1)} uds`
                          : `Cobertura extra: ${Math.abs(decision.estimated_waste_reduction_units).toFixed(1)} uds`
                        : `Ref. tradicional: ${formatInt(decision.baseline_naive_quantity)} uds`}
                    </p>
                  </div>

                  <div className="rounded-xl border border-bakery-border bg-white/90 p-3.5">
                    <p className="text-[11px] font-semibold text-bakery-muted">
                      Rango probable de ventas
                    </p>
                    <p className="mt-1 font-mono text-sm font-bold text-bakery-ink">
                      {Math.round(decision.quantiles.p10)} – {Math.round(decision.quantiles.p90)} uds
                    </p>
                    <p className="font-mono text-xs text-bakery-muted">
                      Escenario central: {Math.round(decision.quantiles.p50)} uds
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>

            {/* COPILOT NARRATIVE CARD */}
            {decision.narrative ? (
              <Card>
                <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      <Sparkles className="h-4 w-4 text-bakery-amber" aria-hidden="true" />
                      Guía Operativa del Copiloto
                    </CardTitle>
                    <CardDescription>
                      Explicación redactada sin alterar las cantidades calculadas.
                    </CardDescription>
                  </div>
                  <Badge variant={decision.narrative.source === "bedrock" ? "emerald" : "amber"}>
                    {decision.narrative.source === "bedrock"
                      ? "Guía generada con IA · AWS Bedrock"
                      : "Fallback determinista"}
                  </Badge>
                </CardHeader>
                <CardContent className="space-y-4">
                  {(isEconomicsOrStrategyChanged || isCurrencyChanged) && !isProductOrDateChanged ? (
                    <Alert variant="warning" title="Parámetros o moneda actualizados">
                      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
                        <p>{staleGuideMessage}</p>
                        <Button
                          size="sm"
                          variant="primary"
                          disabled={isCalculating}
                          onClick={handleCalculateDecision}
                          className="shrink-0"
                        >
                          <RefreshCw
                            className={`h-3.5 w-3.5 ${isCalculating ? "animate-spin" : ""}`}
                            aria-hidden="true"
                          />
                          Actualizar guía con IA
                        </Button>
                      </div>
                    </Alert>
                  ) : null}

                  <p className="rounded-xl border border-bakery-border bg-[#FAF8F5] p-3.5 text-sm font-bold leading-relaxed text-bakery-ink">
                    {decision.narrative.headline}
                  </p>

                  <div>
                    <p className="mb-2 text-xs font-bold uppercase tracking-wider text-bakery-muted">
                      3 Acciones Concretas para el Panadero
                    </p>
                    <ol className="space-y-2">
                      {decision.narrative.action_steps.map((step, index) => (
                        <li
                          key={index}
                          className="flex items-start gap-2.5 rounded-xl border border-bakery-border bg-white p-3 text-sm text-bakery-ink"
                        >
                          <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#FEF3C7] font-mono text-xs font-bold text-bakery-amber">
                            {index + 1}
                          </span>
                          <span>{step}</span>
                        </li>
                      ))}
                    </ol>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="rounded-xl border border-bakery-border bg-[#FAF8F5] p-3.5">
                      <p className="mb-1 flex items-center gap-1.5 text-xs font-bold text-bakery-ink">
                        <CheckCircle2 className="h-3.5 w-3.5 text-bakery-emerald" aria-hidden="true" />
                        Equilibrio Quiebre vs. Merma
                      </p>
                      <p className="text-xs leading-relaxed text-bakery-muted">
                        {decision.narrative.risk_explanation}
                      </p>
                    </div>
                    <div className="rounded-xl border border-[#FCD34D] bg-[#FFFBEB] p-3.5">
                      <p className="mb-1 flex items-center gap-1.5 text-xs font-bold text-[#92400E]">
                        <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                        Consejo Operativo
                      </p>
                      <p className="text-xs leading-relaxed text-[#78350F]">
                        {decision.narrative.operational_tip}
                      </p>
                    </div>
                  </div>
                </CardContent>
              </Card>
            ) : null}

            {/* REAL-TIME WHAT-IF SIMULATOR */}
            <WhatIfSimulator
              simulation={activeSimulation}
              baselineNaiveQuantity={decision.baseline_naive_quantity}
              isSimulating={isSimulating}
              error={simulationError}
            />
          </>
        ) : null}

        {/* COLLAPSIBLE TECHNICAL TRANSPARENCY PANEL (ALWAYS REACHABLE VIA HEADER BUTTON) */}
        <TechnicalTransparencyPanel
          decision={decision}
          simulation={activeSimulation}
          expandSignal={expandArchitectureSignal}
        />
      </div>
    </div>
  );
}

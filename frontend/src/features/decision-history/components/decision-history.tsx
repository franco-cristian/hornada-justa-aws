"use client";

import * as React from "react";
import { CheckCircle2, ClipboardCheck, Clock, RefreshCw } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrency } from "@/context/currency-context";
import { apiClient } from "@/lib/api/client";
import { DecisionResponse } from "@/lib/api/schemas";
import { formatDateTimeEs, formatInt, formatUnits } from "@/lib/formatters";

interface DecisionHistoryProps {
  refreshToken: number;
}

export function DecisionHistory({ refreshToken }: DecisionHistoryProps): React.JSX.Element {
  const { formatEurValue } = useCurrency();

  const [items, setItems] = React.useState<DecisionResponse[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [editingId, setEditingId] = React.useState<string | null>(null);
  const [soldInput, setSoldInput] = React.useState<string>("");
  const [submittingId, setSubmittingId] = React.useState<string | null>(null);
  const [patchError, setPatchError] = React.useState<string | null>(null);

  const fetchHistory = React.useCallback((signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    apiClient
      .listDecisions(signal)
      .then((res) => {
        setItems(res.items);
      })
      .catch((err: unknown) => {
        if (signal?.aborted) return;
        setError(
          err instanceof Error
            ? err.message
            : "No se pudo consultar el historial de decisiones."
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
    fetchHistory(controller.signal);
    return () => controller.abort();
  }, [fetchHistory, refreshToken]);

  const handleOpenInlineForm = (decision: DecisionResponse): void => {
    setEditingId(decision.decision_id);
    setSoldInput(String(decision.recommended_quantity));
    setPatchError(null);
  };

  const handleSaveActual = async (decisionId: string): Promise<void> => {
    const parsed = Number.parseFloat(soldInput);
    if (!Number.isFinite(parsed) || parsed < 0) {
      setPatchError("Ingresa una cantidad vendida válida (>= 0).");
      return;
    }

    setSubmittingId(decisionId);
    setPatchError(null);
    try {
      const updated = await apiClient.recordActualSales(decisionId, {
        actual_sold_units: parsed,
      });
      setItems((prev) =>
        prev.map((item) => (item.decision_id === decisionId ? updated : item))
      );
      setEditingId(null);
    } catch (err: unknown) {
      setPatchError(
        err instanceof Error ? err.message : "Error al registrar las ventas reales."
      );
    } finally {
      setSubmittingId(null);
    }
  };

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2">
            <ClipboardCheck className="h-4 w-4 text-bakery-amber" aria-hidden="true" />
            Historial de Decisiones & Cierre Diario
          </CardTitle>
          <CardDescription>
            Registra la venta real al final del día para medir ahorro efectivo y merma frente a repetir la semana pasada · Persistido en Amazon DynamoDB.
          </CardDescription>
        </div>
        <Button variant="outline" size="sm" onClick={() => fetchHistory()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
          Actualizar
        </Button>
      </CardHeader>

      <CardContent className="space-y-4">
        {error ? (
          <Alert variant="error" title="Error cargando historial">
            {error}
          </Alert>
        ) : null}

        {patchError ? (
          <Alert variant="error" title="No se pudo guardar el cierre diario">
            {patchError}
          </Alert>
        ) : null}

        {loading ? (
          <div className="space-y-3">
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : null}

        {!loading && !error && items.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-bakery-border bg-[#FAF8F5] py-12 text-center">
            <p className="text-sm font-semibold text-bakery-ink">
              Aún no hay decisiones registradas.
            </p>
            <p className="mt-1 text-xs text-bakery-muted">
              Calcula una hornada en la primera pestaña para empezar el historial auditable.
            </p>
          </div>
        ) : null}

        {!loading && items.length > 0 ? (
          <div className="space-y-3">
            {items.map((item) => {
              const isClosed = item.actual_outcome !== null;
              const isEditing = editingId === item.decision_id;

              return (
                <div
                  key={item.decision_id}
                  className="rounded-2xl border border-bakery-border bg-[#FAF8F5] p-4 transition-colors"
                >
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-bold text-bakery-ink">
                          {item.product_article}
                        </span>
                        <Badge variant="outline" className="font-mono">
                          {item.target_date}
                        </Badge>
                        <Badge variant={isClosed ? "emerald" : "amber"}>
                          {isClosed ? (
                            <>
                              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                              Cerrado
                            </>
                          ) : (
                            <>
                              <Clock className="h-3 w-3" aria-hidden="true" />
                              Pendiente de cierre
                            </>
                          )}
                        </Badge>
                        {item.narrative ? (
                          <Badge variant="neutral">
                            {item.narrative.source === "bedrock"
                              ? "IA · Bedrock"
                              : "Fallback determinista"}
                          </Badge>
                        ) : null}
                      </div>

                      <p className="text-xs text-bakery-muted">
                        Recomendado:{" "}
                        <strong className="font-mono text-bakery-ink">
                          {formatInt(item.recommended_quantity)} uds
                        </strong>{" "}
                        · Estrategia:{" "}
                        <span className="font-medium">
                          {item.strategy === "newsvendor_optimal"
                            ? "Newsvendor Óptimo"
                            : "Guardián de Merma"}
                        </span>{" "}
                        · Registrado: {formatDateTimeEs(item.created_at)}
                      </p>
                    </div>

                    {!isClosed && !isEditing ? (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => handleOpenInlineForm(item)}
                      >
                        Registrar venta real
                      </Button>
                    ) : null}
                  </div>

                  {isEditing ? (
                    <div className="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-bakery-border bg-white p-3">
                      <label
                        htmlFor={`actual-sold-${item.decision_id}`}
                        className="text-xs font-semibold text-bakery-ink"
                      >
                        Unidades vendidas al cierre:
                      </label>
                      <input
                        id={`actual-sold-${item.decision_id}`}
                        type="number"
                        min={0}
                        step={1}
                        value={soldInput}
                        onChange={(e) => setSoldInput(e.target.value)}
                        className="w-28 rounded-lg border border-bakery-border bg-[#FAF8F5] px-2.5 py-1.5 font-mono text-sm font-bold text-bakery-ink"
                      />
                      <Button
                        size="sm"
                        disabled={submittingId === item.decision_id}
                        onClick={() => handleSaveActual(item.decision_id)}
                      >
                        {submittingId === item.decision_id ? "Guardando..." : "Guardar cierre"}
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setEditingId(null)}
                        disabled={submittingId === item.decision_id}
                      >
                        Cancelar
                      </Button>
                    </div>
                  ) : null}

                  {item.actual_outcome ? (
                    <div className="mt-3 grid grid-cols-2 gap-2 rounded-xl border border-[#A7F3D0] bg-white p-3 sm:grid-cols-4">
                      <div>
                        <p className="text-[10px] font-semibold uppercase text-bakery-muted">
                          Vendido real
                        </p>
                        <p className="font-mono text-sm font-bold text-bakery-ink">
                          {formatUnits(item.actual_outcome.actual_sold_units)} uds
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-semibold uppercase text-bakery-muted">
                          Merma / Quiebre real
                        </p>
                        <p className="font-mono text-sm font-bold text-bakery-ink">
                          {formatUnits(item.actual_outcome.actual_waste_units)} /{" "}
                          {formatUnits(item.actual_outcome.actual_stockout_units)} uds
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-semibold uppercase text-bakery-muted">
                          Ganancia real
                        </p>
                        <p className="font-mono text-sm font-bold text-bakery-emerald">
                          {formatEurValue(item.actual_outcome.actual_net_profit_eur)}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-semibold uppercase text-bakery-muted">
                          vs. Regla ingenua
                        </p>
                        <p
                          className={`font-mono text-sm font-bold ${
                            item.actual_outcome.realized_savings_vs_naive_eur >= 0
                              ? "text-bakery-emerald"
                              : "text-bakery-crimson"
                          }`}
                        >
                          {item.actual_outcome.realized_savings_vs_naive_eur >= 0 ? "+" : ""}
                          {formatEurValue(item.actual_outcome.realized_savings_vs_naive_eur)}
                        </p>
                      </div>
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

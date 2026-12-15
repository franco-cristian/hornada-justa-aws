"use client";

import * as React from "react";
import { BarChart3, ClipboardCheck, Coins, Flame } from "lucide-react";
import { Header } from "@/components/layout/header";
import { Tabs, TabItem } from "@/components/ui/tabs";
import { TooltipInfo } from "@/components/ui/tooltip-info";
import { useCurrency } from "@/context/currency-context";
import { BacktestAnalytics } from "@/features/backtest-analytics/components/backtest-analytics";
import {
  CopilotPersistedState,
  DecisionCopilot,
} from "@/features/decision-copilot/components/decision-copilot";
import { DecisionHistory } from "@/features/decision-history/components/decision-history";
import {
  CURRENCY_CONFIGS,
  SUPPORTED_CURRENCIES,
  SupportedCurrency,
} from "@/lib/currency";

type WorkspaceTab = "copilot" | "backtest" | "history";

const WORKSPACE_TABS: readonly TabItem<WorkspaceTab>[] = [
  {
    id: "copilot",
    label: "Copiloto de Horneado",
    icon: <Flame className="h-4 w-4 text-bakery-amber" />,
  },
  {
    id: "backtest",
    label: "Evidencia Backtest",
    icon: <BarChart3 className="h-4 w-4 text-bakery-emerald" />,
    badge: "56 días",
  },
  {
    id: "history",
    label: "Historial & Cierre Diario",
    icon: <ClipboardCheck className="h-4 w-4 text-bakery-ink" />,
  },
];

const INITIAL_COPILOT_STATE: CopilotPersistedState = {
  products: [],
  catalogLoaded: false,
  selectedArticle: "",
  targetDate: "",
  unitPriceEur: 1.2,
  unitCostEur: 0.48,
  salvageValueEur: 0.0,
  strategy: "newsvendor_optimal",
  decision: null,
  decisionCurrency: null,
  simulation: null,
};

export function BakeOpsWorkspace(): React.JSX.Element {
  const [activeTab, setActiveTab] = React.useState<WorkspaceTab>("copilot");
  const [historyRefreshToken, setHistoryRefreshToken] = React.useState(0);
  const [expandArchitectureSignal, setExpandArchitectureSignal] = React.useState(0);
  const [copilotState, setCopilotState] =
    React.useState<CopilotPersistedState>(INITIAL_COPILOT_STATE);

  const { currency, setCurrency, rate, rateSource } = useCurrency();

  const handleDecisionCreated = React.useCallback(() => {
    setHistoryRefreshToken((prev) => prev + 1);
  }, []);

  const handleOpenArchitecture = React.useCallback(() => {
    setActiveTab("copilot");
    setExpandArchitectureSignal((prev) => prev + 1);
  }, []);

  const rateDescription =
    currency === "EUR"
      ? "Moneda base del dataset histórico (1 EUR = 1,00 EUR)."
      : `Tipo de cambio ${rateSource === "live" ? "En vivo" : "Referencial"}: 1 EUR = ${rate.toFixed(2)} ${currency}. Los cálculos internos permanecen en EUR.`;

  return (
    <div className="min-h-screen bg-bakery-bg">
      <Header onOpenArchitecture={handleOpenArchitecture} />

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <Tabs items={WORKSPACE_TABS} activeTab={activeTab} onChange={setActiveTab} />

          <div className="flex items-center gap-2 self-start rounded-xl border border-bakery-border bg-white px-3 py-1.5 shadow-sm sm:self-auto">
            <Coins className="h-4 w-4 text-bakery-amber" aria-hidden="true" />
            <label htmlFor="currency-selector" className="text-xs font-semibold text-bakery-muted">
              Moneda:
            </label>
            <select
              id="currency-selector"
              value={currency}
              onChange={(e) => setCurrency(e.target.value as SupportedCurrency)}
              className="bg-transparent font-mono text-xs font-bold text-bakery-ink focus:outline-none cursor-pointer"
            >
              {SUPPORTED_CURRENCIES.map((code) => (
                <option key={code} value={code}>
                  {CURRENCY_CONFIGS[code].shortLabel}
                </option>
              ))}
            </select>
            <span className="rounded-md bg-[#FAF8F5] px-1.5 py-0.5 text-[10px] font-semibold text-bakery-muted border border-bakery-border">
              {rateSource === "live" ? "En vivo" : "Referencial"}
            </span>
            <TooltipInfo
              label="Información del tipo de cambio"
              description={rateDescription}
              preferredPlacement="bottom"
              preferredAlign="right"
            />
          </div>
        </div>

        {/* Conditional rendering avoids Recharts ResizeObserver zero-width bug while preserving state */}
        {activeTab === "copilot" ? (
          <section>
            <DecisionCopilot
              state={copilotState}
              setState={setCopilotState}
              onDecisionCreated={handleDecisionCreated}
              expandArchitectureSignal={expandArchitectureSignal}
            />
          </section>
        ) : null}

        {activeTab === "backtest" ? (
          <section>
            <BacktestAnalytics />
          </section>
        ) : null}

        {activeTab === "history" ? (
          <section>
            <DecisionHistory refreshToken={historyRefreshToken} />
          </section>
        ) : null}
      </main>
    </div>
  );
}

"use client";

import * as React from "react";
import {
  CURRENCY_CONFIGS,
  CurrencyConfig,
  CurrencySliderBounds,
  FALLBACK_RATES,
  FxRateSource,
  SupportedCurrency,
  displayToEur,
  eurToDisplay,
  fetchEurFxRates,
  formatMoneyFromEur,
  formatMoneyLocal,
  getCurrencySliderBounds,
} from "@/lib/currency";

interface CurrencyContextValue {
  currency: SupportedCurrency;
  setCurrency: (next: SupportedCurrency) => void;
  rate: number;
  rates: Record<SupportedCurrency, number>;
  rateSource: FxRateSource;
  config: CurrencyConfig;
  sliderBounds: CurrencySliderBounds;
  toDisplay: (amountEur: number) => number;
  toEur: (amountDisplay: number) => number;
  formatEurValue: (amountEur: number) => string;
  formatLocalValue: (amountLocal: number) => string;
}

const CurrencyContext = React.createContext<CurrencyContextValue | null>(null);

export function CurrencyProvider({
  children,
}: Readonly<{ children: React.ReactNode }>): React.JSX.Element {
  const [currency, setCurrency] = React.useState<SupportedCurrency>("EUR");
  const [rates, setRates] = React.useState<Record<SupportedCurrency, number>>(FALLBACK_RATES);
  const [rateSource, setRateSource] = React.useState<FxRateSource>("fallback");

  React.useEffect(() => {
    let active = true;
    fetchEurFxRates().then((res) => {
      if (!active) return;
      setRates(res.rates);
      setRateSource(res.source);
    });
    return () => {
      active = false;
    };
  }, []);

  const value = React.useMemo<CurrencyContextValue>(() => {
    const config = CURRENCY_CONFIGS[currency];
    const rate = rates[currency] ?? FALLBACK_RATES[currency];
    const sliderBounds = getCurrencySliderBounds(currency, rates);

    return {
      currency,
      setCurrency,
      rate,
      rates,
      rateSource,
      config,
      sliderBounds,
      toDisplay: (amountEur: number) => eurToDisplay(amountEur, currency, rates),
      toEur: (amountDisplay: number) => displayToEur(amountDisplay, currency, rates),
      formatEurValue: (amountEur: number) => formatMoneyFromEur(amountEur, currency, rates),
      formatLocalValue: (amountLocal: number) => formatMoneyLocal(amountLocal, currency),
    };
  }, [currency, rates, rateSource]);

  return <CurrencyContext.Provider value={value}>{children}</CurrencyContext.Provider>;
}

export function useCurrency(): CurrencyContextValue {
  const ctx = React.useContext(CurrencyContext);
  if (!ctx) {
    throw new Error("useCurrency must be used within CurrencyProvider");
  }
  return ctx;
}

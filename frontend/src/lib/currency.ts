export const SUPPORTED_CURRENCIES = ["EUR", "USD", "ARS", "MXN", "BRL", "COP"] as const;
export type SupportedCurrency = (typeof SUPPORTED_CURRENCIES)[number];

export type FxRateSource = "live" | "fallback";

export interface CurrencyConfig {
  code: SupportedCurrency;
  symbol: string;
  shortLabel: string;
  locale: string;
  decimals: number;
  priceMinEur: number;
  priceMaxEur: number;
  stepLocal: number;
}

export const CURRENCY_CONFIGS: Record<SupportedCurrency, CurrencyConfig> = {
  EUR: {
    code: "EUR",
    symbol: "€",
    shortLabel: "EUR €",
    locale: "es-ES",
    decimals: 2,
    priceMinEur: 0.5,
    priceMaxEur: 12.0,
    stepLocal: 0.05,
  },
  USD: {
    code: "USD",
    symbol: "$",
    shortLabel: "USD $",
    locale: "en-US",
    decimals: 2,
    priceMinEur: 0.5,
    priceMaxEur: 12.0,
    stepLocal: 0.05,
  },
  ARS: {
    code: "ARS",
    symbol: "$",
    shortLabel: "ARS $",
    locale: "es-AR",
    decimals: 0,
    priceMinEur: 0.5,
    priceMaxEur: 12.0,
    stepLocal: 50,
  },
  MXN: {
    code: "MXN",
    symbol: "$",
    shortLabel: "MXN $",
    locale: "es-MX",
    decimals: 2,
    priceMinEur: 0.5,
    priceMaxEur: 12.0,
    stepLocal: 1,
  },
  BRL: {
    code: "BRL",
    symbol: "R$",
    shortLabel: "BRL R$",
    locale: "pt-BR",
    decimals: 2,
    priceMinEur: 0.5,
    priceMaxEur: 12.0,
    stepLocal: 0.25,
  },
  COP: {
    code: "COP",
    symbol: "$",
    shortLabel: "COP $",
    locale: "es-CO",
    decimals: 0,
    priceMinEur: 0.5,
    priceMaxEur: 12.0,
    stepLocal: 200,
  },
};

export const FALLBACK_RATES: Record<SupportedCurrency, number> = {
  EUR: 1.0,
  USD: 1.08,
  ARS: 1120.0,
  MXN: 21.5,
  BRL: 6.3,
  COP: 4650.0,
};

const CACHE_KEY = "hornada_justa_fx_eur_v1";
const CACHE_TTL_MS = 60 * 60 * 1000;
const LIVE_FX_TIMEOUT_MS = 4000;

interface CachedRatesPayload {
  rates: Record<SupportedCurrency, number>;
  source: FxRateSource;
  fetchedAt: number;
}

export interface FxRatesResult {
  rates: Record<SupportedCurrency, number>;
  source: FxRateSource;
}

function roundToStep(value: number, step: number, decimals: number): number {
  const snapped = Math.round(value / step) * step;
  return Number(snapped.toFixed(decimals));
}

export function eurToDisplay(
  amountEur: number,
  currency: SupportedCurrency,
  rates: Record<SupportedCurrency, number>
): number {
  const rate = rates[currency] ?? FALLBACK_RATES[currency];
  const cfg = CURRENCY_CONFIGS[currency];
  return Number((amountEur * rate).toFixed(cfg.decimals));
}

export function displayToEur(
  amountDisplay: number,
  currency: SupportedCurrency,
  rates: Record<SupportedCurrency, number>
): number {
  const rate = rates[currency] ?? FALLBACK_RATES[currency];
  if (rate <= 0) return amountDisplay;
  return amountDisplay / rate;
}

export function formatMoneyFromEur(
  amountEur: number,
  currency: SupportedCurrency,
  rates: Record<SupportedCurrency, number>
): string {
  const rate = rates[currency] ?? FALLBACK_RATES[currency];
  return formatMoneyLocal(amountEur * rate, currency);
}

export function formatMoneyLocal(amountLocal: number, currency: SupportedCurrency): string {
  const cfg = CURRENCY_CONFIGS[currency];
  const formattedNumber = new Intl.NumberFormat(cfg.locale, {
    minimumFractionDigits: cfg.decimals,
    maximumFractionDigits: cfg.decimals,
  }).format(amountLocal);

  if (currency === "EUR") {
    return `${formattedNumber} €`;
  }
  if (currency === "BRL") {
    return `R$ ${formattedNumber}`;
  }
  return `${currency} ${cfg.symbol}${formattedNumber}`;
}

export interface CurrencySliderBounds {
  priceMin: number;
  priceMax: number;
  costMin: number;
  costMax: number;
  step: number;
}

export function getCurrencySliderBounds(
  currency: SupportedCurrency,
  rates: Record<SupportedCurrency, number>
): CurrencySliderBounds {
  const cfg = CURRENCY_CONFIGS[currency];
  const rate = rates[currency] ?? FALLBACK_RATES[currency];
  const step = cfg.stepLocal;

  const priceMin = Math.max(step, roundToStep(cfg.priceMinEur * rate, step, cfg.decimals));
  const priceMax = Math.max(priceMin + step * 10, roundToStep(cfg.priceMaxEur * rate, step, cfg.decimals));
  const costMin = Math.max(step, roundToStep(0.1 * rate, step, cfg.decimals));
  const costMax = Math.max(costMin + step * 10, roundToStep(10.0 * rate, step, cfg.decimals));

  return { priceMin, priceMax, costMin, costMax, step };
}

export async function fetchEurFxRates(): Promise<FxRatesResult> {
  if (typeof window !== "undefined") {
    try {
      const cachedRaw = window.sessionStorage.getItem(CACHE_KEY);
      if (cachedRaw) {
        const parsed = JSON.parse(cachedRaw) as CachedRatesPayload;
        if (
          parsed &&
          typeof parsed.fetchedAt === "number" &&
          Date.now() - parsed.fetchedAt < CACHE_TTL_MS &&
          parsed.rates?.EUR === 1
        ) {
          return { rates: parsed.rates, source: parsed.source };
        }
      }
    } catch {
      // Ignore storage read errors in restricted browser modes.
    }
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), LIVE_FX_TIMEOUT_MS);

  try {
    const response = await fetch("https://open.er-api.com/v6/latest/EUR", {
      signal: controller.signal,
    });
    if (!response.ok) {
      return { rates: { ...FALLBACK_RATES }, source: "fallback" };
    }
    const data = (await response.json()) as { result?: string; rates?: Record<string, number> };
    if (data.result !== "success" || !data.rates) {
      return { rates: { ...FALLBACK_RATES }, source: "fallback" };
    }

    const merged: Record<SupportedCurrency, number> = { ...FALLBACK_RATES };
    for (const code of SUPPORTED_CURRENCIES) {
      const liveVal = data.rates[code];
      if (typeof liveVal === "number" && Number.isFinite(liveVal) && liveVal > 0) {
        merged[code] = liveVal;
      }
    }
    merged.EUR = 1.0;

    if (typeof window !== "undefined") {
      try {
        const toCache: CachedRatesPayload = {
          rates: merged,
          source: "live",
          fetchedAt: Date.now(),
        };
        window.sessionStorage.setItem(CACHE_KEY, JSON.stringify(toCache));
      } catch {
        // Ignore storage write quota errors.
      }
    }

    return { rates: merged, source: "live" };
  } catch {
    return { rates: { ...FALLBACK_RATES }, source: "fallback" };
  } finally {
    clearTimeout(timer);
  }
}

import { z } from "zod";

export const StrategyNameSchema = z.enum(["newsvendor_optimal", "waste_guard"]);
export type StrategyName = z.infer<typeof StrategyNameSchema>;

export const NarrativeSourceSchema = z.enum(["bedrock", "deterministic_fallback"]);
export type NarrativeSource = z.infer<typeof NarrativeSourceSchema>;

export const HealthResponseSchema = z.object({
  status: z.string(),
  region: z.string(),
  version: z.string(),
  sagemaker_endpoint: z.string(),
  bedrock_model_id: z.string(),
  bedrock_fallback_model_id: z.string(),
});
export type HealthResponse = z.infer<typeof HealthResponseSchema>;

export const QuantilesMapSchema = z.object({
  p10: z.number().nonnegative(),
  p20: z.number().nonnegative(),
  p30: z.number().nonnegative(),
  p40: z.number().nonnegative(),
  p50: z.number().nonnegative(),
  p60: z.number().nonnegative(),
  p70: z.number().nonnegative(),
  p80: z.number().nonnegative(),
  p90: z.number().nonnegative(),
});
export type QuantilesMap = z.infer<typeof QuantilesMapSchema>;

export const FeatureDriverSchema = z.object({
  feature: z.string(),
  importance: z.number(),
  value: z.number(),
});
export type FeatureDriver = z.infer<typeof FeatureDriverSchema>;

export const CopilotNarrativeSchema = z.object({
  headline: z.string().min(1),
  action_steps: z.tuple([z.string(), z.string(), z.string()]),
  risk_explanation: z.string().min(1),
  operational_tip: z.string().min(1),
  source: NarrativeSourceSchema,
  model_id: z.string(),
});
export type CopilotNarrative = z.infer<typeof CopilotNarrativeSchema>;

export const DecisionTelemetrySchema = z.object({
  sagemaker_ms: z.number(),
  bedrock_ms: z.number(),
  total_ms: z.number(),
  correlation_id: z.string(),
});
export type DecisionTelemetry = z.infer<typeof DecisionTelemetrySchema>;

export const ActualOutcomeSchema = z.object({
  actual_sold_units: z.number().nonnegative(),
  recorded_at: z.string(),
  actual_net_profit_eur: z.number(),
  actual_waste_units: z.number(),
  actual_stockout_units: z.number(),
  naive_net_profit_eur: z.number(),
  naive_waste_units: z.number(),
  realized_savings_vs_naive_eur: z.number(),
  realized_waste_reduction_units: z.number(),
});
export type ActualOutcome = z.infer<typeof ActualOutcomeSchema>;

export const DecisionRequestSchema = z.object({
  product_article: z.string().min(1).max(100),
  target_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  unit_price: z.number().positive().max(10_000),
  unit_cost: z.number().nonnegative().max(10_000),
  salvage_value: z.number().nonnegative().max(10_000).default(0),
  strategy: StrategyNameSchema.default("newsvendor_optimal"),
  recent_history: z.array(z.number().nonnegative().max(100_000)).min(28).max(365).optional(),
  include_narrative: z.boolean().default(true),
  display_currency: z.enum(["EUR", "USD", "ARS", "MXN", "BRL", "COP"]).default("EUR"),
  fx_rate: z.number().positive().max(100_000).default(1.0),
});
export type DecisionRequest = z.input<typeof DecisionRequestSchema>;

export const DecisionResponseSchema = z.object({
  decision_id: z.string(),
  created_at: z.string(),
  product_article: z.string(),
  target_date: z.string(),
  strategy: StrategyNameSchema,
  unit_price: z.number(),
  unit_cost: z.number(),
  salvage_value: z.number(),
  recommended_quantity: z.number().int().nonnegative(),
  critical_fractile: z.number(),
  effective_quantile: z.number(),
  stockout_probability_pct: z.number(),
  expected_underage_cost_unit: z.number(),
  expected_overage_cost_unit: z.number(),
  expected_profit_at_p50: z.number(),
  baseline_naive_quantity: z.number().int().nonnegative(),
  estimated_waste_reduction_units: z.number(),
  quantiles: QuantilesMapSchema,
  top_drivers: z.array(FeatureDriverSchema),
  narrative: CopilotNarrativeSchema.nullable(),
  telemetry: DecisionTelemetrySchema,
  actual_outcome: ActualOutcomeSchema.nullable(),
});
export type DecisionResponse = z.infer<typeof DecisionResponseSchema>;

export const DecisionHistoryResponseSchema = z.object({
  items: z.array(DecisionResponseSchema),
  count: z.number().int(),
});
export type DecisionHistoryResponse = z.infer<typeof DecisionHistoryResponseSchema>;

export const SimulateRequestSchema = z.object({
  unit_price: z.number().positive().max(10_000),
  unit_cost: z.number().nonnegative().max(10_000),
  salvage_value: z.number().nonnegative().max(10_000).default(0),
  strategy: StrategyNameSchema.default("newsvendor_optimal"),
  quantiles: QuantilesMapSchema.optional(),
  product_article: z.string().optional(),
  target_date: z.string().optional(),
});
export type SimulateRequest = z.input<typeof SimulateRequestSchema>;

export const SensitivityPointSchema = z.object({
  quantile: z.number(),
  quantity: z.number().int(),
  expected_profit: z.number(),
  stockout_probability_pct: z.number(),
  expected_waste_units: z.number(),
});
export type SensitivityPoint = z.infer<typeof SensitivityPointSchema>;

export const SimulateResponseSchema = z.object({
  strategy: StrategyNameSchema,
  recommended_quantity: z.number().int(),
  critical_fractile: z.number(),
  effective_quantile: z.number(),
  stockout_probability_pct: z.number(),
  expected_underage_cost_unit: z.number(),
  expected_overage_cost_unit: z.number(),
  expected_profit_at_p50: z.number(),
  quantiles: QuantilesMapSchema,
  sensitivity_curve: z.array(SensitivityPointSchema),
  telemetry: z.object({
    computation_ms: z.number(),
    correlation_id: z.string(),
  }),
});
export type SimulateResponse = z.infer<typeof SimulateResponseSchema>;

export const RecordActualRequestSchema = z.object({
  actual_sold_units: z.number().nonnegative().max(100_000),
});
export type RecordActualRequest = z.infer<typeof RecordActualRequestSchema>;

export const CatalogProductSchema = z
  .object({
    product_id: z.number().int(),
    article: z.string(),
    display_name: z.string(),
    unit_price_eur: z.number(),
    suggested_unit_cost_eur: z.number(),
    default_salvage_value_eur: z.number(),
    default_critical_fractile: z.number(),
    total_historical_revenue_eur: z.number(),
    total_historical_units: z.number(),
    next_suggested_date: z.string(),
    recent_stats: z.object({
      window_days: z.number().int(),
      mean_daily_units: z.number(),
      std_daily_units: z.number(),
      min_daily_units: z.number(),
      max_daily_units: z.number(),
      last_7d_mean: z.number(),
      last_day_units: z.number(),
    }),
    recent_history: z.array(
      z.object({
        date: z.string(),
        quantity: z.number(),
      })
    ),
  })
  .passthrough();
export type CatalogProduct = z.infer<typeof CatalogProductSchema>;

export const CatalogResponseSchema = z
  .object({
    generated_at: z.string(),
    model_version: z.string(),
    recent_history_days: z.number().int(),
    products: z.array(CatalogProductSchema),
    censored_demand_note: z.string(),
  })
  .passthrough();
export type CatalogResponse = z.infer<typeof CatalogResponseSchema>;

export const BacktestDailyPointSchema = z.object({
  date: z.string(),
  actual: z.number(),
  naive_qty: z.number(),
  optimal_qty: z.number(),
  p10: z.number(),
  p50: z.number(),
  p90: z.number(),
  daily_savings_eur: z.number(),
});
export type BacktestDailyPoint = z.infer<typeof BacktestDailyPointSchema>;

export const BacktestProductReportSchema = z
  .object({
    product_id: z.number().int(),
    article: z.string(),
    unit_price_eur: z.number(),
    unit_cost_eur: z.number(),
    salvage_value_eur: z.number(),
    critical_fractile: z.number(),
    test_days: z.number().int(),
    baseline_net_profit_eur: z.number(),
    hornada_net_profit_eur: z.number(),
    incremental_profit_eur: z.number(),
    incremental_profit_pct: z.number(),
    baseline_waste_units: z.number(),
    hornada_waste_units: z.number(),
    waste_reduction_units: z.number(),
    waste_reduction_pct: z.number(),
    baseline_stockout_rate: z.number(),
    hornada_stockout_rate: z.number(),
    baseline_service_level: z.number(),
    hornada_service_level: z.number(),
    mean_pinball_loss: z.number(),
    p50_mae: z.number(),
    daily_series: z.array(BacktestDailyPointSchema),
  })
  .passthrough();
export type BacktestProductReport = z.infer<typeof BacktestProductReportSchema>;

export const BacktestReportResponseSchema = z
  .object({
    generated_at: z.string(),
    model_version: z.string(),
    test_horizon_days: z.number().int(),
    test_start_date: z.string(),
    test_end_date: z.string(),
    global_summary: z
      .object({
        baseline_net_profit_eur: z.number(),
        hornada_net_profit_eur: z.number(),
        incremental_profit_eur: z.number(),
        incremental_profit_pct: z.number(),
        baseline_waste_units: z.number(),
        hornada_waste_units: z.number(),
        waste_reduction_units: z.number(),
        waste_reduction_pct: z.number(),
        baseline_stockout_rate: z.number(),
        hornada_stockout_rate: z.number(),
        mean_pinball_loss: z.number(),
        mean_p50_mae: z.number(),
      })
      .passthrough(),
    products: z.array(BacktestProductReportSchema),
    methodology_limitations: z
      .object({
        censored_demand: z.string(),
      })
      .passthrough(),
  })
  .passthrough();
export type BacktestReportResponse = z.infer<typeof BacktestReportResponseSchema>;

export const ProblemDetailsSchema = z.object({
  type: z.string(),
  title: z.string(),
  status: z.number().int(),
  detail: z.string(),
  instance: z.string(),
  correlation_id: z.string(),
});
export type ProblemDetails = z.infer<typeof ProblemDetailsSchema>;

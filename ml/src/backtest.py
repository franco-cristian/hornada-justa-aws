"""Walk-forward backtester comparing Baseline Naive vs. Hornada Justa Newsvendor."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ml.src.config import PipelineConfig
from ml.src.etl import ProductSummary
from ml.src.features import FEATURE_COLUMNS, LeakageFreeFeatureBuilder
from ml.src.model import PortableQuantilePredictor
from ml.src.newsvendor import (
    QUANTILE_KEYS,
    QUANTILE_LEVELS,
    critical_fractile,
    evaluate_daily_economics,
    interpolate_optimal_quantity,
)

CENSORED_DEMAND_NOTE = (
    "Limitación de demanda censurada: el dataset French Bakery Daily Sales registra ventas "
    "observadas y no demanda latente real cuando ocurre un quiebre de stock. En días con "
    "agotamiento temprano, la venta observada subestima la demanda real; por ello, el backtest "
    "y los cuantiles superiores (P70-P90) deben interpretarse como cota conservadora basada en "
    "ventas realizadas."
)


def _pinball_loss(y_true: np.ndarray, y_pred: np.ndarray, alpha: float) -> float:
    """Compute mean pinball (quantile) loss for a single quantile level alpha."""
    diff = y_true - y_pred
    loss = np.maximum(alpha * diff, (alpha - 1.0) * diff)
    return float(np.mean(loss))


class WalkForwardBacktester:
    """Evaluates out-of-sample financial and statistical performance on the last N open days."""

    def __init__(
        self,
        config: PipelineConfig,
        predictor: PortableQuantilePredictor,
        feature_builder: LeakageFreeFeatureBuilder | None = None,
    ) -> None:
        self._config = config
        self._predictor = predictor
        self._feature_builder = feature_builder or LeakageFreeFeatureBuilder()

    def run(
        self,
        test_df: pd.DataFrame,
        daily_df: pd.DataFrame,
        product_summaries: tuple[ProductSummary, ...],
        output_dir: Path | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Execute walk-forward backtest and export backtest_report.json & product_catalog.json."""
        if test_df.empty:
            raise ValueError("test_df cannot be empty for backtest.")

        target_dir = output_dir or self._config.processed_dir
        target_dir.mkdir(parents=True, exist_ok=True)

        defaults = self._config.newsvendor_defaults
        summary_by_id = {item.product_id: item for item in product_summaries}

        x_test = test_df.loc[:, list(FEATURE_COLUMNS)].to_numpy(dtype=np.float64)
        pred_quantiles = self._predictor.predict_batch(x_test)

        work_df = test_df.copy().reset_index(drop=True)
        for q_key in QUANTILE_KEYS:
            work_df[q_key] = [row[q_key] for row in pred_quantiles]

        product_reports: list[dict[str, Any]] = []
        total_base_profit = 0.0
        total_opt_profit = 0.0
        total_base_waste = 0.0
        total_opt_waste = 0.0
        total_base_stockouts = 0
        total_opt_stockouts = 0
        total_days_evaluated = 0
        all_pinball_losses: list[float] = []
        all_p50_abs_errors: list[float] = []

        for product_id in sorted(summary_by_id):
            prod_summary = summary_by_id[product_id]
            unit_price = prod_summary.median_unit_price
            unit_cost = round(unit_price * defaults.default_cost_ratio, 4)
            salvage_value = round(unit_price * defaults.default_salvage_ratio, 4)
            q_star = critical_fractile(unit_price, unit_cost, salvage_value)

            sub = work_df.loc[work_df["product_id"].astype(int) == product_id].sort_values("date")
            if sub.empty:
                continue

            base_profit = 0.0
            opt_profit = 0.0
            base_waste = 0.0
            opt_waste = 0.0
            base_stockouts = 0
            opt_stockouts = 0
            daily_records: list[dict[str, Any]] = []

            for _, row in sub.iterrows():
                actual = float(row["quantity"])
                naive_qty = max(0, round(float(row["lag_7"])))
                row_q = {q_key: float(row[q_key]) for q_key in QUANTILE_KEYS}
                optimal_qty = interpolate_optimal_quantity(row_q, q_star)

                base_econ = evaluate_daily_economics(
                    produced=naive_qty,
                    actual_demand=actual,
                    unit_price=unit_price,
                    unit_cost=unit_cost,
                    salvage_value=salvage_value,
                )
                opt_econ = evaluate_daily_economics(
                    produced=optimal_qty,
                    actual_demand=actual,
                    unit_price=unit_price,
                    unit_cost=unit_cost,
                    salvage_value=salvage_value,
                )

                base_profit += base_econ.net_profit
                opt_profit += opt_econ.net_profit
                base_waste += base_econ.waste_units
                opt_waste += opt_econ.waste_units
                base_stockouts += int(base_econ.shortage_units > 0.0)
                opt_stockouts += int(opt_econ.shortage_units > 0.0)

                daily_records.append(
                    {
                        "date": pd.Timestamp(row["date"]).strftime("%Y-%m-%d"),
                        "actual": round(actual, 2),
                        "naive_qty": naive_qty,
                        "optimal_qty": optimal_qty,
                        "p10": round(row_q["p10"], 2),
                        "p50": round(row_q["p50"], 2),
                        "p90": round(row_q["p90"], 2),
                        "daily_savings_eur": round(opt_econ.net_profit - base_econ.net_profit, 2),
                    }
                )

            n_days = len(sub)
            y_actual = sub["quantity"].to_numpy(dtype=np.float64)
            pinball_by_q = {
                q_key: round(_pinball_loss(y_actual, sub[q_key].to_numpy(dtype=np.float64), alpha), 4)
                for q_key, alpha in zip(QUANTILE_KEYS, QUANTILE_LEVELS)
            }
            coverage_by_q = {
                q_key: round(float(np.mean(y_actual <= sub[q_key].to_numpy(dtype=np.float64))), 4)
                for q_key in QUANTILE_KEYS
            }
            mean_pinball = float(np.mean(list(pinball_by_q.values())))
            p50_mae = float(np.mean(np.abs(y_actual - sub["p50"].to_numpy(dtype=np.float64))))

            inc_profit = opt_profit - base_profit
            inc_profit_pct = (inc_profit / abs(base_profit) * 100.0) if base_profit != 0.0 else 0.0
            waste_red_units = base_waste - opt_waste
            waste_red_pct = (waste_red_units / base_waste * 100.0) if base_waste > 0.0 else 0.0

            product_reports.append(
                {
                    "product_id": product_id,
                    "article": prod_summary.article,
                    "unit_price_eur": round(unit_price, 2),
                    "unit_cost_eur": round(unit_cost, 2),
                    "salvage_value_eur": round(salvage_value, 2),
                    "critical_fractile": round(q_star, 4),
                    "test_days": n_days,
                    "baseline_net_profit_eur": round(base_profit, 2),
                    "hornada_net_profit_eur": round(opt_profit, 2),
                    "incremental_profit_eur": round(inc_profit, 2),
                    "incremental_profit_pct": round(inc_profit_pct, 2),
                    "baseline_waste_units": round(base_waste, 2),
                    "hornada_waste_units": round(opt_waste, 2),
                    "waste_reduction_units": round(waste_red_units, 2),
                    "waste_reduction_pct": round(waste_red_pct, 2),
                    "baseline_stockout_rate": round(base_stockouts / n_days, 4),
                    "hornada_stockout_rate": round(opt_stockouts / n_days, 4),
                    "baseline_service_level": round(1.0 - (base_stockouts / n_days), 4),
                    "hornada_service_level": round(1.0 - (opt_stockouts / n_days), 4),
                    "mean_pinball_loss": round(mean_pinball, 4),
                    "p50_mae": round(p50_mae, 4),
                    "pinball_loss_by_quantile": pinball_by_q,
                    "empirical_coverage_by_quantile": coverage_by_q,
                    "daily_series": daily_records[-self._config.recent_history_days :],
                }
            )

            total_base_profit += base_profit
            total_opt_profit += opt_profit
            total_base_waste += base_waste
            total_opt_waste += opt_waste
            total_base_stockouts += base_stockouts
            total_opt_stockouts += opt_stockouts
            total_days_evaluated += n_days
            all_pinball_losses.append(mean_pinball)
            all_p50_abs_errors.append(p50_mae)

        global_inc_profit = total_opt_profit - total_base_profit
        global_inc_pct = (
            (global_inc_profit / abs(total_base_profit) * 100.0)
            if total_base_profit != 0.0
            else 0.0
        )
        global_waste_red = total_base_waste - total_opt_waste
        global_waste_red_pct = (
            (global_waste_red / total_base_waste * 100.0) if total_base_waste > 0.0 else 0.0
        )

        test_dates = pd.to_datetime(work_df["date"])
        report: dict[str, Any] = {
            "generated_at": datetime.now(UTC).isoformat(),
            "model_version": self._config.model_version,
            "test_horizon_days": self._config.test_horizon_days,
            "test_start_date": test_dates.min().strftime("%Y-%m-%d"),
            "test_end_date": test_dates.max().strftime("%Y-%m-%d"),
            "strategies": {
                "baseline": "Naive weekly lag (produce same units sold 7 open days earlier).",
                "hornada_justa": "Quantile GBDT (P10-P90) + deterministic Newsvendor critical fractile.",
            },
            "economic_assumptions": {
                "default_cost_ratio": defaults.default_cost_ratio,
                "default_salvage_ratio": defaults.default_salvage_ratio,
            },
            "global_summary": {
                "baseline_net_profit_eur": round(total_base_profit, 2),
                "hornada_net_profit_eur": round(total_opt_profit, 2),
                "incremental_profit_eur": round(global_inc_profit, 2),
                "incremental_profit_pct": round(global_inc_pct, 2),
                "baseline_waste_units": round(total_base_waste, 2),
                "hornada_waste_units": round(total_opt_waste, 2),
                "waste_reduction_units": round(global_waste_red, 2),
                "waste_reduction_pct": round(global_waste_red_pct, 2),
                "baseline_stockout_rate": round(total_base_stockouts / max(total_days_evaluated, 1), 4),
                "hornada_stockout_rate": round(total_opt_stockouts / max(total_days_evaluated, 1), 4),
                "mean_pinball_loss": round(float(np.mean(all_pinball_losses)), 4),
                "mean_p50_mae": round(float(np.mean(all_p50_abs_errors)), 4),
            },
            "products": product_reports,
            "methodology_limitations": {
                "censored_demand": CENSORED_DEMAND_NOTE,
            },
        }

        catalog = self._build_product_catalog(daily_df=daily_df, product_summaries=product_summaries)

        report_path = target_dir / "backtest_report.json"
        catalog_path = target_dir / "product_catalog.json"
        with report_path.open("w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        with catalog_path.open("w", encoding="utf-8") as fh:
            json.dump(catalog, fh, indent=2, ensure_ascii=False)

        return report, catalog

    def _build_product_catalog(
        self,
        daily_df: pd.DataFrame,
        product_summaries: tuple[ProductSummary, ...],
    ) -> dict[str, Any]:
        """Build Top-5 product catalog with recent 28 open-day lags for 1-click UI scenarios."""
        defaults = self._config.newsvendor_defaults
        catalog_items: list[dict[str, Any]] = []

        for summary in product_summaries:
            prod_df = (
                daily_df.loc[daily_df["product_id"].astype(int) == summary.product_id]
                .sort_values("date")
                .tail(self._config.recent_history_days)
            )
            quantities = [float(val) for val in prod_df["quantity"].tolist()]
            dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in prod_df["date"].tolist()]

            last_date = pd.Timestamp(prod_df["date"].max()).date()
            next_date = (last_date + timedelta(days=1)).isoformat()
            latest_features = self._feature_builder.build_inference_features(
                recent_quantities=quantities,
                target_date=next_date,
                product_id=summary.product_id,
            )

            unit_price = summary.median_unit_price
            unit_cost = round(unit_price * defaults.default_cost_ratio, 4)
            salvage_value = round(unit_price * defaults.default_salvage_ratio, 4)
            q_star = critical_fractile(unit_price, unit_cost, salvage_value)

            qty_arr = np.asarray(quantities, dtype=np.float64)
            catalog_items.append(
                {
                    "product_id": summary.product_id,
                    "article": summary.article,
                    "display_name": summary.article.title(),
                    "unit_price_eur": round(unit_price, 2),
                    "suggested_unit_cost_eur": round(unit_cost, 2),
                    "default_salvage_value_eur": round(salvage_value, 2),
                    "default_critical_fractile": round(q_star, 4),
                    "total_historical_revenue_eur": summary.total_revenue,
                    "total_historical_units": summary.total_units,
                    "recent_stats": {
                        "window_days": len(quantities),
                        "mean_daily_units": round(float(np.mean(qty_arr)), 2),
                        "std_daily_units": round(float(np.std(qty_arr, ddof=0)), 2),
                        "min_daily_units": round(float(np.min(qty_arr)), 2),
                        "max_daily_units": round(float(np.max(qty_arr)), 2),
                        "last_7d_mean": round(float(np.mean(qty_arr[-7:])), 2),
                        "last_day_units": round(float(qty_arr[-1]), 2),
                    },
                    "recent_history": [
                        {"date": d_str, "quantity": round(q_val, 2)}
                        for d_str, q_val in zip(dates, quantities)
                    ],
                    "next_suggested_date": next_date,
                    "latest_features": latest_features,
                }
            )

        return {
            "generated_at": datetime.now(UTC).isoformat(),
            "model_version": self._config.model_version,
            "recent_history_days": self._config.recent_history_days,
            "products": catalog_items,
            "censored_demand_note": CENSORED_DEMAND_NOTE,
        }

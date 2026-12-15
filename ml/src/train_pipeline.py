"""End-to-end CLI orchestrator: ETL -> Features -> Train -> Parity -> Backtest -> SageMaker Package."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

from ml.src.backtest import WalkForwardBacktester
from ml.src.config import NewsvendorDefaults, PipelineConfig
from ml.src.etl import BakeryDataLoader, DailyDemandAggregator
from ml.src.features import FEATURE_COLUMNS, LeakageFreeFeatureBuilder
from ml.src.model import PortableQuantilePredictor, QuantileDemandForecaster
from ml.src.package_sagemaker import package_sagemaker_model


def run_pipeline(config: PipelineConfig, skip_package: bool = False) -> dict[str, Any]:
    """Execute full reproducible training, parity verification, backtest, and packaging."""
    loader = BakeryDataLoader(config)
    cleaned = loader.load()

    aggregator = DailyDemandAggregator(config)
    aggregated = aggregator.aggregate(cleaned)

    feature_builder = LeakageFreeFeatureBuilder()
    feature_df = feature_builder.build_training_frame(aggregated.daily_df)

    unique_dates = sorted(feature_df["date"].unique())
    if len(unique_dates) <= config.test_horizon_days:
        raise ValueError(
            f"Not enough open days ({len(unique_dates)}) for test horizon {config.test_horizon_days}."
        )

    test_start_date = unique_dates[-config.test_horizon_days]
    train_df = feature_df.loc[feature_df["date"] < test_start_date].reset_index(drop=True)
    test_df = feature_df.loc[feature_df["date"] >= test_start_date].reset_index(drop=True)

    forecaster = QuantileDemandForecaster(config)
    forecaster.fit(train_df=train_df, product_summaries=aggregated.product_summaries)

    bundle_dir = config.processed_dir / "model_bundle"
    forecaster.export_portable_bundle(
        output_dir=bundle_dir,
        training_metrics={
            "train_rows": len(train_df),
            "test_rows": len(test_df),
            "open_days_total": len(aggregated.open_dates),
            "test_horizon_days": config.test_horizon_days,
        },
    )

    predictor = PortableQuantilePredictor.from_directory(bundle_dir)

    # Mandatory numerical parity check between sklearn GBDT and zero-pickle NumPy trees.
    x_test = test_df.loc[:, list(FEATURE_COLUMNS)].to_numpy(dtype=np.float64)
    sklearn_raw = forecaster.predict_raw_sklearn(x_test)
    portable_raw = predictor.predict_raw_batch(x_test)

    max_abs_diff = 0.0
    for q_key in sklearn_raw:
        diff = float(np.max(np.abs(sklearn_raw[q_key] - portable_raw[q_key])))
        max_abs_diff = max(max_abs_diff, diff)

    if max_abs_diff > 1e-5:
        raise RuntimeError(
            f"Portable model parity check failed: max_abs_diff={max_abs_diff:.8f} > 1e-5"
        )

    backtester = WalkForwardBacktester(
        config=config,
        predictor=predictor,
        feature_builder=feature_builder,
    )
    report, catalog = backtester.run(
        test_df=test_df,
        daily_df=aggregated.daily_df,
        product_summaries=aggregated.product_summaries,
        output_dir=config.processed_dir,
    )

    tar_path: Path | None = None
    if not skip_package:
        tar_path = package_sagemaker_model(
            bundle_dir=bundle_dir,
            inference_script_path=config.sagemaker_dir / "inference.py",
            output_tar_path=config.sagemaker_dir / "model.tar.gz",
        )

    return {
        "max_abs_diff": max_abs_diff,
        "report": report,
        "catalog": catalog,
        "model_tar_path": str(tar_path) if tar_path else None,
    }


def _print_executive_summary(result: dict[str, Any]) -> None:
    """Print clean executive backtest table for Top-5 baked products."""
    report = result["report"]
    g = report["global_summary"]
    print("\n=== HORNADA JUSTA — WALK-FORWARD BACKTEST SUMMARY (56 OPEN DAYS) ===")
    print(
        f"Periodo Test: {report['test_start_date']} -> {report['test_end_date']} | "
        f"Max |sklearn - portable| = {result['max_abs_diff']:.2e}"
    )
    if result["model_tar_path"]:
        print(f"Paquete SageMaker: {result['model_tar_path']}")
    print("-" * 108)
    header = (
        f"{'Producto':<24} {'Precio':>7} {'q*':>6} {'Base(€)':>10} {'Hornada(€)':>11} "
        f"{'Inc(€)':>9} {'Inc(%)':>8} {'Merma-Base':>11} {'Merma-HJ':>9} {'Red(%)':>8}"
    )
    print(header)
    print("-" * 108)
    for item in report["products"]:
        print(
            f"{item['article']:<24} "
            f"{item['unit_price_eur']:>7.2f} "
            f"{item['critical_fractile']:>6.2f} "
            f"{item['baseline_net_profit_eur']:>10.2f} "
            f"{item['hornada_net_profit_eur']:>11.2f} "
            f"{item['incremental_profit_eur']:>+9.2f} "
            f"{item['incremental_profit_pct']:>+7.2f}% "
            f"{item['baseline_waste_units']:>11.1f} "
            f"{item['hornada_waste_units']:>9.1f} "
            f"{item['waste_reduction_pct']:>+7.2f}%"
        )
    print("-" * 108)
    print(
        f"{'TOTAL TOP 5':<24} {'':>7} {'':>6} "
        f"{g['baseline_net_profit_eur']:>10.2f} "
        f"{g['hornada_net_profit_eur']:>11.2f} "
        f"{g['incremental_profit_eur']:>+9.2f} "
        f"{g['incremental_profit_pct']:>+7.2f}% "
        f"{g['baseline_waste_units']:>11.1f} "
        f"{g['hornada_waste_units']:>9.1f} "
        f"{g['waste_reduction_pct']:>+7.2f}%"
    )
    print(
        f"\nPinball Loss promedio: {g['mean_pinball_loss']:.4f} | "
        f"MAE P50 promedio: {g['mean_p50_mae']:.2f} uds | "
        f"Quiebre Base: {g['baseline_stockout_rate']:.1%} vs Hornada Justa: {g['hornada_stockout_rate']:.1%}\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Hornada Justa ML training, backtest, and packaging.")
    parser.add_argument("--csv-path", type=Path, default=Path("ml/data/raw/bakery_sales.csv"))
    parser.add_argument("--cost-ratio", type=float, default=0.40)
    parser.add_argument("--salvage-ratio", type=float, default=0.0)
    parser.add_argument("--skip-package", action="store_true")
    args = parser.parse_args()

    defaults = NewsvendorDefaults(
        default_cost_ratio=args.cost_ratio,
        default_salvage_ratio=args.salvage_ratio,
    )
    config = replace(
        PipelineConfig(),
        raw_csv_path=args.csv_path,
        newsvendor_defaults=defaults,
    )
    result = run_pipeline(config=config, skip_package=args.skip_package)
    _print_executive_summary(result)


if __name__ == "__main__":
    main()

"""Unit and integration tests for the Hornada Justa ML pipeline."""

from __future__ import annotations

import json
import tarfile
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ml.sagemaker import inference as sm_inference
from ml.src.config import NewsvendorDefaults, PipelineConfig
from ml.src.etl import BakeryDataLoader, DailyDemandAggregator, parse_european_price
from ml.src.features import FEATURE_COLUMNS, LeakageFreeFeatureBuilder
from ml.src.model import PortableQuantilePredictor, QuantileDemandForecaster
from ml.src.newsvendor import (
    QUANTILE_KEYS,
    critical_fractile,
    enforce_monotonic_quantiles,
    evaluate_daily_economics,
    interpolate_optimal_quantity,
)
from ml.src.package_sagemaker import package_sagemaker_model


def _make_synthetic_daily_df(n_open_days: int = 90) -> pd.DataFrame:
    """Create a deterministic multi-product open-day demand panel for tests."""
    rng = np.random.default_rng(42)
    start = date(2022, 1, 3)
    dates: list[pd.Timestamp] = []
    current = start
    while len(dates) < n_open_days:
        # Simulate closed Wednesdays to ensure non-contiguous calendar dates.
        if current.weekday() != 2:
            dates.append(pd.Timestamp(current))
        current += timedelta(days=1)

    rows: list[dict[str, object]] = []
    products = [(0, "TRADITIONAL BAGUETTE", 1.20, 60.0), (1, "CROISSANT", 1.10, 35.0)]
    for product_id, article, price, base_level in products:
        for idx, dt in enumerate(dates):
            weekend_boost = 18.0 if dt.weekday() >= 5 else 0.0
            qty = max(1.0, round(base_level + weekend_boost + float(rng.normal(0.0, 6.0)), 1))
            rows.append(
                {
                    "date": dt,
                    "product_id": product_id,
                    "article": article,
                    "quantity": qty,
                    "unit_price": price,
                }
            )
    return pd.DataFrame(rows)


def test_european_price_parsing_and_etl_filtering(tmp_path: Path) -> None:
    """Verify European price parsing, COUPE/return exclusion, and open-days-only reindexing."""
    assert parse_european_price("1,20 €") == pytest.approx(1.20)
    assert parse_european_price('"0,90 €"') == pytest.approx(0.90)
    assert parse_european_price("15,00 €") == pytest.approx(15.00)

    csv_path = tmp_path / "mini_bakery.csv"
    # Day 2022-01-01: Baguette + Coupe; Day 2022-01-02: CLOSED (no rows);
    # Day 2022-01-03: Croissant only (Baguette open day with 0 sales);
    # Day 2022-01-04: Baguette negative return + Baguette valid sale.
    csv_content = (
        ",date,time,ticket_number,article,Quantity,unit_price\n"
        '0,2022-01-01,08:00,1001.0,TRADITIONAL BAGUETTE,4.0,"1,20 €"\n'
        '1,2022-01-01,08:00,1001.0,COUPE,1.0,"0,15 €"\n'
        '2,2022-01-03,09:00,1002.0,CROISSANT,3.0,"1,10 €"\n'
        '3,2022-01-04,10:00,1003.0,TRADITIONAL BAGUETTE,-2.0,"1,20 €"\n'
        '4,2022-01-04,10:05,1004.0,TRADITIONAL BAGUETTE,5.0,"1,20 €"\n'
        '5,2022-01-04,10:10,1005.0,DIVERS BOULANGERIE,2.0,"2,00 €"\n'
    )
    csv_path.write_text(csv_content, encoding="utf-8")

    cfg = PipelineConfig(raw_csv_path=csv_path, top_n_products=5)
    cleaned = BakeryDataLoader(cfg).load()

    # Open days must be strictly 3 (2022-01-02 was closed and must never appear).
    assert len(cleaned.open_dates) == 3
    assert pd.Timestamp("2022-01-02") not in cleaned.open_dates
    assert "COUPE" not in set(cleaned.transactions["article"])
    assert "DIVERS BOULANGERIE" not in set(cleaned.transactions["article"])
    assert (cleaned.transactions["Quantity"] > 0).all()

    aggregated = DailyDemandAggregator(cfg).aggregate(cleaned)
    baguette_df = aggregated.daily_df.loc[aggregated.daily_df["article"] == "TRADITIONAL BAGUETTE"]
    assert len(baguette_df) == 3
    qty_on_jan3 = float(
        baguette_df.loc[baguette_df["date"] == pd.Timestamp("2022-01-03"), "quantity"].iloc[0]
    )
    assert qty_on_jan3 == pytest.approx(0.0)


def test_leakage_free_features_do_not_use_target_or_future() -> None:
    """Mutating target day t and future days t+k must not alter feature values for day t."""
    daily_df = _make_synthetic_daily_df(n_open_days=45)
    builder = LeakageFreeFeatureBuilder()

    baseline_feat = builder.build_training_frame(daily_df)
    target_date = pd.Timestamp(sorted(baseline_feat["date"].unique())[5])

    mutated_df = daily_df.copy()
    mutated_df.loc[
        (mutated_df["product_id"] == 0) & (mutated_df["date"] >= target_date),
        "quantity",
    ] = 99999.0
    mutated_feat = builder.build_training_frame(mutated_df)

    base_row = baseline_feat.loc[
        (baseline_feat["product_id"] == 0) & (baseline_feat["date"] == target_date),
        list(FEATURE_COLUMNS),
    ].iloc[0]
    mut_row = mutated_feat.loc[
        (mutated_feat["product_id"] == 0) & (mutated_feat["date"] == target_date),
        list(FEATURE_COLUMNS),
    ].iloc[0]

    pd.testing.assert_series_equal(base_row, mut_row)

    # Verify build_inference_features matches batch feature computation identically.
    prod0 = daily_df.loc[daily_df["product_id"] == 0].sort_values("date")
    history_before_t = prod0.loc[prod0["date"] < target_date, "quantity"].tolist()
    single_vec = builder.build_inference_features(
        recent_quantities=history_before_t,
        target_date=target_date.date(),
        product_id=0,
    )
    for col in FEATURE_COLUMNS:
        assert single_vec[col] == pytest.approx(float(base_row[col]), rel=1e-12, abs=1e-12)


def test_newsvendor_critical_fractile_and_economics() -> None:
    """Verify exact Newsvendor critical fractile, interpolation, and economic identity."""
    assert critical_fractile(unit_price=1000.0, unit_cost=400.0, salvage_value=0.0) == pytest.approx(0.60)
    assert critical_fractile(unit_price=1000.0, unit_cost=400.0, salvage_value=100.0) == pytest.approx(
        600.0 / 900.0
    )

    quantiles = {
        "p10": 10.0,
        "p20": 20.0,
        "p30": 30.0,
        "p40": 40.0,
        "p50": 50.0,
        "p60": 60.0,
        "p70": 70.0,
        "p80": 80.0,
        "p90": 90.0,
    }
    assert interpolate_optimal_quantity(quantiles, 0.65) == 65
    assert interpolate_optimal_quantity(quantiles, 0.60) == 60

    outcome = evaluate_daily_economics(
        produced=50,
        actual_demand=40.0,
        unit_price=2.0,
        unit_cost=0.80,
        salvage_value=0.20,
    )
    assert outcome.sold_units == pytest.approx(40.0)
    assert outcome.waste_units == pytest.approx(10.0)
    assert outcome.shortage_units == pytest.approx(0.0)
    assert outcome.net_profit == pytest.approx(40.0 * 2.0 + 10.0 * 0.20 - 50.0 * 0.80)


def test_quantile_monotonicity_enforcement() -> None:
    """Crossing and negative quantile outputs must be clamped and non-decreasing."""
    crossed = {
        "p10": -5.0,
        "p20": 18.0,
        "p30": 12.0,
        "p40": 25.0,
        "p50": 21.0,
        "p60": 30.0,
        "p70": 29.5,
        "p80": 40.0,
        "p90": 38.0,
    }
    fixed = enforce_monotonic_quantiles(crossed)
    vals = [fixed[k] for k in QUANTILE_KEYS]
    assert vals[0] >= 0.0
    assert all(vals[i] <= vals[i + 1] for i in range(len(vals) - 1))


def test_portable_predictor_matches_sklearn_and_sagemaker_handler(tmp_path: Path) -> None:
    """Verify portable NumPy bundle matches sklearn (<1e-5) and works via inference.py."""
    daily_df = _make_synthetic_daily_df(n_open_days=85)
    feature_df = LeakageFreeFeatureBuilder().build_training_frame(daily_df)
    split_idx = int(len(feature_df) * 0.75)
    train_df = feature_df.iloc[:split_idx].reset_index(drop=True)
    test_df = feature_df.iloc[split_idx:].reset_index(drop=True)

    cfg = PipelineConfig(newsvendor_defaults=NewsvendorDefaults())
    from ml.src.etl import ProductSummary

    summaries = (
        ProductSummary(0, "TRADITIONAL BAGUETTE", 1.20, 5000.0, 4100.0, 85),
        ProductSummary(1, "CROISSANT", 1.10, 3000.0, 2700.0, 85),
    )

    forecaster = QuantileDemandForecaster(cfg).fit(train_df, summaries)
    bundle_dir = tmp_path / "bundle"
    forecaster.export_portable_bundle(bundle_dir)

    portable = PortableQuantilePredictor.from_directory(bundle_dir)
    x_test = test_df.loc[:, list(FEATURE_COLUMNS)].to_numpy(dtype=np.float64)
    sklearn_raw = forecaster.predict_raw_sklearn(x_test)
    portable_raw = portable.predict_raw_batch(x_test)

    for q_key in QUANTILE_KEYS:
        max_diff = float(np.max(np.abs(sklearn_raw[q_key] - portable_raw[q_key])))
        assert max_diff < 1e-5

    tar_path = package_sagemaker_model(
        bundle_dir=bundle_dir,
        inference_script_path=Path("ml/sagemaker/inference.py"),
        output_tar_path=tmp_path / "model.tar.gz",
    )
    assert tar_path.exists()

    extract_dir = tmp_path / "extracted_model"
    with tarfile.open(tar_path, "r:gz") as tar:
        tar.extractall(extract_dir, filter="data")

    assert (extract_dir / "code" / "inference.py").exists()
    loaded_model = sm_inference.model_fn(str(extract_dir))

    sample_features = {col: float(test_df.iloc[0][col]) for col in FEATURE_COLUMNS}
    req_body = json.dumps({"product_id": int(sample_features["product_id"]), "features": sample_features})

    parsed_in = sm_inference.input_fn(req_body, "application/json")
    raw_out = sm_inference.predict_fn(parsed_in, loaded_model)
    resp_json = sm_inference.output_fn(raw_out, "application/json")
    resp = json.loads(resp_json)

    assert resp["model_version"] == cfg.model_version
    assert len(resp["top_drivers"]) == 3
    assert resp["inference_ms"] >= 0.0
    q_vals = [resp["quantiles"][k] for k in QUANTILE_KEYS]
    assert all(v >= 0.0 for v in q_vals)
    assert all(q_vals[i] <= q_vals[i + 1] for i in range(len(q_vals) - 1))

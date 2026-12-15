"""Exhaustive domain unit tests for NewsvendorOptimizer, strategies, and feature builder."""

from __future__ import annotations

import pytest

from backend.src.domain.entities import ProductionParameters, QuantileForecast
from backend.src.domain.exceptions import DomainValidationError
from backend.src.domain.feature_builder import FEATURE_COLUMNS, DomainFeatureBuilder
from backend.src.domain.newsvendor import NewsvendorOptimizer
from backend.src.domain.strategies import StrategyFactory


def _sample_forecast() -> QuantileForecast:
    return QuantileForecast(
        p10=100.0,
        p20=120.0,
        p30=140.0,
        p40=160.0,
        p50=180.0,
        p60=200.0,
        p70=220.0,
        p80=240.0,
        p90=260.0,
    )


def test_critical_fractile_with_and_without_salvage() -> None:
    optimizer = NewsvendorOptimizer()
    assert optimizer.compute_critical_fractile(10.0, 4.0, 0.0) == pytest.approx(0.60)
    assert optimizer.compute_critical_fractile(10.0, 4.0, 1.0) == pytest.approx(6.0 / 9.0)


def test_economic_validation_rejects_invalid_margins() -> None:
    with pytest.raises(DomainValidationError):
        ProductionParameters("BAGUETTE", "2026-01-10", unit_price=1.0, unit_cost=1.0, salvage_value=0.0)
    with pytest.raises(DomainValidationError):
        ProductionParameters("BAGUETTE", "2026-01-10", unit_price=1.0, unit_cost=1.2, salvage_value=0.0)
    with pytest.raises(DomainValidationError):
        ProductionParameters("BAGUETTE", "2026-01-10", unit_price=2.0, unit_cost=0.5, salvage_value=0.8)
    with pytest.raises(DomainValidationError):
        ProductionParameters("BAGUETTE", "2026-01-10", unit_price=2.0, unit_cost=0.5, salvage_value=-0.1)


def test_quantile_monotonicity_enforcement() -> None:
    raw = {
        "p10": -4.0,
        "p20": 50.0,
        "p30": 42.0,
        "p40": 60.0,
        "p50": 58.0,
        "p60": 80.0,
        "p70": 75.0,
        "p80": 95.0,
        "p90": 90.0,
    }
    forecast = QuantileForecast.from_raw_mapping(raw)
    vals = forecast.as_tuple()
    assert vals[0] == 0.0
    assert all(vals[i] <= vals[i + 1] for i in range(len(vals) - 1))


def test_newsvendor_optimal_vs_waste_guard_strategy() -> None:
    optimizer = NewsvendorOptimizer()
    forecast = _sample_forecast()

    # High margin -> q* = (2.0 - 0.5) / 2.0 = 0.75
    params_opt = ProductionParameters(
        product_article="TRADITIONAL BAGUETTE",
        target_date="2026-01-10",
        unit_price=2.0,
        unit_cost=0.5,
        salvage_value=0.0,
        strategy="newsvendor_optimal",
    )
    params_guard = ProductionParameters(
        product_article="TRADITIONAL BAGUETTE",
        target_date="2026-01-10",
        unit_price=2.0,
        unit_cost=0.5,
        salvage_value=0.0,
        strategy="waste_guard",
    )

    res_opt = optimizer.optimize(params_opt, forecast, baseline_naive_quantity=250)
    res_guard = optimizer.optimize(params_guard, forecast, baseline_naive_quantity=250)

    assert res_opt.critical_fractile == pytest.approx(0.75)
    assert res_opt.effective_quantile == pytest.approx(0.75)
    assert res_opt.recommended_quantity == 230
    assert res_opt.stockout_probability_pct == pytest.approx(25.0)

    assert res_guard.critical_fractile == pytest.approx(0.75)
    assert res_guard.effective_quantile == pytest.approx(0.65)
    assert res_guard.recommended_quantity == 210
    assert res_guard.estimated_waste_reduction_units > res_opt.estimated_waste_reduction_units

    with pytest.raises(DomainValidationError):
        StrategyFactory.get("nonexistent_policy")


def test_sensitivity_curve_peaks_near_critical_fractile() -> None:
    optimizer = NewsvendorOptimizer()
    forecast = _sample_forecast()
    params = ProductionParameters(
        product_article="CROISSANT",
        target_date="2026-01-10",
        unit_price=1.20,
        unit_cost=0.48,
        salvage_value=0.0,
        strategy="newsvendor_optimal",
    )
    curve = optimizer.build_sensitivity_curve(params, forecast)
    assert len(curve) == 9
    best_point = max(curve, key=lambda pt: pt.expected_profit)
    # q* = 0.60 -> expected profit over uniform discrete P10..P90 peaks at 0.60
    assert best_point.quantile == pytest.approx(0.60)


def test_domain_feature_builder_produces_all_16_features() -> None:
    history = [float(100 + i) for i in range(28)]
    feats = DomainFeatureBuilder.build_features(history, target_date="2022-10-01", product_id=0)
    assert tuple(feats.keys()) == FEATURE_COLUMNS
    assert feats["lag_1"] == pytest.approx(127.0)
    assert feats["lag_7"] == pytest.approx(121.0)
    assert feats["is_weekend"] == pytest.approx(1.0)

    with pytest.raises(DomainValidationError):
        DomainFeatureBuilder.build_features(history[:10], target_date="2022-10-01", product_id=0)

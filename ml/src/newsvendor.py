"""Pure deterministic Newsvendor mathematics and daily economic evaluation."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

QUANTILE_LEVELS: tuple[float, ...] = (0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90)
QUANTILE_KEYS: tuple[str, ...] = tuple(f"p{round(q * 100)}" for q in QUANTILE_LEVELS)


@dataclass(frozen=True)
class DailyEconomicOutcome:
    """Deterministic economic result for a single day's production decision."""

    produced: int
    actual_demand: float
    sold_units: float
    waste_units: float
    shortage_units: float
    revenue: float
    production_cost: float
    salvage_revenue: float
    net_profit: float
    waste_cost: float
    opportunity_cost: float


def _validate_economics(unit_price: float, unit_cost: float, salvage_value: float) -> None:
    """Validate economic invariants p > c >= s >= 0."""
    values = (unit_price, unit_cost, salvage_value)
    if any(not math.isfinite(v) for v in values):
        raise ValueError("Economic parameters must be finite numbers.")
    if salvage_value < 0.0:
        raise ValueError("salvage_value must be non-negative.")
    if unit_cost < salvage_value:
        raise ValueError("unit_cost must be greater than or equal to salvage_value.")
    if unit_price <= unit_cost:
        raise ValueError("unit_price must be strictly greater than unit_cost.")


def critical_fractile(
    unit_price: float,
    unit_cost: float,
    salvage_value: float = 0.0,
) -> float:
    """Compute critical fractile q* = c_u / (c_u + c_o) = (p - c) / (p - s)."""
    _validate_economics(unit_price=unit_price, unit_cost=unit_cost, salvage_value=salvage_value)
    underage_cost = unit_price - unit_cost
    overage_cost = unit_cost - salvage_value
    return underage_cost / (underage_cost + overage_cost)


def enforce_monotonic_quantiles(quantiles: Mapping[str, float]) -> dict[str, float]:
    """Clamp quantiles to >= 0 and enforce non-decreasing monotonicity P10 <= ... <= P90."""
    normalized = {str(k).strip().lower(): float(v) for k, v in quantiles.items()}
    missing = [key for key in QUANTILE_KEYS if key not in normalized]
    if missing:
        raise ValueError(f"Missing required quantile keys: {missing}")

    ordered_vals = [normalized[key] for key in QUANTILE_KEYS]
    if any(not math.isfinite(val) for val in ordered_vals):
        raise ValueError("All quantile predictions must be finite numbers.")

    non_negative = np.maximum(np.asarray(ordered_vals, dtype="float64"), 0.0)
    monotonic = np.maximum.accumulate(non_negative)
    return {key: float(val) for key, val in zip(QUANTILE_KEYS, monotonic)}


def interpolate_optimal_quantity(quantiles: Mapping[str, float], target_q: float) -> int:
    """Linearly interpolate quantile predictions at target_q and round to optimal integer units."""
    if not math.isfinite(target_q) or not (0.0 < target_q < 1.0):
        raise ValueError("target_q must be strictly between 0 and 1.")

    clean = enforce_monotonic_quantiles(quantiles)
    q_values = np.asarray([clean[key] for key in QUANTILE_KEYS], dtype="float64")
    q_grid = np.asarray(QUANTILE_LEVELS, dtype="float64")

    if target_q < q_grid[0]:
        # Scale smoothly from 0 at quantile 0.0 to p10 at quantile 0.10.
        interpolated = float(q_values[0]) * (target_q / float(q_grid[0]))
    elif target_q > q_grid[-1]:
        # Extrapolate conservatively above P90 using the upper tail slope (P80 -> P90).
        upper_slope = (float(q_values[-1]) - float(q_values[-2])) / 0.10
        interpolated = float(q_values[-1]) + upper_slope * (target_q - float(q_grid[-1]))
    else:
        interpolated = float(np.interp(target_q, q_grid, q_values))

    return max(0, round(interpolated))


def evaluate_daily_economics(
    produced: int,
    actual_demand: float,
    unit_price: float,
    unit_cost: float,
    salvage_value: float = 0.0,
) -> DailyEconomicOutcome:
    """Evaluate realized daily profit, waste, and stockout shortage for a production quantity."""
    if produced < 0:
        raise ValueError("produced quantity must be non-negative.")
    if not math.isfinite(actual_demand) or actual_demand < 0.0:
        raise ValueError("actual_demand must be finite and non-negative.")
    _validate_economics(unit_price=unit_price, unit_cost=unit_cost, salvage_value=salvage_value)

    produced_f = float(produced)
    demand_f = float(actual_demand)

    sold_units = min(produced_f, demand_f)
    waste_units = max(0.0, produced_f - demand_f)
    shortage_units = max(0.0, demand_f - produced_f)

    revenue = sold_units * unit_price
    salvage_revenue = waste_units * salvage_value
    production_cost = produced_f * unit_cost
    net_profit = revenue + salvage_revenue - production_cost

    waste_cost = waste_units * (unit_cost - salvage_value)
    opportunity_cost = shortage_units * (unit_price - unit_cost)

    return DailyEconomicOutcome(
        produced=produced,
        actual_demand=demand_f,
        sold_units=sold_units,
        waste_units=waste_units,
        shortage_units=shortage_units,
        revenue=revenue,
        production_cost=production_cost,
        salvage_revenue=salvage_revenue,
        net_profit=net_profit,
        waste_cost=waste_cost,
        opportunity_cost=opportunity_cost,
    )

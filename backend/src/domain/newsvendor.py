"""Pure deterministic Newsvendor optimization and economic evaluation service."""

from __future__ import annotations

import math

from backend.src.domain.entities import (
    QUANTILE_LEVELS,
    ActualOutcome,
    OptimizationResult,
    ProductionParameters,
    QuantileForecast,
    SensitivityPoint,
)
from backend.src.domain.exceptions import DomainValidationError
from backend.src.domain.strategies import StrategyFactory


class NewsvendorOptimizer:
    """Deterministic Newsvendor calculator operating exclusively on pure Python primitives."""

    @staticmethod
    def compute_critical_fractile(
        unit_price: float,
        unit_cost: float,
        salvage_value: float = 0.0,
    ) -> float:
        """Compute q* = c_u / (c_u + c_o) = (p - c) / (p - s)."""
        if any(not math.isfinite(v) for v in (unit_price, unit_cost, salvage_value)):
            raise DomainValidationError("Economic parameters must be finite numbers.")
        if salvage_value < 0.0:
            raise DomainValidationError("salvage_value must be non-negative.")
        if unit_cost < salvage_value:
            raise DomainValidationError("unit_cost must be greater than or equal to salvage_value.")
        if unit_price <= unit_cost:
            raise DomainValidationError("unit_price must be strictly greater than unit_cost.")

        underage_cost = unit_price - unit_cost
        overage_cost = unit_cost - salvage_value
        return underage_cost / (underage_cost + overage_cost)

    @staticmethod
    def interpolate_quantity(forecast: QuantileForecast, target_q: float) -> int:
        """Linearly interpolate quantile forecast at target_q and round to integer units."""
        if not math.isfinite(target_q) or not (0.0 < target_q < 1.0):
            raise DomainValidationError("target_q must be strictly between 0 and 1.")

        q_vals = forecast.as_tuple()
        q_grid = QUANTILE_LEVELS

        if target_q <= q_grid[0]:
            interpolated = q_vals[0] * (target_q / q_grid[0])
        elif target_q >= q_grid[-1]:
            upper_slope = (q_vals[-1] - q_vals[-2]) / 0.10
            interpolated = q_vals[-1] + upper_slope * (target_q - q_grid[-1])
        else:
            interpolated = q_vals[-1]
            for idx in range(len(q_grid) - 1):
                q_low = q_grid[idx]
                q_high = q_grid[idx + 1]
                if q_low <= target_q <= q_high:
                    weight = (target_q - q_low) / (q_high - q_low)
                    interpolated = q_vals[idx] + weight * (q_vals[idx + 1] - q_vals[idx])
                    break

        return max(0, round(interpolated))

    @staticmethod
    def evaluate_profit(
        produced: int,
        demand: float,
        unit_price: float,
        unit_cost: float,
        salvage_value: float = 0.0,
    ) -> tuple[float, float, float]:
        """Return (net_profit, waste_units, shortage_units) for produced vs. realized demand."""
        if produced < 0:
            raise DomainValidationError("produced quantity cannot be negative.")
        if not math.isfinite(demand) or demand < 0.0:
            raise DomainValidationError("demand must be finite and non-negative.")

        produced_f = float(produced)
        sold = min(produced_f, demand)
        waste = max(0.0, produced_f - demand)
        shortage = max(0.0, demand - produced_f)
        net_profit = (sold * unit_price) + (waste * salvage_value) - (produced_f * unit_cost)
        return net_profit, waste, shortage

    def optimize(
        self,
        params: ProductionParameters,
        forecast: QuantileForecast,
        baseline_naive_quantity: int,
    ) -> OptimizationResult:
        """Compute optimal quantity, economic margins, and expected waste reduction."""
        underage = params.unit_price - params.unit_cost
        overage = params.unit_cost - params.salvage_value
        q_star = self.compute_critical_fractile(
            unit_price=params.unit_price,
            unit_cost=params.unit_cost,
            salvage_value=params.salvage_value,
        )

        policy = StrategyFactory.get(params.strategy)
        effective_q = policy.select_target_quantile(q_star)
        recommended_qty = self.interpolate_quantity(forecast, effective_q)

        profit_at_p50, _, _ = self.evaluate_profit(
            produced=recommended_qty,
            demand=forecast.p50,
            unit_price=params.unit_price,
            unit_cost=params.unit_cost,
            salvage_value=params.salvage_value,
        )

        demand_scenarios = forecast.as_tuple()
        baseline_qty = max(0, baseline_naive_quantity)
        base_expected_waste = sum(max(0.0, baseline_qty - d) for d in demand_scenarios) / len(
            demand_scenarios
        )
        opt_expected_waste = sum(max(0.0, recommended_qty - d) for d in demand_scenarios) / len(
            demand_scenarios
        )
        waste_reduction = base_expected_waste - opt_expected_waste

        return OptimizationResult(
            strategy=params.strategy,
            recommended_quantity=recommended_qty,
            critical_fractile=round(q_star, 4),
            effective_quantile=round(effective_q, 4),
            stockout_probability_pct=round((1.0 - effective_q) * 100.0, 2),
            expected_underage_cost_unit=round(underage, 4),
            expected_overage_cost_unit=round(overage, 4),
            expected_profit_at_p50=round(profit_at_p50, 2),
            baseline_naive_quantity=baseline_qty,
            estimated_waste_reduction_units=round(waste_reduction, 2),
        )

    def build_sensitivity_curve(
        self,
        params: ProductionParameters,
        forecast: QuantileForecast,
    ) -> list[SensitivityPoint]:
        """Evaluate expected profit and waste across P10..P90 candidate quantities."""
        demand_scenarios = forecast.as_tuple()
        n_scenarios = len(demand_scenarios)
        curve: list[SensitivityPoint] = []

        for q_level in QUANTILE_LEVELS:
            candidate_qty = self.interpolate_quantity(forecast, q_level)
            total_profit = 0.0
            total_waste = 0.0
            for scenario_demand in demand_scenarios:
                profit, waste, _ = self.evaluate_profit(
                    produced=candidate_qty,
                    demand=scenario_demand,
                    unit_price=params.unit_price,
                    unit_cost=params.unit_cost,
                    salvage_value=params.salvage_value,
                )
                total_profit += profit
                total_waste += waste

            curve.append(
                SensitivityPoint(
                    quantile=round(q_level, 2),
                    quantity=candidate_qty,
                    expected_profit=round(total_profit / n_scenarios, 2),
                    stockout_probability_pct=round((1.0 - q_level) * 100.0, 2),
                    expected_waste_units=round(total_waste / n_scenarios, 2),
                )
            )
        return curve

    def evaluate_actual_outcome(
        self,
        recommended_quantity: int,
        baseline_naive_quantity: int,
        actual_sold_units: float,
        unit_price: float,
        unit_cost: float,
        salvage_value: float,
        recorded_at: str,
    ) -> ActualOutcome:
        """Compute realized profit and waste vs. naive baseline upon closing day sales."""
        if not math.isfinite(actual_sold_units) or actual_sold_units < 0.0:
            raise DomainValidationError("actual_sold_units must be finite and non-negative.")

        opt_profit, opt_waste, opt_shortage = self.evaluate_profit(
            produced=recommended_quantity,
            demand=actual_sold_units,
            unit_price=unit_price,
            unit_cost=unit_cost,
            salvage_value=salvage_value,
        )
        naive_profit, naive_waste, _ = self.evaluate_profit(
            produced=baseline_naive_quantity,
            demand=actual_sold_units,
            unit_price=unit_price,
            unit_cost=unit_cost,
            salvage_value=salvage_value,
        )

        return ActualOutcome(
            actual_sold_units=round(actual_sold_units, 2),
            recorded_at=recorded_at,
            actual_net_profit_eur=round(opt_profit, 2),
            actual_waste_units=round(opt_waste, 2),
            actual_stockout_units=round(opt_shortage, 2),
            naive_net_profit_eur=round(naive_profit, 2),
            naive_waste_units=round(naive_waste, 2),
            realized_savings_vs_naive_eur=round(opt_profit - naive_profit, 2),
            realized_waste_reduction_units=round(naive_waste - opt_waste, 2),
        )

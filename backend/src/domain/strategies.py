"""Strategy pattern for Newsvendor production policies (Open/Closed Principle)."""

from __future__ import annotations

from typing import ClassVar, Protocol

from backend.src.domain.entities import StrategyName
from backend.src.domain.exceptions import DomainValidationError


class OptimizationStrategy(Protocol):
    """Policy interface determining the effective target quantile from critical fractile."""

    @property
    def name(self) -> StrategyName:
        """Canonical strategy identifier."""
        ...

    def select_target_quantile(self, critical_fractile: float) -> float:
        """Map theoretical critical fractile q* to policy target quantile in (0, 1)."""
        ...


class NewsvendorOptimalStrategy:
    """Unconstrained profit-maximizing Newsvendor policy using exact q*."""

    @property
    def name(self) -> StrategyName:
        return "newsvendor_optimal"

    def select_target_quantile(self, critical_fractile: float) -> float:
        return critical_fractile


class WasteGuardStrategy:
    """Conservative low-waste policy capping target quantile at min(q*, 0.65)."""

    MAX_QUANTILE: float = 0.65

    @property
    def name(self) -> StrategyName:
        return "waste_guard"

    def select_target_quantile(self, critical_fractile: float) -> float:
        return min(critical_fractile, self.MAX_QUANTILE)


class StrategyFactory:
    """Open/Closed registry resolving optimization policies by name."""

    _STRATEGIES: ClassVar[dict[str, OptimizationStrategy]] = {
        "newsvendor_optimal": NewsvendorOptimalStrategy(),
        "waste_guard": WasteGuardStrategy(),
    }

    @classmethod
    def get(cls, strategy_name: str) -> OptimizationStrategy:
        """Resolve an optimization strategy or raise DomainValidationError."""
        strategy = cls._STRATEGIES.get(strategy_name)
        if strategy is None:
            allowed = sorted(cls._STRATEGIES)
            raise DomainValidationError(
                f"Unknown optimization strategy '{strategy_name}'. Allowed: {allowed}"
            )
        return strategy

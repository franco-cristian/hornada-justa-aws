"""Centralized immutable configuration for the Hornada Justa ML pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

TARGET_QUANTILES: tuple[float, ...] = (0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90)

EXCLUDED_ARTICLES: frozenset[str] = frozenset(
    {
        "COUPE",
        "DIVERS BOULANGERIE",
        "DIVERS PATISSERIE",
        "DIVERS VIENNOISERIE",
        "DIVERS CONFISERIE",
        "DIVERS SANDWICHS",
        "BOISSON 33CL",
        "EAU",
        "THE",
        "CAFE",
    }
)


@dataclass(frozen=True)
class NewsvendorDefaults:
    """Default economic parameters for artisanal bakery products."""

    default_cost_ratio: float = 0.40
    default_salvage_ratio: float = 0.0

    def __post_init__(self) -> None:
        if not (0.0 < self.default_cost_ratio < 1.0):
            raise ValueError("default_cost_ratio must be strictly between 0 and 1.")
        if not (0.0 <= self.default_salvage_ratio < self.default_cost_ratio):
            raise ValueError("default_salvage_ratio must satisfy 0 <= salvage < cost_ratio.")


@dataclass(frozen=True)
class PipelineConfig:
    """Immutable configuration governing ETL, feature engineering, training, and backtest."""

    raw_csv_path: Path = Path("ml/data/raw/bakery_sales.csv")
    processed_dir: Path = Path("ml/data/processed")
    sagemaker_dir: Path = Path("ml/sagemaker")
    quantiles: tuple[float, ...] = TARGET_QUANTILES
    excluded_articles: frozenset[str] = EXCLUDED_ARTICLES
    min_unit_price: float = 0.50
    top_n_products: int = 5
    test_horizon_days: int = 56
    recent_history_days: int = 28
    random_state: int = 42
    model_version: str = "1.0.0"
    newsvendor_defaults: NewsvendorDefaults = field(default_factory=NewsvendorDefaults)

    def __post_init__(self) -> None:
        if self.top_n_products < 1:
            raise ValueError("top_n_products must be at least 1.")
        if self.test_horizon_days < 1:
            raise ValueError("test_horizon_days must be at least 1.")
        if self.min_unit_price < 0.0:
            raise ValueError("min_unit_price must be non-negative.")

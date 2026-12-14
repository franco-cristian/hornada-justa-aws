"""Pure Python feature builder aligned 1:1 with ml/src/features.py and SageMaker inference."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from datetime import date

from backend.src.domain.exceptions import DomainValidationError

FEATURE_COLUMNS: tuple[str, ...] = (
    "product_id",
    "lag_1",
    "lag_7",
    "lag_14",
    "rolling_mean_7",
    "rolling_std_7",
    "rolling_mean_28",
    "rolling_max_7",
    "day_of_week",
    "is_weekend",
    "day_of_month",
    "month",
    "sin_dow",
    "cos_dow",
    "sin_month",
    "cos_month",
)

MIN_HISTORY_DAYS: int = 28


class DomainFeatureBuilder:
    """Constructs the exact 16-feature payload expected by hornada-justa-quantile-endpoint."""

    @staticmethod
    def build_features(
        recent_quantities: Sequence[float],
        target_date: str,
        product_id: int,
    ) -> dict[str, float]:
        """Build strictly past-only features using Python stdlib aligned with ml/src/features.py."""
        if len(recent_quantities) < MIN_HISTORY_DAYS:
            raise DomainValidationError(
                f"At least {MIN_HISTORY_DAYS} prior open-day observations are required; "
                f"received {len(recent_quantities)}."
            )

        history = [float(val) for val in recent_quantities]
        if any(not math.isfinite(val) or val < 0.0 for val in history):
            raise DomainValidationError("recent_history values must be finite and non-negative.")

        try:
            dt = date.fromisoformat(target_date)
        except ValueError as exc:
            raise DomainValidationError(f"Invalid ISO target_date '{target_date}'.") from exc

        window_7 = history[-7:]
        window_28 = history[-28:]

        dow = float(dt.weekday())
        day_of_month = float(dt.day)
        month = float(dt.month)
        is_weekend = 1.0 if dt.weekday() >= 5 else 0.0

        dow_angle = 2.0 * math.pi * dow / 7.0
        month_angle = 2.0 * math.pi * (month - 1.0) / 12.0

        features = {
            "product_id": float(product_id),
            "lag_1": history[-1],
            "lag_7": history[-7],
            "lag_14": history[-14],
            "rolling_mean_7": statistics.fmean(window_7),
            "rolling_std_7": statistics.pstdev(window_7),
            "rolling_mean_28": statistics.fmean(window_28),
            "rolling_max_7": max(window_7),
            "day_of_week": dow,
            "is_weekend": is_weekend,
            "day_of_month": day_of_month,
            "month": month,
            "sin_dow": math.sin(dow_angle),
            "cos_dow": math.cos(dow_angle),
            "sin_month": math.sin(month_angle),
            "cos_month": math.cos(month_angle),
        }
        return {col: float(features[col]) for col in FEATURE_COLUMNS}

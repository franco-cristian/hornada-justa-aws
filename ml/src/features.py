"""Leakage-free temporal feature engineering shared by training and live inference."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date, datetime

import numpy as np
import pandas as pd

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


def _compute_calendar_dict(target_dt: date | datetime | pd.Timestamp) -> dict[str, float]:
    """Compute calendar and cyclical features for a single target date."""
    if isinstance(target_dt, pd.Timestamp | datetime):
        dt_date = target_dt.date()
    else:
        dt_date = target_dt

    dow = float(dt_date.weekday())
    day_of_month = float(dt_date.day)
    month = float(dt_date.month)
    is_weekend = 1.0 if dt_date.weekday() >= 5 else 0.0

    dow_angle = 2.0 * math.pi * dow / 7.0
    month_angle = 2.0 * math.pi * (month - 1.0) / 12.0

    return {
        "day_of_week": dow,
        "is_weekend": is_weekend,
        "day_of_month": day_of_month,
        "month": month,
        "sin_dow": math.sin(dow_angle),
        "cos_dow": math.cos(dow_angle),
        "sin_month": math.sin(month_angle),
        "cos_month": math.cos(month_angle),
    }


class LeakageFreeFeatureBuilder:
    """Builds strictly past-only features (<= t-1) plus target-day calendar features."""

    FEATURE_COLUMNS: tuple[str, ...] = FEATURE_COLUMNS

    def build_training_frame(self, daily_df: pd.DataFrame) -> pd.DataFrame:
        """Build complete feature matrix and target column across all products without leakage."""
        required = {"date", "product_id", "article", "quantity", "unit_price"}
        missing = required - set(daily_df.columns)
        if missing:
            raise ValueError(f"daily_df missing required columns: {sorted(missing)}")

        product_frames: list[pd.DataFrame] = []
        for product_id, grp in daily_df.groupby("product_id", sort=True):
            ordered = grp.sort_values("date").reset_index(drop=True)
            features_df = self._build_for_single_product(ordered, int(product_id))
            product_frames.append(features_df)

        combined = (
            pd.concat(product_frames, ignore_index=True)
            .sort_values(["date", "product_id"])
            .reset_index(drop=True)
        )
        return combined

    def _build_for_single_product(self, ordered_df: pd.DataFrame, product_id: int) -> pd.DataFrame:
        """Compute lagged and rolling features strictly from shifted series (<= t-1)."""
        qty = ordered_df["quantity"].astype("float64")
        shifted_1 = qty.shift(1)

        df = ordered_df[["date", "product_id", "article", "quantity", "unit_price"]].copy()
        df["product_id"] = float(product_id)
        df["lag_1"] = qty.shift(1)
        df["lag_7"] = qty.shift(7)
        df["lag_14"] = qty.shift(14)

        df["rolling_mean_7"] = shifted_1.rolling(window=7, min_periods=7).mean()
        df["rolling_std_7"] = shifted_1.rolling(window=7, min_periods=7).std(ddof=0)
        df["rolling_mean_28"] = shifted_1.rolling(window=28, min_periods=28).mean()
        df["rolling_max_7"] = shifted_1.rolling(window=7, min_periods=7).max()

        dates = pd.to_datetime(df["date"])
        dow = dates.dt.dayofweek.astype("float64")
        month = dates.dt.month.astype("float64")
        dow_angle = 2.0 * np.pi * dow / 7.0
        month_angle = 2.0 * np.pi * (month - 1.0) / 12.0

        df["day_of_week"] = dow
        df["is_weekend"] = (dow >= 5.0).astype("float64")
        df["day_of_month"] = dates.dt.day.astype("float64")
        df["month"] = month
        df["sin_dow"] = np.sin(dow_angle)
        df["cos_dow"] = np.cos(dow_angle)
        df["sin_month"] = np.sin(month_angle)
        df["cos_month"] = np.cos(month_angle)

        # Drop initial warm-up rows lacking 28 prior open days.
        valid = df.dropna(subset=list(FEATURE_COLUMNS)).reset_index(drop=True)
        return valid

    def build_inference_features(
        self,
        recent_quantities: Sequence[float],
        target_date: date | datetime | str,
        product_id: int,
    ) -> dict[str, float]:
        """Build exact inference feature dictionary from chronological sales ending at t-1."""
        if len(recent_quantities) < MIN_HISTORY_DAYS:
            raise ValueError(
                f"At least {MIN_HISTORY_DAYS} prior open-day observations are required; "
                f"received {len(recent_quantities)}."
            )

        parsed_date = (
            date.fromisoformat(target_date)
            if isinstance(target_date, str)
            else target_date
        )
        history = np.asarray(recent_quantities, dtype="float64")
        if np.any(np.isnan(history)) or np.any(history < 0.0):
            raise ValueError("recent_quantities must contain finite non-negative numbers.")

        window_7 = history[-7:]
        window_28 = history[-28:]

        features: dict[str, float] = {
            "product_id": float(product_id),
            "lag_1": float(history[-1]),
            "lag_7": float(history[-7]),
            "lag_14": float(history[-14]),
            "rolling_mean_7": float(np.mean(window_7)),
            "rolling_std_7": float(np.std(window_7, ddof=0)),
            "rolling_mean_28": float(np.mean(window_28)),
            "rolling_max_7": float(np.max(window_7)),
        }
        features.update(_compute_calendar_dict(parsed_date))
        return {col: float(features[col]) for col in FEATURE_COLUMNS}

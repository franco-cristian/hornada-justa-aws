"""ETL module: loading, cleaning, and open-day demand aggregation for French Bakery Sales."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from ml.src.config import PipelineConfig

_NON_NUMERIC_PRICE_RE = re.compile(r"[^\d,.\-]")


def parse_european_price(raw_value: object) -> float:
    """Parse a European-formatted euro price string (e.g. '1,20 €') into float."""
    if isinstance(raw_value, (int, float)) and not isinstance(raw_value, bool):
        return float(raw_value)
    token = str(raw_value).strip().replace('"', "").replace("'", "")
    token = token.replace("€", "").replace("\xa0", "").replace(" ", "")
    token = _NON_NUMERIC_PRICE_RE.sub("", token).replace(",", ".")
    if not token:
        raise ValueError(f"Unable to parse European price from value: {raw_value!r}")
    return float(token)


def clean_price_series(series: pd.Series) -> pd.Series:
    """Vectorized parsing of European currency strings into float64."""
    if pd.api.types.is_numeric_dtype(series):
        return series.astype("float64")
    cleaned = (
        series.astype("string")
        .str.strip()
        .str.replace('"', "", regex=False)
        .str.replace("'", "", regex=False)
        .str.replace("€", "", regex=False)
        .str.replace("\xa0", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False)
    )
    return pd.to_numeric(cleaned, errors="coerce").astype("float64")


@dataclass(frozen=True)
class CleanedSalesData:
    """Validated transactions paired with the bakery's true open operating dates."""

    transactions: pd.DataFrame
    open_dates: pd.DatetimeIndex


@dataclass(frozen=True)
class ProductSummary:
    """Aggregated summary statistics for a Top-N baked product."""

    product_id: int
    article: str
    median_unit_price: float
    total_revenue: float
    total_units: float
    active_days: int


@dataclass(frozen=True)
class AggregatedDemandResult:
    """Daily open-day demand panel and metadata for Top-N products."""

    daily_df: pd.DataFrame
    product_summaries: tuple[ProductSummary, ...]
    open_dates: pd.DatetimeIndex


class BakeryDataLoader:
    """Loads and cleans raw bakery transaction CSV files."""

    REQUIRED_COLUMNS: frozenset[str] = frozenset(
        {"date", "time", "ticket_number", "article", "Quantity", "unit_price"}
    )

    def __init__(self, config: PipelineConfig | None = None) -> None:
        self._config = config or PipelineConfig()

    def load(self, csv_path: Path | None = None) -> CleanedSalesData:
        """Read raw CSV, infer true open dates, and filter valid baked-product sales."""
        source_path = csv_path or self._config.raw_csv_path
        if not source_path.exists():
            raise FileNotFoundError(f"Raw bakery dataset not found at: {source_path}")

        raw_df = pd.read_csv(source_path, encoding="utf-8")
        unnamed_cols = [col for col in raw_df.columns if str(col).startswith("Unnamed:")]
        if unnamed_cols:
            raw_df = raw_df.drop(columns=unnamed_cols)

        missing = self.REQUIRED_COLUMNS - set(raw_df.columns)
        if missing:
            raise ValueError(f"Missing required CSV columns: {sorted(missing)}")

        raw_df = raw_df.copy()
        raw_df["date"] = pd.to_datetime(raw_df["date"], format="%Y-%m-%d", errors="coerce").dt.normalize()
        raw_df["Quantity"] = pd.to_numeric(raw_df["Quantity"], errors="coerce").astype("float64")
        raw_df["unit_price"] = clean_price_series(raw_df["unit_price"])
        raw_df["article"] = raw_df["article"].astype("string").str.strip().str.upper()

        # Open days are determined from ALL valid tickets before article filtering,
        # ensuring bakery closure days are never treated as zero-demand days.
        valid_ticket_dates = raw_df.loc[
            raw_df["date"].notna() & raw_df["ticket_number"].notna(), "date"
        ].drop_duplicates()
        open_dates = pd.DatetimeIndex(valid_ticket_dates.sort_values().unique(), name="date")

        filtered = raw_df.loc[
            raw_df["date"].notna()
            & raw_df["article"].notna()
            & (raw_df["Quantity"] > 0.0)
            & (raw_df["unit_price"] >= self._config.min_unit_price)
            & (~raw_df["article"].isin(self._config.excluded_articles))
        ].copy()

        filtered["revenue"] = filtered["Quantity"] * filtered["unit_price"]
        return CleanedSalesData(transactions=filtered, open_dates=open_dates)


class DailyDemandAggregator:
    """Selects Top-N baked products by revenue and aggregates daily demand over open days."""

    def __init__(self, config: PipelineConfig | None = None) -> None:
        self._config = config or PipelineConfig()

    def aggregate(self, cleaned: CleanedSalesData) -> AggregatedDemandResult:
        """Aggregate daily sales for Top-N products, filling 0 only on open bakery days."""
        tx = cleaned.transactions
        if tx.empty:
            raise ValueError("No valid transactions remain after ETL filtering.")

        product_totals = (
            tx.groupby("article", as_index=False)
            .agg(
                total_revenue=("revenue", "sum"),
                total_units=("Quantity", "sum"),
                median_unit_price=("unit_price", "median"),
                active_days=("date", "nunique"),
            )
            .sort_values(["total_revenue", "total_units", "article"], ascending=[False, False, True])
            .head(self._config.top_n_products)
            .reset_index(drop=True)
        )

        top_articles = list(product_totals["article"])
        top_tx = tx.loc[tx["article"].isin(top_articles)]

        daily_sales = (
            top_tx.groupby(["article", "date"], as_index=False)
            .agg(quantity=("Quantity", "sum"))
        )

        price_map = dict(zip(product_totals["article"], product_totals["median_unit_price"]))
        frames: list[pd.DataFrame] = []
        summaries: list[ProductSummary] = []

        for idx, row in product_totals.iterrows():
            article = str(row["article"])
            product_id = int(idx)
            median_price = round(float(price_map[article]), 4)

            summaries.append(
                ProductSummary(
                    product_id=product_id,
                    article=article,
                    median_unit_price=median_price,
                    total_revenue=round(float(row["total_revenue"]), 2),
                    total_units=round(float(row["total_units"]), 2),
                    active_days=int(row["active_days"]),
                )
            )

            art_daily = daily_sales.loc[daily_sales["article"] == article, ["date", "quantity"]]
            reindexed = (
                art_daily.set_index("date")
                .reindex(cleaned.open_dates, fill_value=0.0)
                .rename_axis("date")
                .reset_index()
            )
            reindexed["product_id"] = product_id
            reindexed["article"] = article
            reindexed["unit_price"] = median_price
            frames.append(reindexed[["date", "product_id", "article", "quantity", "unit_price"]])

        daily_df = (
            pd.concat(frames, ignore_index=True)
            .sort_values(["product_id", "date"])
            .reset_index(drop=True)
        )
        return AggregatedDemandResult(
            daily_df=daily_df,
            product_summaries=tuple(summaries),
            open_dates=cleaned.open_dates,
        )

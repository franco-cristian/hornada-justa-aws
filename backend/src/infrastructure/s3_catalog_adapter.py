"""Amazon S3 artifact loader with in-memory TTL caching for catalog and backtest report."""

from __future__ import annotations

import json
import time
from typing import Any

import boto3

from backend.src.domain.exceptions import ProductNotFoundError


class S3ArtifactCatalogAdapter:
    """Loads product_catalog.json and backtest_report.json from S3 with warm-Lambda TTL cache."""

    def __init__(
        self,
        bucket_name: str,
        catalog_key: str = "reports/product_catalog.json",
        backtest_key: str = "reports/backtest_report.json",
        region_name: str = "us-east-2",
        cache_ttl_s: int = 300,
        s3_client: Any | None = None,
    ) -> None:
        self._bucket_name = bucket_name
        self._catalog_key = catalog_key
        self._backtest_key = backtest_key
        self._cache_ttl_s = max(0, cache_ttl_s)
        self._client = s3_client or boto3.client("s3", region_name=region_name)
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}

    def get_catalog(self) -> dict[str, Any]:
        """Return Top-5 product catalog JSON from S3 (cached)."""
        return self._get_cached_json(self._catalog_key)

    def get_backtest_report(self) -> dict[str, Any]:
        """Return walk-forward backtest report JSON from S3 (cached)."""
        return self._get_cached_json(self._backtest_key)

    def get_product(self, product_article: str) -> dict[str, Any]:
        """Lookup product entry case-insensitively or raise ProductNotFoundError."""
        normalized = product_article.strip().upper()
        catalog = self.get_catalog()
        for entry in catalog.get("products", []):
            if str(entry.get("article", "")).strip().upper() == normalized:
                return dict(entry)
        raise ProductNotFoundError(
            f"Product '{product_article}' was not found in the Top-5 bakery catalog."
        )

    def _get_cached_json(self, key: str) -> dict[str, Any]:
        now = time.monotonic()
        cached = self._cache.get(key)
        if cached is not None and (now - cached[0]) < self._cache_ttl_s:
            return cached[1]

        if not self._bucket_name:
            raise ValueError("ARTIFACTS_BUCKET_NAME environment variable is not configured.")

        response = self._client.get_object(Bucket=self._bucket_name, Key=key)
        payload: dict[str, Any] = json.loads(response["Body"].read().decode("utf-8"))
        self._cache[key] = (now, payload)
        return payload

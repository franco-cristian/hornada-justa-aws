"""Amazon SageMaker Serverless Inference adapter for us-east-2."""

from __future__ import annotations

import json
import time
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from backend.src.domain.entities import FeatureDriver, QuantileForecast
from backend.src.domain.exceptions import InferenceUnavailableError


class SageMakerServerlessAdapter:
    """Invokes hornada-justa-quantile-endpoint via sagemaker-runtime with cold-start tolerance."""

    def __init__(
        self,
        endpoint_name: str,
        region_name: str = "us-east-2",
        connect_timeout_s: int = 5,
        read_timeout_s: int = 25,
        runtime_client: Any | None = None,
    ) -> None:
        self._endpoint_name = endpoint_name
        self._client = runtime_client or boto3.client(
            "sagemaker-runtime",
            region_name=region_name,
            config=Config(
                connect_timeout=connect_timeout_s,
                read_timeout=read_timeout_s,
                retries={"max_attempts": 1, "mode": "standard"},
            ),
        )

    def predict_quantiles(
        self,
        product_id: int,
        features: dict[str, float],
    ) -> tuple[QuantileForecast, tuple[FeatureDriver, ...], float]:
        """Invoke SageMaker Serverless endpoint and return validated QuantileForecast & drivers."""
        payload = json.dumps({"product_id": product_id, "features": features}).encode("utf-8")
        start_ns = time.perf_counter_ns()
        last_exc: Exception | None = None

        for attempt in range(2):
            try:
                response = self._client.invoke_endpoint(
                    EndpointName=self._endpoint_name,
                    ContentType="application/json",
                    Accept="application/json",
                    Body=payload,
                )
                raw_body = response["Body"].read().decode("utf-8")
                parsed = json.loads(raw_body)
                elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 3)

                forecast = QuantileForecast.from_raw_mapping(parsed["quantiles"])
                drivers = tuple(
                    FeatureDriver(
                        feature=str(item["feature"]),
                        importance=float(item["importance"]),
                        value=float(item["value"]),
                    )
                    for item in parsed.get("top_drivers", [])
                )
                return forecast, drivers, elapsed_ms
            except (ClientError, BotoCoreError, KeyError, TypeError, ValueError) as exc:
                last_exc = exc
                if attempt == 0:
                    time.sleep(0.4)

        raise InferenceUnavailableError(
            f"SageMaker endpoint '{self._endpoint_name}' failed to return valid quantiles: {last_exc}"
        ) from last_exc

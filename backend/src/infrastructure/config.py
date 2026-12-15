"""Environment-driven settings for Hornada Justa AWS Serverless backend (us-east-2)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Immutable infrastructure configuration loaded from Lambda environment variables."""

    aws_region: str
    app_version: str
    sagemaker_endpoint_name: str
    sagemaker_connect_timeout_s: int
    sagemaker_read_timeout_s: int
    bedrock_model_id: str
    bedrock_fallback_model_id: str
    bedrock_timeout_s: int
    bedrock_max_tokens: int
    bedrock_temperature: float
    dynamodb_table_name: str
    artifacts_bucket_name: str
    product_catalog_key: str
    backtest_report_key: str
    catalog_cache_ttl_s: int
    cors_allow_origin: str

    @classmethod
    def from_env(cls) -> Settings:
        """Load runtime configuration from os.environ (confined strictly to infrastructure)."""
        return cls(
            aws_region=os.environ.get("AWS_REGION", "us-east-2"),
            app_version=os.environ.get("APP_VERSION", "1.0.0"),
            sagemaker_endpoint_name=os.environ.get(
                "SAGEMAKER_ENDPOINT_NAME", "hornada-justa-quantile-endpoint"
            ),
            sagemaker_connect_timeout_s=int(os.environ.get("SAGEMAKER_CONNECT_TIMEOUT_SECONDS", "5")),
            sagemaker_read_timeout_s=int(os.environ.get("SAGEMAKER_READ_TIMEOUT_SECONDS", "25")),
            bedrock_model_id=os.environ.get("BEDROCK_MODEL_ID", "zai.glm-4.7-flash"),
            bedrock_fallback_model_id=os.environ.get("BEDROCK_FALLBACK_MODEL_ID", "deepseek.v3.2"),
            bedrock_timeout_s=int(os.environ.get("BEDROCK_TIMEOUT_SECONDS", "10")),
            bedrock_max_tokens=int(os.environ.get("BEDROCK_MAX_TOKENS", "600")),
            bedrock_temperature=float(os.environ.get("BEDROCK_TEMPERATURE", "0.1")),
            dynamodb_table_name=os.environ.get("DYNAMODB_TABLE_NAME", "HornadaJustaDecisions"),
            artifacts_bucket_name=os.environ.get("ARTIFACTS_BUCKET_NAME", ""),
            product_catalog_key=os.environ.get(
                "PRODUCT_CATALOG_S3_KEY", "reports/product_catalog.json"
            ),
            backtest_report_key=os.environ.get(
                "BACKTEST_REPORT_S3_KEY", "reports/backtest_report.json"
            ),
            catalog_cache_ttl_s=int(os.environ.get("CATALOG_CACHE_TTL_SECONDS", "300")),
            cors_allow_origin=os.environ.get("CORS_ALLOW_ORIGIN", "*"),
        )

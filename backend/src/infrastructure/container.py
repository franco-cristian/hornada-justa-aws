"""Dependency Injection Composition Root for warm Lambda reuse."""

from __future__ import annotations

from dataclasses import dataclass

from backend.src.application.use_cases import (
    GenerateDecisionUseCase,
    GetBacktestReportUseCase,
    GetCatalogUseCase,
    ListDecisionsUseCase,
    RecordActualSalesUseCase,
    SimulateWhatIfUseCase,
)
from backend.src.domain.newsvendor import NewsvendorOptimizer
from backend.src.infrastructure.bedrock_adapter import BedrockConverseAdapter
from backend.src.infrastructure.config import Settings
from backend.src.infrastructure.dynamodb_repository import DynamoDBDecisionRepository
from backend.src.infrastructure.s3_catalog_adapter import S3ArtifactCatalogAdapter
from backend.src.infrastructure.sagemaker_adapter import SageMakerServerlessAdapter


@dataclass(frozen=True)
class Container:
    """Wires concrete AWS infrastructure adapters to pure application use cases."""

    settings: Settings
    generate_decision: GenerateDecisionUseCase
    simulate_what_if: SimulateWhatIfUseCase
    get_catalog: GetCatalogUseCase
    get_backtest_report: GetBacktestReportUseCase
    list_decisions: ListDecisionsUseCase
    record_actual_sales: RecordActualSalesUseCase

    @classmethod
    def build(cls, settings: Settings | None = None) -> Container:
        cfg = settings or Settings.from_env()
        optimizer = NewsvendorOptimizer()

        inference_adapter = SageMakerServerlessAdapter(
            endpoint_name=cfg.sagemaker_endpoint_name,
            region_name=cfg.aws_region,
            connect_timeout_s=cfg.sagemaker_connect_timeout_s,
            read_timeout_s=cfg.sagemaker_read_timeout_s,
        )
        narrator_adapter = BedrockConverseAdapter(
            model_id=cfg.bedrock_model_id,
            fallback_model_id=cfg.bedrock_fallback_model_id,
            region_name=cfg.aws_region,
            timeout_s=cfg.bedrock_timeout_s,
            max_tokens=cfg.bedrock_max_tokens,
            temperature=cfg.bedrock_temperature,
        )
        repository_adapter = DynamoDBDecisionRepository(
            table_name=cfg.dynamodb_table_name,
            region_name=cfg.aws_region,
        )
        catalog_adapter = S3ArtifactCatalogAdapter(
            bucket_name=cfg.artifacts_bucket_name,
            catalog_key=cfg.product_catalog_key,
            backtest_key=cfg.backtest_report_key,
            region_name=cfg.aws_region,
            cache_ttl_s=cfg.catalog_cache_ttl_s,
        )

        return cls(
            settings=cfg,
            generate_decision=GenerateDecisionUseCase(
                inference_port=inference_adapter,
                narrator_port=narrator_adapter,
                repository_port=repository_adapter,
                catalog_port=catalog_adapter,
                optimizer=optimizer,
            ),
            simulate_what_if=SimulateWhatIfUseCase(
                inference_port=inference_adapter,
                catalog_port=catalog_adapter,
                optimizer=optimizer,
            ),
            get_catalog=GetCatalogUseCase(catalog_port=catalog_adapter),
            get_backtest_report=GetBacktestReportUseCase(catalog_port=catalog_adapter),
            list_decisions=ListDecisionsUseCase(repository_port=repository_adapter),
            record_actual_sales=RecordActualSalesUseCase(
                repository_port=repository_adapter,
                optimizer=optimizer,
            ),
        )


_CONTAINER: Container | None = None


def get_container() -> Container:
    """Return cached DI container across warm Lambda invocations."""
    global _CONTAINER
    if _CONTAINER is None:
        _CONTAINER = Container.build()
    return _CONTAINER

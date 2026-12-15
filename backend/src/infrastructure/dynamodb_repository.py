"""Amazon DynamoDB Single-Table repository adapter for baking decisions."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from backend.src.domain.entities import (
    ActualOutcome,
    CopilotNarrative,
    DecisionRecord,
    DecisionTelemetry,
    FeatureDriver,
    QuantileForecast,
)
from backend.src.domain.exceptions import (
    DecisionAlreadyClosedError,
    DecisionNotFoundError,
)


def _to_ddb_value(value: Any) -> Any:
    """Recursively convert floats to Decimal for DynamoDB compatibility."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {str(k): _to_ddb_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_ddb_value(item) for item in value]
    return value


def _from_ddb_value(value: Any) -> Any:
    """Recursively convert DynamoDB Decimals back to float/int."""
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    if isinstance(value, dict):
        return {str(k): _from_ddb_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_ddb_value(item) for item in value]
    return value


class DynamoDBDecisionRepository:
    """Single-Table DynamoDB repository with GSI1 (recent feed) and GSI2 (decision_id lookup)."""

    def __init__(
        self,
        table_name: str,
        region_name: str = "us-east-2",
        dynamodb_resource: Any | None = None,
    ) -> None:
        resource = dynamodb_resource or boto3.resource("dynamodb", region_name=region_name)
        self._table = resource.Table(table_name)

    def save(self, record: DecisionRecord) -> None:
        """Persist DecisionRecord as a single DynamoDB item with GSI1 and GSI2 keys."""
        ts_sk = f"TS#{record.created_at}#{record.decision_id}"
        item: dict[str, Any] = {
            "PK": f"DECISION#{record.product_article}",
            "SK": ts_sk,
            "GSI1PK": "ALL_DECISIONS",
            "GSI1SK": ts_sk,
            "GSI2PK": f"DECISION_ID#{record.decision_id}",
            "GSI2SK": "METADATA",
            "decision_id": record.decision_id,
            "created_at": record.created_at,
            "product_article": record.product_article,
            "target_date": record.target_date,
            "strategy": record.strategy,
            "unit_price": record.unit_price,
            "unit_cost": record.unit_cost,
            "salvage_value": record.salvage_value,
            "recommended_quantity": record.recommended_quantity,
            "critical_fractile": record.critical_fractile,
            "effective_quantile": record.effective_quantile,
            "stockout_probability_pct": record.stockout_probability_pct,
            "expected_underage_cost_unit": record.expected_underage_cost_unit,
            "expected_overage_cost_unit": record.expected_overage_cost_unit,
            "expected_profit_at_p50": record.expected_profit_at_p50,
            "baseline_naive_quantity": record.baseline_naive_quantity,
            "estimated_waste_reduction_units": record.estimated_waste_reduction_units,
            "quantiles": record.quantiles.as_dict(),
            "top_drivers": [
                {"feature": d.feature, "importance": d.importance, "value": d.value}
                for d in record.top_drivers
            ],
            "narrative": (
                {
                    "headline": record.narrative.headline,
                    "action_steps": list(record.narrative.action_steps),
                    "risk_explanation": record.narrative.risk_explanation,
                    "operational_tip": record.narrative.operational_tip,
                    "source": record.narrative.source,
                    "model_id": record.narrative.model_id,
                }
                if record.narrative is not None
                else None
            ),
            "telemetry": {
                "sagemaker_ms": record.telemetry.sagemaker_ms,
                "bedrock_ms": record.telemetry.bedrock_ms,
                "total_ms": record.telemetry.total_ms,
                "correlation_id": record.telemetry.correlation_id,
            },
            "actual_outcome": None,
        }
        self._table.put_item(Item=_to_ddb_value(item))

    def list_recent(self, limit: int = 20) -> list[DecisionRecord]:
        """Query GSI1 in descending order to return the latest baking decisions."""
        response = self._table.query(
            IndexName="GSI1",
            KeyConditionExpression=Key("GSI1PK").eq("ALL_DECISIONS"),
            ScanIndexForward=False,
            Limit=limit,
        )
        items = response.get("Items", [])
        return [self._to_domain(_from_ddb_value(item)) for item in items]

    def get_by_id(self, decision_id: str) -> DecisionRecord | None:
        """Query GSI2 by decision_id."""
        item = self._get_raw_item_by_id(decision_id)
        if item is None:
            return None
        return self._to_domain(_from_ddb_value(item))

    def update_actual_outcome(self, decision_id: str, outcome: ActualOutcome) -> DecisionRecord:
        """Update an existing decision item with end-of-day ActualOutcome."""
        existing_raw = self._get_raw_item_by_id(decision_id)
        if existing_raw is None:
            raise DecisionNotFoundError(f"Decision '{decision_id}' not found.")

        outcome_payload = {
            "actual_sold_units": outcome.actual_sold_units,
            "recorded_at": outcome.recorded_at,
            "actual_net_profit_eur": outcome.actual_net_profit_eur,
            "actual_waste_units": outcome.actual_waste_units,
            "actual_stockout_units": outcome.actual_stockout_units,
            "naive_net_profit_eur": outcome.naive_net_profit_eur,
            "naive_waste_units": outcome.naive_waste_units,
            "realized_savings_vs_naive_eur": outcome.realized_savings_vs_naive_eur,
            "realized_waste_reduction_units": outcome.realized_waste_reduction_units,
        }
        try:
            resp = self._table.update_item(
                Key={"PK": existing_raw["PK"], "SK": existing_raw["SK"]},
                UpdateExpression="SET actual_outcome = :outcome",
                ConditionExpression=(
                    "attribute_exists(PK) AND "
                    "(attribute_not_exists(actual_outcome) OR actual_outcome = :null_val)"
                ),
                ExpressionAttributeValues={
                    ":outcome": _to_ddb_value(outcome_payload),
                    ":null_val": None,
                },
                ReturnValues="ALL_NEW",
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                raise DecisionAlreadyClosedError(
                    f"Decision '{decision_id}' already has a recorded actual outcome."
                ) from exc
            raise
        return self._to_domain(_from_ddb_value(resp["Attributes"]))

    def _get_raw_item_by_id(self, decision_id: str) -> dict[str, Any] | None:
        response = self._table.query(
            IndexName="GSI2",
            KeyConditionExpression=Key("GSI2PK").eq(f"DECISION_ID#{decision_id}")
            & Key("GSI2SK").eq("METADATA"),
            Limit=1,
        )
        items = response.get("Items", [])
        return dict(items[0]) if items else None

    @staticmethod
    def _to_domain(item: dict[str, Any]) -> DecisionRecord:
        raw_narrative = item.get("narrative")
        narrative = (
            CopilotNarrative(
                headline=str(raw_narrative["headline"]),
                action_steps=(
                    str(raw_narrative["action_steps"][0]),
                    str(raw_narrative["action_steps"][1]),
                    str(raw_narrative["action_steps"][2]),
                ),
                risk_explanation=str(raw_narrative["risk_explanation"]),
                operational_tip=str(raw_narrative["operational_tip"]),
                source=raw_narrative["source"],
                model_id=str(raw_narrative["model_id"]),
            )
            if raw_narrative is not None
            else None
        )

        raw_outcome = item.get("actual_outcome")
        actual_outcome = (
            ActualOutcome(
                actual_sold_units=float(raw_outcome["actual_sold_units"]),
                recorded_at=str(raw_outcome["recorded_at"]),
                actual_net_profit_eur=float(raw_outcome["actual_net_profit_eur"]),
                actual_waste_units=float(raw_outcome["actual_waste_units"]),
                actual_stockout_units=float(raw_outcome["actual_stockout_units"]),
                naive_net_profit_eur=float(raw_outcome["naive_net_profit_eur"]),
                naive_waste_units=float(raw_outcome["naive_waste_units"]),
                realized_savings_vs_naive_eur=float(raw_outcome["realized_savings_vs_naive_eur"]),
                realized_waste_reduction_units=float(raw_outcome["realized_waste_reduction_units"]),
            )
            if raw_outcome is not None
            else None
        )

        raw_tel = item["telemetry"]
        return DecisionRecord(
            decision_id=str(item["decision_id"]),
            created_at=str(item["created_at"]),
            product_article=str(item["product_article"]),
            target_date=str(item["target_date"]),
            strategy=item["strategy"],
            unit_price=float(item["unit_price"]),
            unit_cost=float(item["unit_cost"]),
            salvage_value=float(item["salvage_value"]),
            recommended_quantity=int(item["recommended_quantity"]),
            critical_fractile=float(item["critical_fractile"]),
            effective_quantile=float(item["effective_quantile"]),
            stockout_probability_pct=float(item["stockout_probability_pct"]),
            expected_underage_cost_unit=float(item["expected_underage_cost_unit"]),
            expected_overage_cost_unit=float(item["expected_overage_cost_unit"]),
            expected_profit_at_p50=float(item["expected_profit_at_p50"]),
            baseline_naive_quantity=int(item["baseline_naive_quantity"]),
            estimated_waste_reduction_units=float(item["estimated_waste_reduction_units"]),
            quantiles=QuantileForecast.from_raw_mapping(item["quantiles"]),
            top_drivers=tuple(
                FeatureDriver(
                    feature=str(d["feature"]),
                    importance=float(d["importance"]),
                    value=float(d["value"]),
                )
                for d in item.get("top_drivers", [])
            ),
            narrative=narrative,
            telemetry=DecisionTelemetry(
                sagemaker_ms=float(raw_tel["sagemaker_ms"]),
                bedrock_ms=float(raw_tel["bedrock_ms"]),
                total_ms=float(raw_tel["total_ms"]),
                correlation_id=str(raw_tel["correlation_id"]),
            ),
            actual_outcome=actual_outcome,
        )

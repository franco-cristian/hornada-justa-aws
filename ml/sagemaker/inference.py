"""Standalone zero-pickle inference handler for Amazon SageMaker Scikit-Learn container."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np

QUANTILE_KEYS: tuple[str, ...] = ("p10", "p20", "p30", "p40", "p50", "p60", "p70", "p80", "p90")


def _enforce_monotonic(raw_quantiles: dict[str, float]) -> dict[str, float]:
    """Clamp quantiles to >= 0 and enforce non-decreasing monotonicity P10 <= ... <= P90."""
    ordered = [float(raw_quantiles[q]) for q in QUANTILE_KEYS]
    if any(not math.isfinite(v) for v in ordered):
        raise ValueError("Predicted quantile values must be finite.")
    non_neg = np.maximum(np.asarray(ordered, dtype=np.float64), 0.0)
    monotonic = np.maximum.accumulate(non_neg)
    return {q: round(float(val), 4) for q, val in zip(QUANTILE_KEYS, monotonic)}


def _evaluate_quantile_trees(x_f32: np.ndarray, q_bundle: dict[str, Any]) -> np.ndarray:
    """Evaluate all flattened GBDT trees for a single quantile across input rows."""
    tree_offsets = q_bundle["tree_offsets"]
    children_left = q_bundle["children_left"]
    children_right = q_bundle["children_right"]
    feature = q_bundle["feature"]
    threshold = q_bundle["threshold"]
    value = q_bundle["value"]
    init_pred = float(q_bundle["init_prediction"])
    lr = float(q_bundle["learning_rate"])

    n_samples = x_f32.shape[0]
    n_trees = len(tree_offsets) - 1
    preds = np.full(n_samples, init_pred, dtype=np.float64)

    for row_idx in range(n_samples):
        row = x_f32[row_idx]
        tree_sum = 0.0
        for t_idx in range(n_trees):
            node = int(tree_offsets[t_idx])
            base = node
            while True:
                left = int(children_left[node])
                if left == -1:
                    tree_sum += float(value[node])
                    break
                feat_idx = int(feature[node])
                if float(row[feat_idx]) <= float(threshold[node]):
                    node = base + left
                else:
                    node = base + int(children_right[node])
        preds[row_idx] += lr * tree_sum
    return preds


def model_fn(model_dir: str) -> dict[str, Any]:
    """Load portable NumPy model bundle and JSON metadata from SageMaker model_dir."""
    base_dir = Path(model_dir)
    npz_path = base_dir / "model_bundle.npz"
    meta_path = base_dir / "metadata.json"

    if not npz_path.exists():
        raise FileNotFoundError(f"Missing model_bundle.npz in {model_dir}")
    if not meta_path.exists():
        raise FileNotFoundError(f"Missing metadata.json in {model_dir}")

    with meta_path.open("r", encoding="utf-8") as fh:
        metadata: dict[str, Any] = json.load(fh)

    trees_by_quantile: dict[str, dict[str, Any]] = {}
    with np.load(npz_path, allow_pickle=False) as archive:
        for q_key in QUANTILE_KEYS:
            trees_by_quantile[q_key] = {
                "tree_offsets": np.array(archive[f"{q_key}__tree_offsets"], copy=True),
                "children_left": np.array(archive[f"{q_key}__children_left"], copy=True),
                "children_right": np.array(archive[f"{q_key}__children_right"], copy=True),
                "feature": np.array(archive[f"{q_key}__feature"], copy=True),
                "threshold": np.array(archive[f"{q_key}__threshold"], copy=True),
                "value": np.array(archive[f"{q_key}__value"], copy=True),
                "init_prediction": float(archive[f"{q_key}__init_prediction"][0]),
                "learning_rate": float(archive[f"{q_key}__learning_rate"][0]),
            }

    return {
        "metadata": metadata,
        "trees_by_quantile": trees_by_quantile,
    }


def input_fn(request_body: str | bytes, request_content_type: str = "application/json") -> dict[str, Any]:
    """Parse JSON request body into normalized feature records."""
    content_type = (request_content_type or "application/json").split(";")[0].strip().lower()
    if content_type != "application/json":
        raise ValueError(f"Unsupported content type: {request_content_type}. Expected application/json.")

    raw_text = request_body.decode("utf-8") if isinstance(request_body, (bytes, bytearray)) else str(request_body)
    payload = json.loads(raw_text)
    if not isinstance(payload, dict):
        raise TypeError("JSON payload must be an object.")
    return payload


def _normalize_record(record: dict[str, Any], product_mapping: dict[str, int]) -> dict[str, float]:
    """Extract numeric feature dictionary from either nested or flat request format."""
    if "features" in record and isinstance(record["features"], dict):
        features = {str(k): float(v) for k, v in record["features"].items()}
        if "product_id" not in features and "product_id" in record:
            features["product_id"] = float(record["product_id"])
    else:
        features = {
            str(k): float(v)
            for k, v in record.items()
            if k not in {"article", "product_name"}
        }

    if "product_id" not in features and "article" in record:
        article_key = str(record["article"]).strip().upper()
        if article_key not in product_mapping:
            raise ValueError(f"Unknown article: {article_key}")
        features["product_id"] = float(product_mapping[article_key])

    return features


def predict_fn(input_data: dict[str, Any], model: dict[str, Any]) -> dict[str, Any]:
    """Run zero-pickle quantile inference and attach top drivers and latency."""
    start_ns = time.perf_counter_ns()
    metadata: dict[str, Any] = model["metadata"]
    trees_by_quantile: dict[str, dict[str, Any]] = model["trees_by_quantile"]
    feature_columns: list[str] = list(metadata["feature_columns"])
    product_mapping: dict[str, int] = {
        str(k): int(v) for k, v in metadata.get("product_mapping", {}).items()
    }
    global_importances: dict[str, float] = {
        str(k): float(v) for k, v in metadata["feature_importances"]["global"].items()
    }
    ranked_features = sorted(global_importances.items(), key=lambda item: item[1], reverse=True)[:3]

    is_batch = isinstance(input_data.get("instances"), list)
    records = input_data["instances"] if is_batch else [input_data]
    if not records:
        raise ValueError("Request contains no instances to score.")

    normalized_records: list[dict[str, float]] = []
    matrix_rows: list[list[float]] = []
    for rec in records:
        feats = _normalize_record(rec, product_mapping)
        missing = [col for col in feature_columns if col not in feats]
        if missing:
            raise ValueError(f"Missing required feature keys: {missing}")
        normalized_records.append(feats)
        matrix_rows.append([float(feats[col]) for col in feature_columns])

    x_f32 = np.asarray(matrix_rows, dtype=np.float32)
    raw_by_q = {
        q_key: _evaluate_quantile_trees(x_f32, trees_by_quantile[q_key])
        for q_key in QUANTILE_KEYS
    }

    elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 3)
    model_version = str(metadata["model_version"])

    outputs: list[dict[str, Any]] = []
    for idx, feats in enumerate(normalized_records):
        quantiles = _enforce_monotonic({q_key: float(raw_by_q[q_key][idx]) for q_key in QUANTILE_KEYS})
        top_drivers = [
            {
                "feature": feat_name,
                "importance": round(float(importance), 4),
                "value": round(float(feats[feat_name]), 4),
            }
            for feat_name, importance in ranked_features
        ]
        outputs.append(
            {
                "quantiles": quantiles,
                "model_version": model_version,
                "top_drivers": top_drivers,
                "inference_ms": elapsed_ms,
            }
        )

    if is_batch:
        return {"predictions": outputs}
    return outputs[0]


def output_fn(prediction: dict[str, Any], response_content_type: str = "application/json") -> str:
    """Serialize prediction output as JSON for SageMaker Serverless Inference."""
    accept = (response_content_type or "application/json").split(";")[0].strip().lower()
    if accept not in {"application/json", "*/*", ""}:
        raise ValueError(f"Unsupported accept content type: {response_content_type}")
    return json.dumps(prediction, ensure_ascii=False)

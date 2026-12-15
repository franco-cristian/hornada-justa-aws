"""Quantile demand training and zero-pickle portable NumPy inference bundle."""

from __future__ import annotations

import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor

from ml.src.config import PipelineConfig
from ml.src.etl import ProductSummary
from ml.src.features import FEATURE_COLUMNS
from ml.src.newsvendor import QUANTILE_KEYS, enforce_monotonic_quantiles


@dataclass(frozen=True)
class QuantilePredictionResult:
    """Structured prediction output from PortableQuantilePredictor."""

    quantiles: dict[str, float]
    model_version: str
    top_drivers: list[dict[str, float | str]]
    inference_ms: float


@dataclass(frozen=True)
class _CompiledQuantileTrees:
    """Flattened NumPy arrays representing all GBDT trees for one quantile."""

    tree_offsets: np.ndarray
    children_left: np.ndarray
    children_right: np.ndarray
    feature: np.ndarray
    threshold: np.ndarray
    value: np.ndarray
    init_prediction: float
    learning_rate: float

    def predict_batch(self, x_matrix: np.ndarray) -> np.ndarray:
        """Evaluate all boosted trees across rows in x_matrix using sklearn float32 split semantics."""
        # Scikit-learn casts input features to float32 inside DecisionTreeRegressor.predict.
        x_f32 = np.asarray(x_matrix, dtype=np.float32)
        n_samples = x_f32.shape[0]
        n_trees = len(self.tree_offsets) - 1
        preds = np.full(n_samples, self.init_prediction, dtype=np.float64)

        children_left = self.children_left
        children_right = self.children_right
        feature = self.feature
        threshold = self.threshold
        value = self.value
        lr = self.learning_rate

        for row_idx in range(n_samples):
            row = x_f32[row_idx]
            tree_sum = 0.0
            for t_idx in range(n_trees):
                node = int(self.tree_offsets[t_idx])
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


class PortableQuantilePredictor:
    """Zero-pickle predictor backed strictly by NumPy arrays and JSON metadata."""

    def __init__(
        self,
        trees_by_quantile: dict[str, _CompiledQuantileTrees],
        metadata: dict[str, Any],
    ) -> None:
        self._trees_by_quantile = trees_by_quantile
        self._metadata = metadata
        self._feature_columns: tuple[str, ...] = tuple(metadata["feature_columns"])
        self._model_version: str = str(metadata["model_version"])
        self._global_importances: dict[str, float] = {
            str(k): float(v) for k, v in metadata["feature_importances"]["global"].items()
        }

    @classmethod
    def from_directory(cls, bundle_dir: Path) -> PortableQuantilePredictor:
        """Load model_bundle.npz and metadata.json without pickle or scikit-learn."""
        npz_path = bundle_dir / "model_bundle.npz"
        meta_path = bundle_dir / "metadata.json"
        if not npz_path.exists():
            raise FileNotFoundError(f"Portable model bundle not found at: {npz_path}")
        if not meta_path.exists():
            raise FileNotFoundError(f"Model metadata not found at: {meta_path}")

        with meta_path.open("r", encoding="utf-8") as fh:
            metadata: dict[str, Any] = json.load(fh)

        trees_by_quantile: dict[str, _CompiledQuantileTrees] = {}
        with np.load(npz_path, allow_pickle=False) as archive:
            for q_key in QUANTILE_KEYS:
                trees_by_quantile[q_key] = _CompiledQuantileTrees(
                    tree_offsets=archive[f"{q_key}__tree_offsets"],
                    children_left=archive[f"{q_key}__children_left"],
                    children_right=archive[f"{q_key}__children_right"],
                    feature=archive[f"{q_key}__feature"],
                    threshold=archive[f"{q_key}__threshold"],
                    value=archive[f"{q_key}__value"],
                    init_prediction=float(archive[f"{q_key}__init_prediction"][0]),
                    learning_rate=float(archive[f"{q_key}__learning_rate"][0]),
                )

        return cls(trees_by_quantile=trees_by_quantile, metadata=metadata)

    @property
    def metadata(self) -> dict[str, Any]:
        return self._metadata

    @property
    def feature_columns(self) -> tuple[str, ...]:
        return self._feature_columns

    def predict_raw_batch(self, x_matrix: np.ndarray) -> dict[str, np.ndarray]:
        """Return raw un-clamped predictions per quantile (used for sklearn parity checks)."""
        x_arr = np.asarray(x_matrix, dtype=np.float64)
        if x_arr.ndim != 2 or x_arr.shape[1] != len(self._feature_columns):
            raise ValueError(
                f"Expected 2D array with {len(self._feature_columns)} columns; got {x_arr.shape}."
            )
        return {
            q_key: self._trees_by_quantile[q_key].predict_batch(x_arr)
            for q_key in QUANTILE_KEYS
        }

    def predict_batch(self, x_matrix: np.ndarray) -> list[dict[str, float]]:
        """Predict monotonic non-negative quantiles P10..P90 for a batch of feature rows."""
        raw = self.predict_raw_batch(x_matrix)
        n_rows = x_matrix.shape[0]
        results: list[dict[str, float]] = []
        for idx in range(n_rows):
            row_q = {q_key: float(raw[q_key][idx]) for q_key in QUANTILE_KEYS}
            results.append(enforce_monotonic_quantiles(row_q))
        return results

    def predict_single(self, features: Mapping[str, float]) -> QuantilePredictionResult:
        """Predict quantiles and top drivers for a single feature dictionary."""
        missing = [col for col in self._feature_columns if col not in features]
        if missing:
            raise ValueError(f"Missing required feature keys: {missing}")

        start_ns = time.perf_counter_ns()
        row = np.asarray([[float(features[col]) for col in self._feature_columns]], dtype=np.float64)
        quantiles = self.predict_batch(row)[0]

        ranked_features = sorted(
            self._global_importances.items(),
            key=lambda item: item[1],
            reverse=True,
        )[:3]
        top_drivers = [
            {
                "feature": feat_name,
                "importance": round(float(importance), 4),
                "value": round(float(features[feat_name]), 4),
            }
            for feat_name, importance in ranked_features
        ]
        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
        return QuantilePredictionResult(
            quantiles=quantiles,
            model_version=self._model_version,
            top_drivers=top_drivers,
            inference_ms=round(elapsed_ms, 3),
        )


class QuantileDemandForecaster:
    """Trains 9 scikit-learn GradientBoostingRegressor quantile models and exports portable bundles."""

    def __init__(self, config: PipelineConfig | None = None) -> None:
        self._config = config or PipelineConfig()
        self._models: dict[str, GradientBoostingRegressor] = {}
        self._product_summaries: tuple[ProductSummary, ...] = ()

    def fit(
        self,
        train_df: pd.DataFrame,
        product_summaries: Sequence[ProductSummary],
    ) -> QuantileDemandForecaster:
        """Fit one GradientBoostingRegressor per target quantile on chronological training rows."""
        if train_df.empty:
            raise ValueError("train_df cannot be empty.")

        x_train = train_df.loc[:, list(FEATURE_COLUMNS)].to_numpy(dtype=np.float64)
        y_train = train_df["quantity"].to_numpy(dtype=np.float64)

        models: dict[str, GradientBoostingRegressor] = {}
        for alpha in self._config.quantiles:
            q_key = f"p{round(alpha * 100)}"
            model = GradientBoostingRegressor(
                loss="quantile",
                alpha=alpha,
                n_estimators=90,
                max_depth=3,
                learning_rate=0.08,
                min_samples_leaf=8,
                random_state=self._config.random_state,
            )
            model.fit(x_train, y_train)
            models[q_key] = model

        self._models = models
        self._product_summaries = tuple(product_summaries)
        return self

    def predict_raw_sklearn(self, x_matrix: np.ndarray) -> dict[str, np.ndarray]:
        """Run raw predictions directly using fitted scikit-learn estimators."""
        if not self._models:
            raise RuntimeError("QuantileDemandForecaster must be fitted before prediction.")
        x_arr = np.asarray(x_matrix, dtype=np.float64)
        return {
            q_key: model.predict(x_arr).astype(np.float64)
            for q_key, model in self._models.items()
        }

    def export_portable_bundle(
        self,
        output_dir: Path,
        training_metrics: Mapping[str, Any] | None = None,
    ) -> tuple[Path, Path]:
        """Serialize fitted trees into zero-pickle model_bundle.npz and metadata.json."""
        if not self._models:
            raise RuntimeError("Cannot export portable bundle before fitting the forecaster.")

        output_dir.mkdir(parents=True, exist_ok=True)
        npz_path = output_dir / "model_bundle.npz"
        meta_path = output_dir / "metadata.json"

        arrays: dict[str, np.ndarray] = {}
        by_quantile_imp: dict[str, dict[str, float]] = {}
        global_imp_acc = np.zeros(len(FEATURE_COLUMNS), dtype=np.float64)

        for q_key, model in self._models.items():
            compiled = self._extract_trees(model)
            arrays[f"{q_key}__tree_offsets"] = compiled.tree_offsets
            arrays[f"{q_key}__children_left"] = compiled.children_left
            arrays[f"{q_key}__children_right"] = compiled.children_right
            arrays[f"{q_key}__feature"] = compiled.feature
            arrays[f"{q_key}__threshold"] = compiled.threshold
            arrays[f"{q_key}__value"] = compiled.value
            arrays[f"{q_key}__init_prediction"] = np.asarray([compiled.init_prediction], dtype=np.float64)
            arrays[f"{q_key}__learning_rate"] = np.asarray([compiled.learning_rate], dtype=np.float64)

            importances = np.asarray(model.feature_importances_, dtype=np.float64)
            global_imp_acc += importances
            by_quantile_imp[q_key] = {
                col: round(float(val), 6) for col, val in zip(FEATURE_COLUMNS, importances)
            }

        global_imp_norm = global_imp_acc / max(float(len(self._models)), 1.0)
        imp_sum = float(np.sum(global_imp_norm))
        if imp_sum > 0.0:
            global_imp_norm = global_imp_norm / imp_sum

        defaults = self._config.newsvendor_defaults
        product_mapping = {item.article: item.product_id for item in self._product_summaries}
        product_defaults = {
            item.article: {
                "product_id": item.product_id,
                "median_unit_price": item.median_unit_price,
                "suggested_unit_cost": round(item.median_unit_price * defaults.default_cost_ratio, 4),
                "default_salvage_value": round(item.median_unit_price * defaults.default_salvage_ratio, 4),
            }
            for item in self._product_summaries
        }

        metadata: dict[str, Any] = {
            "model_version": self._config.model_version,
            "feature_columns": list(FEATURE_COLUMNS),
            "quantiles": list(QUANTILE_KEYS),
            "product_mapping": product_mapping,
            "product_defaults": product_defaults,
            "feature_importances": {
                "global": {
                    col: round(float(val), 6) for col, val in zip(FEATURE_COLUMNS, global_imp_norm)
                },
                "by_quantile": by_quantile_imp,
            },
            "training_metrics": dict(training_metrics or {}),
        }

        np.savez_compressed(npz_path, **arrays)
        with meta_path.open("w", encoding="utf-8") as fh:
            json.dump(metadata, fh, indent=2, ensure_ascii=False)

        return npz_path, meta_path

    @staticmethod
    def _extract_trees(model: GradientBoostingRegressor) -> _CompiledQuantileTrees:
        """Extract raw tree arrays from a fitted GradientBoostingRegressor without pickle."""
        n_features = len(FEATURE_COLUMNS)
        init_pred = float(
            np.asarray(model.init_.predict(np.zeros((1, n_features), dtype=np.float64))).ravel()[0]
        )
        learning_rate = float(model.learning_rate)

        offsets: list[int] = [0]
        left_parts: list[np.ndarray] = []
        right_parts: list[np.ndarray] = []
        feat_parts: list[np.ndarray] = []
        thresh_parts: list[np.ndarray] = []
        val_parts: list[np.ndarray] = []

        running_offset = 0
        for estimator in model.estimators_[:, 0]:
            tree = estimator.tree_
            n_nodes = int(tree.node_count)
            left_parts.append(tree.children_left.astype(np.int32))
            right_parts.append(tree.children_right.astype(np.int32))
            feat_parts.append(tree.feature.astype(np.int32))
            thresh_parts.append(tree.threshold.astype(np.float64))
            val_parts.append(tree.value[:, 0, 0].astype(np.float64))
            running_offset += n_nodes
            offsets.append(running_offset)

        return _CompiledQuantileTrees(
            tree_offsets=np.asarray(offsets, dtype=np.int32),
            children_left=np.concatenate(left_parts),
            children_right=np.concatenate(right_parts),
            feature=np.concatenate(feat_parts),
            threshold=np.concatenate(thresh_parts),
            value=np.concatenate(val_parts),
            init_prediction=init_pred,
            learning_rate=learning_rate,
        )

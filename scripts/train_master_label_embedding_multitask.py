#!/usr/bin/env python3
"""Train an embedding-based multi-head classifier for geotechnical routing.

This trainer keeps query-only inference, but learns multiple supervisory targets
from the same frozen text embedding representation:
  - platform_context_primary (main task)
  - primary_intent
  - instrument_family
  - measurement_parameter
  - threshold_type
  - time_scope

The encoder is Vertex AI text-embedding-004, initialised using the same Google
credentials and project secret pattern used elsewhere in this workspace.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from embedding_model_utils import (
    VertexTextEmbedder,
    build_feature_text,
    configure_google_credentials,
    read_google_project_id,
    top_labels,
)
from train_master_label_baseline import (
    GROUP_COL,
    NORMALIZED_COL,
    TARGET_COL,
    TEXT_COL,
    _build_split_audit,
    _build_split_summary,
    _grouped_split_search,
    _now_utc,
)


DEFAULT_DATASET_CSV = "../input_data/router_labeling_master_combined_v1.csv"
DEFAULT_OUTPUT_DIR = "../model/master_label_embedding_multitask_retrain_output"
DEFAULT_EMBEDDING_CACHE = "../model/cached_master_query_embeddings_vertex.pkl"
MAIN_TARGET = TARGET_COL
AUX_TARGETS = (
    "primary_intent",
    "instrument_family",
    "measurement_parameter",
    "threshold_type",
    "time_scope",
)
ALL_TARGETS = (MAIN_TARGET,) + AUX_TARGETS


def _resolve_path(base_dir: Path, raw_path: str) -> Path:
    path = Path(raw_path)
    if not path.is_absolute():
        path = (base_dir / path).resolve()
    return path


def _normalize_flag(value: str) -> str:
    return str(value or "").strip().lower()


def _load_dataset(
    path: Path,
    *,
    exclude_needs_clarification: bool = True,
    exclude_statuses: Iterable[str] | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    df = pd.read_csv(path, dtype=str).fillna("")
    required = {
        TEXT_COL,
        MAIN_TARGET,
        "source_query_id",
        "needs_clarification",
        "label_status",
        *AUX_TARGETS,
    }
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Dataset {path} is missing required columns: {sorted(missing)}")

    original_rows = len(df)
    df = df.copy()
    df[TEXT_COL] = df[TEXT_COL].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    df["source_query_id"] = df["source_query_id"].astype(str).str.strip()
    df["needs_clarification"] = df["needs_clarification"].map(_normalize_flag)
    df["label_status"] = df["label_status"].astype(str).str.strip()
    for target in ALL_TARGETS:
        df[target] = df[target].astype(str).str.strip()

    df = df[df[TEXT_COL] != ""].copy()
    if exclude_needs_clarification:
        df = df[df["needs_clarification"] != "true"].copy()

    blocked_statuses = {_normalize_flag(value) for value in (exclude_statuses or []) if str(value).strip()}
    if blocked_statuses:
        df = df[~df["label_status"].map(_normalize_flag).isin(blocked_statuses)].copy()

    nonempty_before_aux = len(df)
    for target in ALL_TARGETS:
        df = df[df[target] != ""].copy()

    if df.empty:
        raise ValueError(f"No valid rows remain after filtering: {path}")

    df = df.reset_index(drop=True)
    df.insert(0, "row_id", [f"EMB{i:03d}" for i in range(1, len(df) + 1)])
    df[NORMALIZED_COL] = df[TEXT_COL].map(build_feature_text)
    df[GROUP_COL] = df[NORMALIZED_COL]

    drop_stats = {
        "original_rows": int(original_rows),
        "rows_after_main_filters": int(nonempty_before_aux),
        "rows_after_aux_target_filters": int(len(df)),
        "dropped_for_aux_missing": int(nonempty_before_aux - len(df)),
    }
    return df, drop_stats


def _three_way_split(
    df: pd.DataFrame,
    *,
    validation_size: float,
    test_size: float,
    split_seed: int,
    search_trials: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, object]]:
    if validation_size + test_size >= 1:
        raise ValueError("validation_size + test_size must be less than 1.")

    test_split = _grouped_split_search(
        df,
        holdout_size=test_size,
        split_seed=split_seed,
        search_trials=search_trials,
        stage_name="test_split",
    )
    remaining_df = test_split.train_df.copy()

    adjusted_validation_size = validation_size / (1 - test_size)
    validation_split = _grouped_split_search(
        remaining_df,
        holdout_size=adjusted_validation_size,
        split_seed=split_seed + 1000,
        search_trials=search_trials,
        stage_name="validation_split",
    )

    train_df = validation_split.train_df.copy()
    validation_df = validation_split.holdout_df.copy()
    test_df = test_split.holdout_df.copy()

    metadata = {
        "split_mode": "two_stage_grouped_random_search",
        "split_seed": split_seed,
        "requested_validation_size": validation_size,
        "requested_test_size": test_size,
        "actual_train_rows": int(len(train_df)),
        "actual_validation_rows": int(len(validation_df)),
        "actual_test_rows": int(len(test_df)),
        "actual_train_fraction": float(len(train_df) / len(df)),
        "actual_validation_fraction": float(len(validation_df) / len(df)),
        "actual_test_fraction": float(len(test_df) / len(df)),
        "test_split": test_split.metadata,
        "validation_split": validation_split.metadata,
        "group_overlap": {
            "train_vs_validation": int(len(set(train_df[GROUP_COL]) & set(validation_df[GROUP_COL]))),
            "train_vs_test": int(len(set(train_df[GROUP_COL]) & set(test_df[GROUP_COL]))),
            "validation_vs_test": int(len(set(validation_df[GROUP_COL]) & set(test_df[GROUP_COL]))),
        },
    }
    return train_df, validation_df, test_df, metadata


def _embedding_matrix(df: pd.DataFrame, embedding_lookup: dict[str, np.ndarray]) -> np.ndarray:
    return np.vstack([embedding_lookup[text] for text in df[NORMALIZED_COL].tolist()]).astype(np.float32)


def _evaluate(y_true: pd.Series, y_pred: np.ndarray) -> dict[str, float]:
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
    }


def _build_head(c_value: float) -> Pipeline:
    return Pipeline(
        steps=[
            ("scale", StandardScaler()),
            (
                "clf",
                LogisticRegression(
                    C=float(c_value),
                    max_iter=4000,
                    class_weight="balanced",
                    solver="lbfgs",
                ),
            ),
        ]
    )


def _fit_calibrated_main_head(X_train: np.ndarray, y_train: pd.Series, *, c_value: float) -> CalibratedClassifierCV:
    model = CalibratedClassifierCV(estimator=_build_head(c_value), method="sigmoid", cv=3)
    model.fit(X_train, y_train)
    return model


def _fit_aux_head(X_train: np.ndarray, y_train: pd.Series, *, c_value: float) -> Pipeline:
    model = _build_head(c_value)
    model.fit(X_train, y_train)
    return model


def _main_predictions_df(
    *,
    split_name: str,
    df: pd.DataFrame,
    model: CalibratedClassifierCV,
) -> pd.DataFrame:
    probabilities = model.predict_proba(np.vstack(df["_embedding"].tolist()))
    predictions = model.predict(np.vstack(df["_embedding"].tolist()))
    classes = [str(label) for label in model.classes_]
    rows: list[dict[str, str]] = []
    for idx, query in enumerate(df[TEXT_COL].tolist()):
        rows.append(
            {
                "split": split_name,
                "row_id": str(df.iloc[idx]["row_id"]),
                "source_query_id": str(df.iloc[idx]["source_query_id"]),
                "user_query": query,
                "normalized_query": str(df.iloc[idx][NORMALIZED_COL]),
                "true_platform_context": str(df.iloc[idx][MAIN_TARGET]),
                "predicted_platform_context": str(predictions[idx]),
                "top_3_scores": top_labels(classes, probabilities[idx], k=3),
            }
        )
    return pd.DataFrame(rows)


def _aux_predictions_df(
    *,
    split_name: str,
    df: pd.DataFrame,
    models: dict[str, Pipeline],
) -> pd.DataFrame:
    X = np.vstack(df["_embedding"].tolist())
    rows: list[dict[str, str]] = []
    for idx, query in enumerate(df[TEXT_COL].tolist()):
        row = {
            "split": split_name,
            "row_id": str(df.iloc[idx]["row_id"]),
            "source_query_id": str(df.iloc[idx]["source_query_id"]),
            "user_query": query,
            "normalized_query": str(df.iloc[idx][NORMALIZED_COL]),
        }
        for target, model in models.items():
            row[f"true_{target}"] = str(df.iloc[idx][target])
            row[f"predicted_{target}"] = str(model.predict(X[idx : idx + 1])[0])
        rows.append(row)
    return pd.DataFrame(rows)


def _parse_c_values(raw: str) -> list[float]:
    values = [float(part.strip()) for part in str(raw).split(",") if part.strip()]
    if not values:
        raise ValueError("At least one c_value must be provided.")
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset_csv", default=DEFAULT_DATASET_CSV, help="Master labeling CSV file.")
    parser.add_argument(
        "--output_dir",
        default=DEFAULT_OUTPUT_DIR,
        help="Directory to save embedding-based model artifacts.",
    )
    parser.add_argument(
        "--embedding_cache",
        default=DEFAULT_EMBEDDING_CACHE,
        help="Pickle file used to cache Vertex query embeddings.",
    )
    parser.add_argument("--validation_size", type=float, default=0.15)
    parser.add_argument("--test_size", type=float, default=0.15)
    parser.add_argument("--split_seed", type=int, default=42)
    parser.add_argument("--split_search_trials", type=int, default=300)
    parser.add_argument(
        "--exclude_status",
        action="append",
        default=["pending_client_clarification"],
        help="Label status to exclude. Repeat this flag for multiple statuses.",
    )
    parser.add_argument("--include_needs_clarification", action="store_true")
    parser.add_argument(
        "--main_c_values",
        default="0.25,0.5,1.0,2.0,4.0",
        help="Comma-separated C values to search for the main task head.",
    )
    parser.add_argument(
        "--aux_c_value",
        type=float,
        default=1.0,
        help="Single C value used for auxiliary heads.",
    )
    parser.add_argument("--embedding_batch_size", type=int, default=32)
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    dataset_csv = _resolve_path(base_dir, args.dataset_csv)
    output_dir = _resolve_path(base_dir, args.output_dir)
    embedding_cache = _resolve_path(base_dir, args.embedding_cache)
    output_dir.mkdir(parents=True, exist_ok=True)

    configure_google_credentials(base_dir)
    project_id = read_google_project_id(base_dir)

    full_df, drop_stats = _load_dataset(
        dataset_csv,
        exclude_needs_clarification=not args.include_needs_clarification,
        exclude_statuses=args.exclude_status,
    )
    if full_df[MAIN_TARGET].nunique() < 2:
        raise ValueError("Filtered dataset has fewer than 2 main classes; cannot train embedding model.")

    train_df, validation_df, test_df, split_metadata = _three_way_split(
        full_df,
        validation_size=args.validation_size,
        test_size=args.test_size,
        split_seed=args.split_seed,
        search_trials=args.split_search_trials,
    )

    embedder = VertexTextEmbedder(project_id=project_id, cache_path=embedding_cache)
    unique_queries = full_df[NORMALIZED_COL].drop_duplicates().tolist()
    unique_embeddings = embedder.encode(unique_queries, batch_size=args.embedding_batch_size)
    embedding_lookup = {
        text: unique_embeddings[idx]
        for idx, text in enumerate(unique_queries)
    }

    for df in (full_df, train_df, validation_df, test_df):
        df["_embedding"] = [embedding_lookup[text] for text in df[NORMALIZED_COL].tolist()]

    X_train = _embedding_matrix(train_df, embedding_lookup)
    X_validation = _embedding_matrix(validation_df, embedding_lookup)
    X_test = _embedding_matrix(test_df, embedding_lookup)

    main_c_values = _parse_c_values(args.main_c_values)
    trial_rows: list[dict[str, object]] = []
    for trial_idx, c_value in enumerate(main_c_values, start=1):
        trial_model = _fit_calibrated_main_head(X_train, train_df[MAIN_TARGET], c_value=c_value)
        val_predictions = trial_model.predict(X_validation)
        metrics = _evaluate(validation_df[MAIN_TARGET], val_predictions)
        trial_rows.append(
            {
                "trial_id": f"T{trial_idx:03d}",
                "c_value": float(c_value),
                **metrics,
            }
        )

    trial_df = pd.DataFrame(trial_rows).sort_values(
        ["macro_f1", "accuracy", "weighted_f1", "c_value"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)
    best_trial = trial_df.iloc[0].to_dict()
    best_main_c = float(best_trial["c_value"])

    validation_main_model = _fit_calibrated_main_head(X_train, train_df[MAIN_TARGET], c_value=best_main_c)
    validation_predictions = validation_main_model.predict(X_validation)
    validation_metrics = _evaluate(validation_df[MAIN_TARGET], validation_predictions)
    validation_report = classification_report(
        validation_df[MAIN_TARGET],
        validation_predictions,
        output_dict=True,
        zero_division=0,
    )

    validation_aux_models: dict[str, Pipeline] = {}
    validation_aux_metrics: dict[str, dict[str, object]] = {}
    for target in AUX_TARGETS:
        model = _fit_aux_head(X_train, train_df[target], c_value=args.aux_c_value)
        predictions = model.predict(X_validation)
        validation_aux_models[target] = model
        validation_aux_metrics[target] = {
            **_evaluate(validation_df[target], predictions),
            "classification_report": classification_report(
                validation_df[target],
                predictions,
                output_dict=True,
                zero_division=0,
            ),
        }

    final_train_df = pd.concat([train_df, validation_df], ignore_index=True)
    final_train_df["_embedding"] = [embedding_lookup[text] for text in final_train_df[NORMALIZED_COL].tolist()]
    X_final_train = np.vstack(final_train_df["_embedding"].tolist())

    final_main_model = _fit_calibrated_main_head(X_final_train, final_train_df[MAIN_TARGET], c_value=best_main_c)
    test_predictions = final_main_model.predict(X_test)
    test_metrics = _evaluate(test_df[MAIN_TARGET], test_predictions)
    test_report = classification_report(
        test_df[MAIN_TARGET],
        test_predictions,
        output_dict=True,
        zero_division=0,
    )
    labels = [str(label) for label in final_main_model.classes_]
    confusion_df = pd.DataFrame(
        confusion_matrix(test_df[MAIN_TARGET], test_predictions, labels=labels),
        index=labels,
        columns=labels,
    ).reset_index(names="true_label")

    final_aux_models: dict[str, Pipeline] = {}
    final_aux_metrics: dict[str, dict[str, object]] = {}
    for target in AUX_TARGETS:
        model = _fit_aux_head(X_final_train, final_train_df[target], c_value=args.aux_c_value)
        predictions = model.predict(X_test)
        final_aux_models[target] = model
        final_aux_metrics[target] = {
            **_evaluate(test_df[target], predictions),
            "classification_report": classification_report(
                test_df[target],
                predictions,
                output_dict=True,
                zero_division=0,
            ),
        }

    joblib.dump(final_main_model, output_dir / "model_platform_context_primary.joblib")
    for target, model in final_aux_models.items():
        joblib.dump(model, output_dir / f"model_{target}.joblib")

    full_df.drop(columns=["_embedding"]).to_csv(output_dir / "filtered_master_dataset.csv", index=False)
    train_df.drop(columns=["_embedding"]).to_csv(output_dir / "train_split.csv", index=False)
    validation_df.drop(columns=["_embedding"]).to_csv(output_dir / "validation_split.csv", index=False)
    test_df.drop(columns=["_embedding"]).to_csv(output_dir / "test_split.csv", index=False)
    _build_split_summary(full_df.drop(columns=["_embedding"]), train_df.drop(columns=["_embedding"]), validation_df.drop(columns=["_embedding"]), test_df.drop(columns=["_embedding"])).to_csv(
        output_dir / "split_summary.csv",
        index=False,
    )
    _build_split_audit(
        full_df.drop(columns=["_embedding"]),
        train_df.drop(columns=["_embedding"]),
        validation_df.drop(columns=["_embedding"]),
        test_df.drop(columns=["_embedding"]),
    ).to_csv(output_dir / "split_audit.csv", index=False)
    trial_df.to_csv(output_dir / "hyperparameter_trials_main_head.csv", index=False)
    confusion_df.to_csv(output_dir / "test_confusion_matrix_platform_context_primary.csv", index=False)
    pd.DataFrame(
        [
            {"label": label, **metrics}
            for label, metrics in validation_report.items()
            if isinstance(metrics, dict)
        ]
    ).to_csv(output_dir / "validation_classification_report_platform_context_primary.csv", index=False)
    pd.DataFrame(
        [
            {"label": label, **metrics}
            for label, metrics in test_report.items()
            if isinstance(metrics, dict)
        ]
    ).to_csv(output_dir / "test_classification_report_platform_context_primary.csv", index=False)
    _main_predictions_df(split_name="validation", df=validation_df, model=validation_main_model).to_csv(
        output_dir / "validation_predictions_platform_context_primary.csv",
        index=False,
    )
    _main_predictions_df(split_name="test", df=test_df, model=final_main_model).to_csv(
        output_dir / "test_predictions_platform_context_primary.csv",
        index=False,
    )
    _aux_predictions_df(split_name="validation", df=validation_df, models=validation_aux_models).to_csv(
        output_dir / "validation_predictions_aux_targets.csv",
        index=False,
    )
    _aux_predictions_df(split_name="test", df=test_df, models=final_aux_models).to_csv(
        output_dir / "test_predictions_aux_targets.csv",
        index=False,
    )

    metadata = {
        "created_at_utc": _now_utc(),
        "dataset_csv": str(dataset_csv),
        "output_dir": str(output_dir),
        "model_family": "vertex_embedding_plus_multitask_logistic_heads",
        "embedding_backend": {
            "model_name": embedder.model_name,
            "project_source": ".streamlit/secrets.toml:google_project_id",
            "credentials_source": "google_credentials.json",
            "input_text_column": NORMALIZED_COL,
            "cache_file": str(embedding_cache),
        },
        "training_input_columns": [TEXT_COL],
        "main_target": MAIN_TARGET,
        "aux_targets": list(AUX_TARGETS),
        "filtering": {
            "exclude_needs_clarification": not args.include_needs_clarification,
            "excluded_statuses": list(args.exclude_status),
            "drop_stats": drop_stats,
        },
        "dataset_summary": {
            "filtered_rows": int(len(full_df)),
            "num_main_classes": int(full_df[MAIN_TARGET].nunique()),
            "main_class_counts": full_df[MAIN_TARGET].value_counts().sort_index().to_dict(),
        },
        "split_metadata": split_metadata,
        "main_head": {
            "best_trial": best_trial,
            "searched_c_values": main_c_values,
            "class_balanced_loss": True,
            "calibrated_confidence": True,
            "validation_metrics": validation_metrics,
            "test_metrics": test_metrics,
        },
        "aux_heads": {
            "c_value": float(args.aux_c_value),
            "class_balanced_loss": True,
            "validation_metrics": validation_aux_metrics,
            "test_metrics": final_aux_metrics,
        },
        "artifact_files": {
            "main_model": "model_platform_context_primary.joblib",
            "aux_models": [f"model_{target}.joblib" for target in AUX_TARGETS],
            "main_test_predictions": "test_predictions_platform_context_primary.csv",
            "aux_test_predictions": "test_predictions_aux_targets.csv",
        },
    }
    with (output_dir / "training_metadata.json").open("w", encoding="utf-8") as file_obj:
        json.dump(metadata, file_obj, indent=2)

    print(f"Filtered rows: {len(full_df)}")
    print(f"Main classes: {full_df[MAIN_TARGET].nunique()}")
    print(f"Split sizes: train={len(train_df)} validation={len(validation_df)} test={len(test_df)}")
    print(
        "Best main head: "
        f"macro_f1={best_trial['macro_f1']:.4f} "
        f"accuracy={best_trial['accuracy']:.4f} "
        f"c_value={best_main_c}"
    )
    print(
        "Final main test metrics: "
        f"accuracy={test_metrics['accuracy']:.4f} "
        f"macro_f1={test_metrics['macro_f1']:.4f} "
        f"weighted_f1={test_metrics['weighted_f1']:.4f}"
    )
    print(f"Artifacts written to: {output_dir}")


if __name__ == "__main__":
    main()

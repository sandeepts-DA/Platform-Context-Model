#!/usr/bin/env python3
"""Train a single-intent lexical baseline from the master labeling sheet.

This script is designed for the curated master dataset where:
  - input text comes only from `user_query`
  - the target label is `platform_context_primary`
  - clarification-hold rows are excluded from training

The model is a production-friendly lexical baseline:
  - word TF-IDF
  - character TF-IDF
  - Logistic Regression

There is no epoch concept in this model family. Instead, the script:
  1. filters the master labeling sheet
  2. creates grouped train/validation/test splits
  3. runs a small hyperparameter search on the validation split
  4. retrains the best configuration on train + validation
  5. evaluates once on the final held-out test split

Example:
  python train_master_label_baseline.py
  python train_master_label_baseline.py --output_dir ./retrained_copy
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GroupShuffleSplit, ParameterGrid
from sklearn.pipeline import Pipeline


DEFAULT_DATASET_CSV = "../input_data/router_labeling_master_combined_v1.csv"
DEFAULT_OUTPUT_DIR = "../model/lexical_baseline_reference_output"

TEXT_COL = "user_query"
TARGET_COL = "platform_context_primary"
NORMALIZED_COL = "normalized_query"
GROUP_COL = "split_group"

_ZONE_NAMES = sorted(
    [
        "Crossover & Garage",
        "Hanoi Railway Station",
        "HPLMLP/CP-03",
        "CP-03",
        "ST09",
        "ST10",
        "ST11",
        "ST12",
        "Shaft",
        "Tunnel",
        "Ramp",
    ],
    key=len,
    reverse=True,
)

_INST_TYPES = sorted(
    [
        "GRP_EX_TUN",
        "GRP_DISPALY",
        "INCL_AUTO",
        "LP_DIFF",
        "OT_DS",
        "INCL",
        "CASA",
        "TLP",
        "SWM",
        "MPX",
        "GWM",
        "SQM",
        "LP",
        "OT",
        "EI",
        "CM",
        "TM",
        "PC",
        "SG",
        "LC",
        "EX",
        "RE",
        "CG",
        "W3T",
    ],
    key=len,
    reverse=True,
)

_TYPE_RE = re.compile(r"\b(" + "|".join(re.escape(t) for t in _INST_TYPES) + r")\b")
_INST_ID_RE = re.compile(r"\b[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+\b")
_DEPTH_RE = re.compile(r"_Depth-[\d.]+m")
_PAREN_TYPE_RE = re.compile(r"\s*\([A-Z][A-Z_0-9]*\)")
_BARE_NUM_RE = re.compile(r"\b\d+\b")


@dataclass
class SplitResult:
    train_df: pd.DataFrame
    holdout_df: pd.DataFrame
    metadata: dict[str, object]


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_query(text: str) -> str:
    """Mask entity-specific tokens so the model focuses on intent wording."""

    text = str(text or "")
    text = _DEPTH_RE.sub("", text)
    text = _PAREN_TYPE_RE.sub("", text)
    for zone_name in _ZONE_NAMES:
        text = text.replace(zone_name, "ZONE")
    text = _TYPE_RE.sub("TYPE", text)
    text = _INST_ID_RE.sub(
        lambda match: "INSTR_ID" if any(ch.isdigit() for ch in match.group()) else match.group(),
        text,
    )
    text = _BARE_NUM_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _build_feature_text(query: str) -> str:
    raw_query = re.sub(r"\s+", " ", str(query or "")).strip()
    normalized = normalize_query(raw_query)
    return normalized or raw_query


def _resolve_path(base_dir: Path, raw_path: str) -> Path:
    path = Path(raw_path)
    if not path.is_absolute():
        path = (base_dir / path).resolve()
    return path


def _normalize_flag(value: str) -> str:
    return str(value or "").strip().lower()


def _load_master_dataset(
    path: Path,
    *,
    exclude_needs_clarification: bool = True,
    exclude_statuses: Iterable[str] | None = None,
) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str).fillna("")
    required = {
        TEXT_COL,
        TARGET_COL,
        "source_query_id",
        "needs_clarification",
        "label_status",
    }
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Dataset {path} is missing required columns: {sorted(missing)}")

    df = df.copy()
    df[TEXT_COL] = df[TEXT_COL].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    df[TARGET_COL] = df[TARGET_COL].astype(str).str.strip()
    df["source_query_id"] = df["source_query_id"].astype(str).str.strip()
    df["needs_clarification"] = df["needs_clarification"].map(_normalize_flag)
    df["label_status"] = df["label_status"].astype(str).str.strip()
    df = df[(df[TEXT_COL] != "") & (df[TARGET_COL] != "")].copy()

    if exclude_needs_clarification:
        df = df[df["needs_clarification"] != "true"].copy()

    blocked_statuses = {_normalize_flag(value) for value in (exclude_statuses or []) if str(value).strip()}
    if blocked_statuses:
        df = df[~df["label_status"].map(_normalize_flag).isin(blocked_statuses)].copy()

    if df.empty:
        raise ValueError(f"No valid rows remain after filtering: {path}")

    df.insert(0, "row_id", [f"ML{i:03d}" for i in range(1, len(df) + 1)])
    df[NORMALIZED_COL] = df[TEXT_COL].map(_build_feature_text)
    # Use the normalized wording as the split group to reduce template leakage.
    df[GROUP_COL] = df[NORMALIZED_COL]
    return df.reset_index(drop=True)


def _build_pipeline(*, word_ngram: tuple[int, int], char_ngram: tuple[int, int], min_df: int, c_value: float) -> Pipeline:
    features = ColumnTransformer(
        transformers=[
            (
                "word_tfidf",
                TfidfVectorizer(
                    lowercase=True,
                    strip_accents="unicode",
                    ngram_range=word_ngram,
                    min_df=min_df,
                    sublinear_tf=True,
                ),
                NORMALIZED_COL,
            ),
            (
                "char_tfidf",
                TfidfVectorizer(
                    analyzer="char_wb",
                    lowercase=True,
                    ngram_range=char_ngram,
                    min_df=min_df,
                    sublinear_tf=True,
                ),
                TEXT_COL,
            ),
        ],
        sparse_threshold=1.0,
    )
    return Pipeline(
        steps=[
            ("features", features),
            (
                "clf",
                LogisticRegression(
                    C=c_value,
                    max_iter=4000,
                    class_weight="balanced",
                    solver="lbfgs",
                ),
            ),
        ]
    )


def _classification_report_df(report: Dict[str, Dict[str, float]]) -> pd.DataFrame:
    rows: List[Dict[str, float | str]] = []
    for label, metrics in report.items():
        if isinstance(metrics, dict):
            row = {"label": label}
            row.update(metrics)
            rows.append(row)
    return pd.DataFrame(rows)


def _top_labels(classes: Iterable[str], probs: Iterable[float], k: int = 3) -> str:
    pairs = sorted(zip(classes, probs), key=lambda item: item[1], reverse=True)[:k]
    return "|".join(f"{label}:{score:.4f}" for label, score in pairs)


def _evaluate_predictions(y_true: pd.Series, y_pred: List[str]) -> dict[str, float]:
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
    }


def _split_score(
    *,
    all_labels: list[str],
    desired_holdout_counts: dict[str, int],
    train_df: pd.DataFrame,
    holdout_df: pd.DataFrame,
    requested_holdout_rows: int,
) -> tuple[int, int, int]:
    train_labels = set(train_df[TARGET_COL])
    holdout_labels = set(holdout_df[TARGET_COL])
    missing_from_train = sorted(set(all_labels) - train_labels)
    missing_from_holdout = sorted(set(all_labels) - holdout_labels)

    holdout_counts = holdout_df[TARGET_COL].value_counts().to_dict()
    per_label_deviation = sum(
        abs(int(holdout_counts.get(label, 0)) - int(desired_holdout_counts[label])) for label in all_labels
    )
    row_deviation = abs(len(holdout_df) - requested_holdout_rows)
    return (len(missing_from_train) + len(missing_from_holdout), per_label_deviation, row_deviation)


def _grouped_split_search(
    df: pd.DataFrame,
    *,
    holdout_size: float,
    split_seed: int,
    search_trials: int,
    stage_name: str,
) -> SplitResult:
    if not 0 < holdout_size < 1:
        raise ValueError(f"{stage_name}: holdout_size must be between 0 and 1.")

    labels = sorted(df[TARGET_COL].unique().tolist())
    label_totals = df[TARGET_COL].value_counts().to_dict()
    desired_holdout_counts = {
        label: max(1, round(total * holdout_size)) if total > 1 else total
        for label, total in label_totals.items()
    }
    requested_holdout_rows = round(len(df) * holdout_size)

    best_score: tuple[int, int, int] | None = None
    best_result: SplitResult | None = None

    for attempt in range(search_trials):
        random_state = split_seed + attempt
        splitter = GroupShuffleSplit(n_splits=1, test_size=holdout_size, random_state=random_state)
        train_idx, holdout_idx = next(splitter.split(df, groups=df[GROUP_COL]))

        train_df = df.iloc[train_idx].copy()
        holdout_df = df.iloc[holdout_idx].copy()

        score = _split_score(
            all_labels=labels,
            desired_holdout_counts=desired_holdout_counts,
            train_df=train_df,
            holdout_df=holdout_df,
            requested_holdout_rows=requested_holdout_rows,
        )
        if best_score is None or score < best_score:
            best_score = score
            best_result = SplitResult(
                train_df=train_df.sort_values([TARGET_COL, TEXT_COL, "row_id"]).reset_index(drop=True),
                holdout_df=holdout_df.sort_values([TARGET_COL, TEXT_COL, "row_id"]).reset_index(drop=True),
                metadata={
                    "stage_name": stage_name,
                    "split_mode": "grouped_random_search",
                    "split_seed": split_seed,
                    "chosen_random_state": random_state,
                    "search_trials": search_trials,
                    "requested_holdout_size": holdout_size,
                    "requested_holdout_rows": requested_holdout_rows,
                    "score": {
                        "missing_label_penalty": score[0],
                        "per_label_deviation": score[1],
                        "row_deviation": score[2],
                    },
                    "desired_holdout_counts": desired_holdout_counts,
                    "group_overlap_between_splits": 0,
                    "unique_train_groups": int(train_df[GROUP_COL].nunique()),
                    "unique_holdout_groups": int(holdout_df[GROUP_COL].nunique()),
                },
            )
            if score == (0, 0, 0):
                break

    if best_result is None:
        raise ValueError(f"{stage_name}: unable to create a grouped split.")
    return best_result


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


def _build_split_summary(
    full_df: pd.DataFrame,
    train_df: pd.DataFrame,
    validation_df: pd.DataFrame,
    test_df: pd.DataFrame,
) -> pd.DataFrame:
    labels = sorted(full_df[TARGET_COL].unique().tolist())
    rows: list[dict[str, int | str]] = []
    for label in labels:
        rows.append(
            {
                TARGET_COL: label,
                "total_rows": int((full_df[TARGET_COL] == label).sum()),
                "train_rows": int((train_df[TARGET_COL] == label).sum()),
                "validation_rows": int((validation_df[TARGET_COL] == label).sum()),
                "test_rows": int((test_df[TARGET_COL] == label).sum()),
            }
        )
    return pd.DataFrame(rows)


def _build_split_audit(
    full_df: pd.DataFrame,
    train_df: pd.DataFrame,
    validation_df: pd.DataFrame,
    test_df: pd.DataFrame,
) -> pd.DataFrame:
    split_by_row_id = {row_id: "train" for row_id in train_df["row_id"].tolist()}
    split_by_row_id.update({row_id: "validation" for row_id in validation_df["row_id"].tolist()})
    split_by_row_id.update({row_id: "test" for row_id in test_df["row_id"].tolist()})

    audit_df = full_df[
        ["row_id", "source_query_id", TEXT_COL, TARGET_COL, NORMALIZED_COL, GROUP_COL, "label_status"]
    ].copy()
    audit_df["split"] = audit_df["row_id"].map(split_by_row_id)
    return audit_df.sort_values(["split", TARGET_COL, TEXT_COL, "row_id"]).reset_index(drop=True)


def _run_trial(
    *,
    train_df: pd.DataFrame,
    validation_df: pd.DataFrame,
    params: dict[str, object],
) -> dict[str, object]:
    model = _build_pipeline(
        word_ngram=params["word_ngram"],
        char_ngram=params["char_ngram"],
        min_df=params["min_df"],
        c_value=params["c_value"],
    )
    model.fit(train_df[[TEXT_COL, NORMALIZED_COL]], train_df[TARGET_COL])
    predictions = model.predict(validation_df[[TEXT_COL, NORMALIZED_COL]])
    metrics = _evaluate_predictions(validation_df[TARGET_COL], predictions.tolist())
    return {
        "word_ngram": f"{params['word_ngram'][0]}_{params['word_ngram'][1]}",
        "char_ngram": f"{params['char_ngram'][0]}_{params['char_ngram'][1]}",
        "min_df": int(params["min_df"]),
        "c_value": float(params["c_value"]),
        **metrics,
    }


def _save_predictions(
    *,
    path: Path,
    split_name: str,
    df: pd.DataFrame,
    model: Pipeline,
) -> None:
    probabilities = model.predict_proba(df[[TEXT_COL, NORMALIZED_COL]])
    predictions = model.predict(df[[TEXT_COL, NORMALIZED_COL]])
    classes = [str(label) for label in model.named_steps["clf"].classes_]

    rows: list[dict[str, str]] = []
    for idx, query in enumerate(df[TEXT_COL].tolist()):
        prob_row = [float(value) for value in probabilities[idx]]
        rows.append(
            {
                "split": split_name,
                "row_id": str(df.iloc[idx]["row_id"]),
                "source_query_id": str(df.iloc[idx]["source_query_id"]),
                "user_query": query,
                "normalized_query": str(df.iloc[idx][NORMALIZED_COL]),
                "true_platform_context": str(df.iloc[idx][TARGET_COL]),
                "predicted_platform_context": str(predictions[idx]),
                "top_3_scores": _top_labels(classes, prob_row, k=3),
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the master-sheet lexical baseline.")
    parser.add_argument(
        "--dataset_csv",
        default=DEFAULT_DATASET_CSV,
        help="Master labeling CSV file.",
    )
    parser.add_argument(
        "--output_dir",
        default=DEFAULT_OUTPUT_DIR,
        help="Directory to save model artifacts and reports.",
    )
    parser.add_argument(
        "--validation_size",
        type=float,
        default=0.15,
        help="Validation fraction from the full filtered dataset.",
    )
    parser.add_argument(
        "--test_size",
        type=float,
        default=0.15,
        help="Test fraction from the full filtered dataset.",
    )
    parser.add_argument(
        "--split_seed",
        type=int,
        default=42,
        help="Base seed for grouped split search.",
    )
    parser.add_argument(
        "--split_search_trials",
        type=int,
        default=300,
        help="How many grouped split candidates to try per stage.",
    )
    parser.add_argument(
        "--exclude_status",
        action="append",
        default=["pending_client_clarification"],
        help="Label status to exclude. Repeat this flag for multiple statuses.",
    )
    parser.add_argument(
        "--include_needs_clarification",
        action="store_true",
        help="Include rows with needs_clarification=true.",
    )
    parser.add_argument(
        "--max_trials",
        type=int,
        default=16,
        help="Maximum number of hyperparameter trials to run.",
    )
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    dataset_csv = _resolve_path(base_dir, args.dataset_csv)
    output_dir = _resolve_path(base_dir, args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    full_df = _load_master_dataset(
        dataset_csv,
        exclude_needs_clarification=not args.include_needs_clarification,
        exclude_statuses=args.exclude_status,
    )
    if full_df[TARGET_COL].nunique() < 2:
        raise ValueError("Filtered dataset has fewer than 2 classes; cannot train baseline.")

    train_df, validation_df, test_df, split_metadata = _three_way_split(
        full_df,
        validation_size=args.validation_size,
        test_size=args.test_size,
        split_seed=args.split_seed,
        search_trials=args.split_search_trials,
    )
    if train_df[TARGET_COL].nunique() < 2:
        raise ValueError("Training split has fewer than 2 classes; cannot train baseline.")

    split_summary_df = _build_split_summary(full_df, train_df, validation_df, test_df)
    split_audit_df = _build_split_audit(full_df, train_df, validation_df, test_df)

    search_space = list(
        ParameterGrid(
            {
                "word_ngram": [(1, 1), (1, 2)],
                "char_ngram": [(3, 5), (4, 6)],
                "min_df": [1, 2],
                "c_value": [0.5, 1.0, 2.0, 4.0],
            }
        )
    )
    search_space = search_space[: max(1, args.max_trials)]

    trial_rows: list[dict[str, object]] = []
    for trial_idx, params in enumerate(search_space, start=1):
        result = _run_trial(train_df=train_df, validation_df=validation_df, params=params)
        result["trial_id"] = f"T{trial_idx:03d}"
        trial_rows.append(result)

    trial_df = pd.DataFrame(trial_rows).sort_values(
        ["macro_f1", "accuracy", "weighted_f1", "c_value"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)
    best_trial = trial_df.iloc[0].to_dict()
    best_params = {
        "word_ngram": tuple(int(value) for value in str(best_trial["word_ngram"]).split("_")),
        "char_ngram": tuple(int(value) for value in str(best_trial["char_ngram"]).split("_")),
        "min_df": int(best_trial["min_df"]),
        "c_value": float(best_trial["c_value"]),
    }

    validation_model = _build_pipeline(
        word_ngram=best_params["word_ngram"],
        char_ngram=best_params["char_ngram"],
        min_df=best_params["min_df"],
        c_value=best_params["c_value"],
    )
    validation_model.fit(train_df[[TEXT_COL, NORMALIZED_COL]], train_df[TARGET_COL])
    val_predictions = validation_model.predict(validation_df[[TEXT_COL, NORMALIZED_COL]])
    validation_metrics = _evaluate_predictions(validation_df[TARGET_COL], val_predictions.tolist())
    validation_report = classification_report(
        validation_df[TARGET_COL],
        val_predictions,
        output_dict=True,
        zero_division=0,
    )

    final_train_df = pd.concat([train_df, validation_df], ignore_index=True)
    final_model = _build_pipeline(
        word_ngram=best_params["word_ngram"],
        char_ngram=best_params["char_ngram"],
        min_df=best_params["min_df"],
        c_value=best_params["c_value"],
    )
    final_model.fit(final_train_df[[TEXT_COL, NORMALIZED_COL]], final_train_df[TARGET_COL])

    test_predictions = final_model.predict(test_df[[TEXT_COL, NORMALIZED_COL]])
    test_metrics = _evaluate_predictions(test_df[TARGET_COL], test_predictions.tolist())
    test_report = classification_report(
        test_df[TARGET_COL],
        test_predictions,
        output_dict=True,
        zero_division=0,
    )
    labels = [str(label) for label in final_model.named_steps["clf"].classes_]
    confusion_df = pd.DataFrame(
        confusion_matrix(test_df[TARGET_COL], test_predictions, labels=labels),
        index=labels,
        columns=labels,
    ).reset_index(names="true_label")

    model_file = output_dir / "model_single_intent.joblib"
    joblib.dump(final_model, model_file)

    full_df.to_csv(output_dir / "filtered_master_dataset.csv", index=False)
    train_df.to_csv(output_dir / "train_split.csv", index=False)
    validation_df.to_csv(output_dir / "validation_split.csv", index=False)
    test_df.to_csv(output_dir / "test_split.csv", index=False)
    split_summary_df.to_csv(output_dir / "split_summary.csv", index=False)
    split_audit_df.to_csv(output_dir / "split_audit.csv", index=False)
    trial_df.to_csv(output_dir / "hyperparameter_trials.csv", index=False)
    confusion_df.to_csv(output_dir / "test_confusion_matrix.csv", index=False)
    _classification_report_df(validation_report).to_csv(output_dir / "validation_classification_report.csv", index=False)
    _classification_report_df(test_report).to_csv(output_dir / "test_classification_report.csv", index=False)
    _save_predictions(
        path=output_dir / "validation_predictions.csv",
        split_name="validation",
        df=validation_df,
        model=validation_model,
    )
    _save_predictions(
        path=output_dir / "test_predictions.csv",
        split_name="test",
        df=test_df,
        model=final_model,
    )

    metadata = {
        "created_at_utc": _now_utc(),
        "dataset_csv": str(dataset_csv),
        "output_dir": str(output_dir),
        "model_family": "tfidf_plus_logistic_regression",
        "epochs_applicable": False,
        "training_input_columns": [TEXT_COL],
        "training_target_column": TARGET_COL,
        "filtering": {
            "exclude_needs_clarification": not args.include_needs_clarification,
            "excluded_statuses": list(args.exclude_status),
        },
        "dataset_summary": {
            "filtered_rows": int(len(full_df)),
            "num_classes": int(full_df[TARGET_COL].nunique()),
            "class_counts": full_df[TARGET_COL].value_counts().sort_index().to_dict(),
        },
        "split_metadata": split_metadata,
        "best_trial": best_trial,
        "best_params": {
            "word_ngram": list(best_params["word_ngram"]),
            "char_ngram": list(best_params["char_ngram"]),
            "min_df": best_params["min_df"],
            "c_value": best_params["c_value"],
        },
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "artifact_files": {
            "model": model_file.name,
            "validation_report": "validation_classification_report.csv",
            "test_report": "test_classification_report.csv",
            "test_predictions": "test_predictions.csv",
        },
    }
    with open(output_dir / "training_metadata.json", "w", encoding="utf-8") as file_obj:
        json.dump(metadata, file_obj, indent=2)

    print(f"Filtered rows: {len(full_df)}")
    print(f"Classes: {full_df[TARGET_COL].nunique()}")
    print(
        "Split sizes: "
        f"train={len(train_df)} validation={len(validation_df)} test={len(test_df)}"
    )
    print(
        "Best validation trial: "
        f"macro_f1={best_trial['macro_f1']:.4f} "
        f"accuracy={best_trial['accuracy']:.4f} "
        f"params={{word_ngram={best_params['word_ngram']}, "
        f"char_ngram={best_params['char_ngram']}, "
        f"min_df={best_params['min_df']}, c_value={best_params['c_value']}}}"
    )
    print(
        "Final test metrics: "
        f"accuracy={test_metrics['accuracy']:.4f} "
        f"macro_f1={test_metrics['macro_f1']:.4f} "
        f"weighted_f1={test_metrics['weighted_f1']:.4f}"
    )
    print(f"Artifacts written to: {output_dir}")


if __name__ == "__main__":
    main()

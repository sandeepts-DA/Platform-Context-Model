#!/usr/bin/env python3
"""Score ad hoc queries with the embedding-based multi-head router model."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import joblib
import pandas as pd

from embedding_model_utils import (
    VertexTextEmbedder,
    build_feature_text,
    configure_google_credentials,
    read_google_project_id,
    top_labels,
)


DEFAULT_MODEL_DIR = "../model/master_label_embedding_multitask_v1_relabel_settlement_2026_07_06"
DEFAULT_AUX_TARGETS = (
    "primary_intent",
    "instrument_family",
    "measurement_parameter",
    "threshold_type",
    "time_scope",
)


def _resolve_path(base_dir: Path, raw_path: str) -> Path:
    path = Path(raw_path)
    if not path.is_absolute():
        path = (base_dir / path).resolve()
    return path


def _read_queries(args: argparse.Namespace) -> list[str]:
    queries: list[str] = []
    if args.queries_file:
        queries.extend(Path(args.queries_file).read_text(encoding="utf-8").splitlines())
    if args.queries:
        queries.extend(args.queries)
    if not queries and not sys.stdin.isatty():
        queries.extend(sys.stdin.read().splitlines())

    cleaned = [query.strip() for query in queries if query.strip()]
    if not cleaned:
        raise SystemExit("No queries provided. Pass queries as args, --queries-file, or stdin.")
    return cleaned


def _metadata_aux_targets(metadata: dict[str, object]) -> tuple[str, ...]:
    raw_targets = metadata.get("aux_targets")
    if not isinstance(raw_targets, list):
        return DEFAULT_AUX_TARGETS

    cleaned_targets = [str(target).strip() for target in raw_targets if str(target).strip()]
    return tuple(cleaned_targets) if cleaned_targets else DEFAULT_AUX_TARGETS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queries", nargs="*", help="Queries to score.")
    parser.add_argument("--model-dir", default=DEFAULT_MODEL_DIR, help="Directory containing embedding model artifacts.")
    parser.add_argument("--queries-file", help="Optional text file with one query per line.")
    parser.add_argument("--top-k", type=int, default=3, help="How many top main-task scores to show.")
    parser.add_argument("--show-aux", action="store_true", help="Include auxiliary target predictions.")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of CSV.")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    model_dir = _resolve_path(base_dir, args.model_dir)
    metadata = json.loads((model_dir / "training_metadata.json").read_text(encoding="utf-8"))
    aux_targets = _metadata_aux_targets(metadata)

    configure_google_credentials(base_dir)
    project_id = read_google_project_id(base_dir)
    cache_file = Path(metadata["embedding_backend"]["cache_file"])
    embedder = VertexTextEmbedder(project_id=project_id, cache_path=cache_file)

    main_model = joblib.load(model_dir / "model_platform_context_primary.joblib")
    aux_models = {
        target: joblib.load(model_dir / f"model_{target}.joblib")
        for target in aux_targets
        if (model_dir / f"model_{target}.joblib").exists()
    }

    queries = _read_queries(args)
    normalized_queries = [build_feature_text(query) for query in queries]
    embeddings = embedder.encode(normalized_queries)

    main_probabilities = main_model.predict_proba(embeddings)
    main_predictions = main_model.predict(embeddings)
    main_classes = [str(label) for label in main_model.classes_]

    results: list[dict[str, str]] = []
    for idx, query in enumerate(queries, start=1):
        row = {
            "query_id": f"Q{idx:03d}",
            "user_query": query,
            "normalized_query": normalized_queries[idx - 1],
            "predicted_platform_context": str(main_predictions[idx - 1]),
            "top_scores": top_labels(main_classes, main_probabilities[idx - 1], k=args.top_k),
        }
        if args.show_aux:
            emb = embeddings[idx - 1 : idx]
            for target, model in aux_models.items():
                row[f"predicted_{target}"] = str(model.predict(emb)[0])
        results.append(row)

    if args.json:
        json.dump(results, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return

    pd.DataFrame(results).to_csv(sys.stdout, index=False)


if __name__ == "__main__":
    main()

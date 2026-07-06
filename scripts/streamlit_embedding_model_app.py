#!/usr/bin/env python3
"""Streamlit app for testing the embedding-based geotechnical model."""

from __future__ import annotations

import io
import json
from pathlib import Path, PureWindowsPath
from typing import Iterable

import joblib
import pandas as pd
import streamlit as st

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
QUERY_COLUMN_CANDIDATES = ("user_query", "query", "text", "prompt")


def _resolve_path(base_dir: Path, raw_path: str) -> Path:
    raw_value = str(raw_path).strip()
    if len(raw_value) >= 3 and raw_value[1] == ":" and raw_value[2] in ("\\", "/"):
        windows_path = PureWindowsPath(raw_value)
        if Path("/mnt").exists():
            drive = windows_path.drive.rstrip(":").lower()
            return (Path("/mnt") / drive / Path(*windows_path.parts[1:])).resolve()
        return Path(raw_value)

    path = Path(raw_value).expanduser()
    if not path.is_absolute():
        path = (base_dir / path).resolve()
    return path


def _metadata_aux_targets(metadata: dict[str, object]) -> tuple[str, ...]:
    raw_targets = metadata.get("aux_targets")
    if not isinstance(raw_targets, list):
        return DEFAULT_AUX_TARGETS

    cleaned_targets = [str(target).strip() for target in raw_targets if str(target).strip()]
    return tuple(cleaned_targets) if cleaned_targets else DEFAULT_AUX_TARGETS


@st.cache_resource(show_spinner=False)
def load_model_bundle(model_dir_raw: str):
    base_dir = Path(__file__).resolve().parent
    model_dir = _resolve_path(base_dir, model_dir_raw)
    metadata = json.loads((model_dir / "training_metadata.json").read_text(encoding="utf-8"))
    aux_targets = _metadata_aux_targets(metadata)

    configure_google_credentials(base_dir)
    project_id = read_google_project_id(base_dir)
    cache_file = _resolve_path(base_dir, metadata["embedding_backend"]["cache_file"])
    embedder = VertexTextEmbedder(project_id=project_id, cache_path=cache_file)

    main_model = joblib.load(model_dir / "model_platform_context_primary.joblib")
    aux_models = {
        target: joblib.load(model_dir / f"model_{target}.joblib")
        for target in aux_targets
        if (model_dir / f"model_{target}.joblib").exists()
    }

    return {
        "model_dir": model_dir,
        "metadata": metadata,
        "aux_targets": aux_targets,
        "embedder": embedder,
        "main_model": main_model,
        "aux_models": aux_models,
    }


def score_queries(
    queries: Iterable[str],
    *,
    bundle: dict,
    top_k: int = 3,
    show_aux: bool = True,
) -> pd.DataFrame:
    cleaned_queries = [str(query).strip() for query in queries if str(query).strip()]
    if not cleaned_queries:
        return pd.DataFrame()

    normalized_queries = [build_feature_text(query) for query in cleaned_queries]
    embeddings = bundle["embedder"].encode(normalized_queries)

    main_model = bundle["main_model"]
    aux_models = bundle["aux_models"]
    main_probabilities = main_model.predict_proba(embeddings)
    main_predictions = main_model.predict(embeddings)
    main_classes = [str(label) for label in main_model.classes_]

    rows: list[dict[str, str]] = []
    for idx, query in enumerate(cleaned_queries, start=1):
        row = {
            "query_id": f"Q{idx:03d}",
            "user_query": query,
            "normalized_query": normalized_queries[idx - 1],
            "predicted_platform_context": str(main_predictions[idx - 1]),
            "top_scores": top_labels(main_classes, main_probabilities[idx - 1], k=top_k),
        }
        if show_aux:
            emb = embeddings[idx - 1 : idx]
            for target, model in aux_models.items():
                row[f"predicted_{target}"] = str(model.predict(emb)[0])
        rows.append(row)

    return pd.DataFrame(rows)


def _detect_query_column(df: pd.DataFrame) -> str | None:
    lowered = {col.lower(): col for col in df.columns}
    for candidate in QUERY_COLUMN_CANDIDATES:
        if candidate in lowered:
            return lowered[candidate]
    return None


def _read_uploaded_table(uploaded_file) -> pd.DataFrame:
    suffix = Path(uploaded_file.name).suffix.lower()
    payload = uploaded_file.getvalue()
    if suffix == ".csv":
        return pd.read_csv(io.BytesIO(payload), dtype=str).fillna("")
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(io.BytesIO(payload), dtype=str).fillna("")
    raise ValueError(f"Unsupported table format: {suffix}")


def _uploaded_queries(uploaded_file, query_col: str | None = None) -> tuple[list[str], str | None, pd.DataFrame | None]:
    suffix = Path(uploaded_file.name).suffix.lower()
    if suffix == ".txt":
        text = uploaded_file.getvalue().decode("utf-8-sig")
        queries = [line.strip() for line in text.splitlines() if line.strip()]
        return queries, None, None

    if suffix in {".csv", ".xlsx", ".xls"}:
        df = _read_uploaded_table(uploaded_file)
        selected_query_col = query_col or _detect_query_column(df)
        if selected_query_col is None:
            return [], None, df
        queries = [str(value).strip() for value in df[selected_query_col].tolist() if str(value).strip()]
        return queries, selected_query_col, df

    return [], None, None


def _merge_uploaded_and_scored(source_df: pd.DataFrame, scored_df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Append scored columns without duplicating names already present in the upload."""

    existing_columns = set(source_df.columns)
    renamed_columns: dict[str, str] = {}

    for column in scored_df.columns:
        if column not in existing_columns:
            continue

        candidate = f"embed_{column}"
        suffix = 2
        while candidate in existing_columns or candidate in renamed_columns.values():
            candidate = f"embed_{column}_{suffix}"
            suffix += 1
        renamed_columns[column] = candidate

    if renamed_columns:
        scored_df = scored_df.rename(columns=renamed_columns)

    merged_df = pd.concat([source_df.reset_index(drop=True), scored_df.reset_index(drop=True)], axis=1)
    return merged_df, list(renamed_columns.values())


st.set_page_config(page_title="Embedding Model Tester", layout="wide")
st.title("Embedding Model Tester")
st.caption("Test the embedding-based geotechnical classifier on single queries or uploaded files.")

with st.sidebar:
    st.markdown("### Settings")
    model_dir = st.text_input("Model Directory", value=DEFAULT_MODEL_DIR)
    top_k = st.slider("Top-k Scores", min_value=1, max_value=5, value=3)
    show_aux = st.checkbox("Show Auxiliary Predictions", value=True)
    st.caption("Default model points to the packaged latest relabeled embedding artifact.")
    st.caption("Uses Vertex text-embedding-004 with cached local embeddings where available.")

try:
    with st.spinner("Loading embedding model..."):
        bundle = load_model_bundle(model_dir)
except Exception as exc:
    st.error(f"Failed to load model bundle: {exc}")
    st.stop()

metadata = bundle["metadata"]
summary = metadata.get("dataset_summary", {})
main_metrics = metadata.get("main_head", {}).get("test_metrics", {})

with st.expander("Model Summary", expanded=False):
    col1, col2, col3 = st.columns(3)
    col1.metric("Filtered Rows", summary.get("filtered_rows", ""))
    col2.metric("Main Classes", summary.get("num_main_classes", ""))
    col3.metric("Test Accuracy", f"{float(main_metrics.get('accuracy', 0.0)):.4f}")
    st.write("Main target:", metadata.get("main_target", ""))
    st.write("Aux targets:", ", ".join(bundle.get("aux_targets", ())))
    st.write("Model dir:", str(bundle["model_dir"]))

tab_single, tab_upload = st.tabs(["Single Query", "File Upload"])

with tab_single:
    st.subheader("Score One Query")
    single_query = st.text_area(
        "Enter user query",
        placeholder="Is there any irregularities in the site ?",
        height=120,
    )

    if st.button("Run Single Query", type="primary"):
        if not single_query.strip():
            st.warning("Enter a query first.")
        else:
            with st.spinner("Scoring query..."):
                result_df = score_queries([single_query], bundle=bundle, top_k=top_k, show_aux=show_aux)
            if result_df.empty:
                st.warning("No result returned.")
            else:
                row = result_df.iloc[0]
                st.success(f"Predicted platform context: {row['predicted_platform_context']}")
                st.dataframe(result_df, use_container_width=True, hide_index=True)

with tab_upload:
    st.subheader("Score Uploaded File")
    st.caption(
        "Upload a `.csv` or Excel file with a query column, or a `.txt` file with one query per line."
    )
    uploaded_file = st.file_uploader("Upload CSV, Excel, or TXT", type=["csv", "xlsx", "xls", "txt"])

    if uploaded_file is not None:
        detected_query_col = None
        source_df = None
        suffix = Path(uploaded_file.name).suffix.lower()

        if suffix in {".csv", ".xlsx", ".xls"}:
            _, detected_query_col, source_df = _uploaded_queries(uploaded_file)
            if source_df is None or source_df.empty:
                st.warning("The uploaded table is empty.")
                st.stop()

            query_col_options = [str(col) for col in source_df.columns]
            default_index = query_col_options.index(detected_query_col) if detected_query_col in query_col_options else 0
            selected_query_col = st.selectbox(
                "Query column",
                options=query_col_options,
                index=default_index,
                help="Choose the column that contains the user queries to score.",
            )
            queries, query_col, source_df = _uploaded_queries(uploaded_file, query_col=selected_query_col)
            st.dataframe(source_df.head(10), use_container_width=True, hide_index=True)
        else:
            queries, query_col, source_df = _uploaded_queries(uploaded_file)

        if not queries:
            st.warning("No usable queries found in the uploaded file.")
        else:
            st.write(f"Detected {len(queries)} queries.")
            if query_col:
                st.caption(f"Using query column: `{query_col}`")

            if st.button("Run Uploaded Queries", type="primary"):
                with st.spinner("Scoring uploaded queries..."):
                    results_df = score_queries(queries, bundle=bundle, top_k=top_k, show_aux=show_aux)
                if source_df is not None and query_col:
                    filtered_source_df = source_df[source_df[query_col].astype(str).str.strip().ne("")].reset_index(drop=True)
                    results_df, renamed_columns = _merge_uploaded_and_scored(filtered_source_df, results_df)
                    if renamed_columns:
                        st.info(
                            "Some score columns were renamed to avoid duplicates in the uploaded file: "
                            + ", ".join(f"`{col}`" for col in renamed_columns)
                        )
                st.dataframe(results_df, use_container_width=True, hide_index=True)
                st.download_button(
                    "Download Results CSV",
                    data=results_df.to_csv(index=False).encode("utf-8"),
                    file_name="embedding_model_results.csv",
                    mime="text/csv",
                )

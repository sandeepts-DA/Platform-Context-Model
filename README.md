# Platform Context Model

This repository is a packaged team-share bundle for the latest embedding-based geotechnical platform-context classifier.

The production inference contract is simple:

- Input: `user_query`
- Main output: `platform_context_primary`
- Optional explainability outputs: auxiliary predictions such as `primary_intent` and `time_scope`

The packaged default model is:

- `model/master_label_embedding_multitask_v1_relabel_settlement_2026_07_06`

## Purpose

This package is intended to help the team:

- score single user queries from the command line
- test uploaded files in a Streamlit UI
- review the latest labeled data and train/test splits
- inspect model reports and comparison workbooks
- retrain the embedding model when the labeled dataset is updated

## Repository Structure

| Path | Purpose |
|---|---|
| `model/master_label_embedding_multitask_v1_relabel_settlement_2026_07_06/` | Latest packaged embedding model artifact with trained `joblib` heads, metadata, predictions, and reports |
| `model/cached_master_query_embeddings_vertex.pkl` | Shared cached Vertex embeddings used during training and inference |
| `input_data/router_labeling_master_combined_v1.csv` | Current relabeled master dataset used for the latest training run |
| `input_data/user_query_converted_from_excel.csv` | Earlier user-query source file kept for traceability |
| `train_test_data/` | Filtered dataset and grouped train, validation, and test split exports |
| `labeling/` | Label policy, schema notes, labeling config, settlement relabel audit, and supporting guidance |
| `scripts/` | CLI scorer, Streamlit app, embedding trainer, shared utilities, and reference baseline scripts |
| `reports/` | Model-creation notes, TL-facing comparison summaries, and presentation-ready Excel reports |
| `.streamlit/secrets.toml.example` | Example secrets file showing where `google_project_id` should be placed |
| `google_credentials.example.json` | Example Google credentials file name placeholder |

## Model Summary

### Current production model

- Model family: `vertex_embedding_plus_multitask_logistic_heads`
- Embedding backend: Vertex AI `text-embedding-004`
- Runtime text input: `user_query`
- Embedded text form: normalized query text created by masking IDs, site tokens, type codes, and bare numbers
- Main target: `platform_context_primary`
- Auxiliary targets:
  - `primary_intent`
  - `instrument_family`
  - `measurement_parameter`
  - `threshold_type`
  - `time_scope`

### Why this model exists

This model replaces the earlier TF-IDF-only baseline with a stronger embedding-based approach that is better suited for:

- anomaly phrasing
- paraphrases
- wording drift
- short messy real-user queries

The model still predicts the final route from only the query text, but during training it also learns hidden geotechnical structure through the auxiliary heads.

### Latest packaged metrics

From `training_metadata.json` for `master_label_embedding_multitask_v1_relabel_settlement_2026_07_06`:

- filtered rows: `469`
- main routing classes: `9`
- split sizes: `train=327`, `validation=71`, `test=71`
- main-head validation accuracy: `0.8592`
- main-head test accuracy: `0.8732`
- main-head test macro F1: `0.8961`
- main-head test weighted F1: `0.8690`

## Data Used By The Model

### Main input file

- `input_data/router_labeling_master_combined_v1.csv`

### Raw source shape

- raw rows in source file at training time: `470`
- rows retained after filtering: `469`

### Core columns used in the current model

| Column | Role in current model |
|---|---|
| `user_query` | Only runtime text input used at inference |
| `platform_context_primary` | Main training target |
| `primary_intent` | Auxiliary training target |
| `instrument_family` | Auxiliary training target |
| `measurement_parameter` | Auxiliary training target |
| `threshold_type` | Auxiliary training target |
| `time_scope` | Auxiliary training target |
| `needs_clarification` | Used to exclude unresolved rows |
| `label_status` | Used to exclude blocked statuses such as `pending_client_clarification` |

### Important dataset columns preserved for labeling and audit

These columns are included in the dataset for labeling traceability, review, and future modeling work, but they are not direct runtime features in the current packaged model:

- `source_query_id`
- `batch_item_id`
- `source_platform_contexts_from_combined`
- `source_label_count`
- `batch_theme`
- `location_scope`
- `threshold_state`
- `polarity_direction`
- `aggregation_op`
- `ranking_op`
- `comparison_axis`
- `data_quality_flag`
- `depth_axis`
- `output_granularity`
- `platform_context_secondary`
- `mapping_reason_codes`
- `clarification_reason`
- `annotator`
- `reviewer`
- `notes`

### Query normalization used before embedding

The embedding pipeline does not send raw query text unchanged. Before embedding, the scorer normalizes each query by:

- removing depth suffixes such as `_Depth-10m`
- masking known zone names to `ZONE`
- masking known instrument type codes to `TYPE`
- masking structured instrument IDs to `INSTR_ID`
- removing standalone bare numbers
- collapsing extra whitespace

This helps the encoder focus more on intent wording than on project-specific IDs.

## Platform Context Classes

The latest packaged model predicts one of these primary route labels:

- `compound_instruments`
- `derived_instruments`
- `elapsed_time`
- `hierarchy`
- `inclinometers`
- `instrument_model`
- `review_levels`
- `settlement_polarity`
- `status`

## Packaged Inference Outputs

### Main output

The scorer always returns:

- `query_id`
- `user_query`
- `normalized_query`
- `predicted_platform_context`
- `top_scores`

### Auxiliary outputs

If `--show-aux` is enabled in the CLI or the Streamlit checkbox is enabled, the scorer also returns:

- `predicted_primary_intent`
- `predicted_instrument_family`
- `predicted_measurement_parameter`
- `predicted_threshold_type`
- `predicted_time_scope`

## Credentials And Secrets

Secrets are intentionally not committed to this repository.

You must supply both of these before scoring queries or running the Streamlit app:

- `google_credentials.json`
- `.streamlit/secrets.toml`

Use the packaged examples as templates:

- `google_credentials.example.json`
- `.streamlit/secrets.toml.example`

### Expected secrets values

The current scripts expect:

- `google_credentials.json` somewhere in this repository tree
- `.streamlit/secrets.toml` somewhere in this repository tree
- a `google_project_id` entry inside `.streamlit/secrets.toml`

Example `secrets.toml`:

```toml
google_project_id = "your-gcp-project-id"
```

## Setup

### Python dependencies

Install the packaged dependencies:

```bash
pip install -r requirements.txt
```

Current `requirements.txt` includes:

- `pandas`
- `numpy`
- `scikit-learn`
- `joblib`
- `streamlit`
- `openpyxl`
- `google-cloud-aiplatform`
- `google-cloud-storage>=3.0.0`

### Recommended working directory

Most commands below assume you are inside:

```bash
scripts/
```

## CLI Scoring

### Score one query

```bash
python score_embedding_multitask_model.py --show-aux "Is there any irregularities in the site ?"
```

### Score a settlement query

```bash
python score_embedding_multitask_model.py --show-aux "What is the maximum settlement at Victoria Road Crossover?"
```

### Score queries from a text file

```bash
python score_embedding_multitask_model.py --queries-file queries.txt --show-aux
```

### Score queries from standard input

```bash
printf "Is there any irregularities in the site ?\nWhat is the maximum settlement at Victoria Road Crossover?\n" | python score_embedding_multitask_model.py --show-aux
```

### JSON output

```bash
python score_embedding_multitask_model.py --show-aux --json "What is the maximum settlement at Victoria Road Crossover?"
```

## Streamlit App

Run the testing UI:

```bash
streamlit run streamlit_embedding_model_app.py
```

The Streamlit app supports:

- scoring one query interactively
- uploading `.csv`, `.xlsx`, `.xls`, or `.txt` files
- choosing whether to show auxiliary predictions
- exporting scored results

### Upload file behavior

For table uploads, the app looks for one of these query columns:

- `user_query`
- `query`
- `text`
- `prompt`

For `.txt` uploads, it expects one query per line.

The app also handles duplicate output column names by renaming the scored columns with an `embed_` prefix when needed.

## Training And Retraining

### Main training script

```bash
python train_master_label_embedding_multitask.py
```

This script:

1. loads the master dataset
2. filters unresolved rows
3. builds normalized query text
4. creates grouped train, validation, and test splits
5. generates or reuses cached Vertex embeddings
6. trains a calibrated class-balanced main head
7. trains the auxiliary heads
8. writes artifacts, predictions, metrics, and metadata

### Reference baseline script

The lexical baseline is retained for comparison only:

```bash
python train_master_label_baseline.py
```

## Key Artifacts In The Latest Model Folder

Inside `model/master_label_embedding_multitask_v1_relabel_settlement_2026_07_06/`:

- `model_platform_context_primary.joblib`
- `model_primary_intent.joblib`
- `model_instrument_family.joblib`
- `model_measurement_parameter.joblib`
- `model_threshold_type.joblib`
- `model_time_scope.joblib`
- `training_metadata.json`
- `test_classification_report_platform_context_primary.csv`
- `test_confusion_matrix_platform_context_primary.csv`
- `test_predictions_platform_context_primary.csv`
- `test_predictions_aux_targets.csv`
- `validation_predictions_platform_context_primary.csv`
- `validation_predictions_aux_targets.csv`
- `hyperparameter_trials_main_head.csv`

## Labeling And Audit References

Useful files in `labeling/`:

- `PRIMARY_LABEL_POLICY.md`
- `router_labeling_guideline_v1.md`
- `router_platform_context_mapping_spec_v1.md`
- `SCHEMA_V2.md`
- `config.py`
- `relabel_audit_instrument_model_to_settlement_polarity_2026-07-06.csv`
- `settlement_polarity_rows_2026-07-06.csv`

These files help explain:

- how the platform-context labels are defined
- why certain settlement queries were relabeled
- how the newer schema differs from flatter earlier labeling

## Reports Included

Useful reporting files in `reports/`:

- `EMBEDDING_MODEL_CREATION.md`
- `TL_MODEL_COMPARISON_REPORT.md`
- `TL_USER_QUERY_VS_AUX_LABELING_REPORT.md`
- `platform_context_model_comparison.xlsx`
- `latest_aux_labeling_model_updated_1.xlsx`
- `original_user_query_platform_context_model.xlsx`

These are intended for model review, TL updates, and side-by-side performance comparison.

## Notes And Limitations

- This package depends on Vertex AI access at inference time for any query text not already present in the local embedding cache.
- Cached embeddings reduce repeat API calls but do not remove the need for valid Google credentials.
- The auxiliary heads improve geotechnical structure learning, but the primary production route is still `platform_context_primary`.
- The lexical baseline is included as a benchmark and fallback reference, not as the preferred production model.

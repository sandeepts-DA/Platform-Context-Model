# Embedding Model Creation

## Overview

This folder contains an embedding-based multi-task geotechnical query classifier built as a stronger alternative to the TF-IDF baseline.

- Main task: `platform_context_primary`
- Auxiliary tasks:
  - `primary_intent`
  - `instrument_family`
  - `measurement_parameter`
  - `threshold_type`
  - `time_scope`

The model uses a frozen Vertex AI text encoder and trains calibrated, class-balanced logistic heads on top of the embeddings.

## Files

- Trainer: [train_master_label_embedding_multitask.py](/mnt/c/Users/maxwe/mission-explore-28-01-2026/gmm_sandbox/Baseline From Scratch/model_artifacts/master_label_baseline_smoke/train_master_label_embedding_multitask.py)
- Scorer: [score_embedding_multitask_model.py](/mnt/c/Users/maxwe/mission-explore-28-01-2026/gmm_sandbox/Baseline From Scratch/model_artifacts/master_label_baseline_smoke/score_embedding_multitask_model.py)
- Shared utils: [embedding_model_utils.py](/mnt/c/Users/maxwe/mission-explore-28-01-2026/gmm_sandbox/Baseline From Scratch/model_artifacts/master_label_baseline_smoke/embedding_model_utils.py)
- Dataset: [router_labeling_master_combined_v1.csv](/mnt/c/Users/maxwe/mission-explore-28-01-2026/gmm_sandbox/Baseline From Scratch/model_artifacts/master_label_baseline_smoke/router_labeling_master_combined_v1.csv)
- Final artifact dir: [master_label_embedding_multitask_v1](/mnt/c/Users/maxwe/mission-explore-28-01-2026/gmm_sandbox/Baseline From Scratch/model_artifacts/master_label_baseline_smoke/master_label_embedding_multitask_v1)
- Training metadata: [training_metadata.json](/mnt/c/Users/maxwe/mission-explore-28-01-2026/gmm_sandbox/Baseline From Scratch/model_artifacts/master_label_baseline_smoke/master_label_embedding_multitask_v1/training_metadata.json)

## Input File

- Input CSV: [router_labeling_master_combined_v1.csv](/mnt/c/Users/maxwe/mission-explore-28-01-2026/gmm_sandbox/Baseline From Scratch/model_artifacts/master_label_baseline_smoke/router_labeling_master_combined_v1.csv)
- Raw row count in file: `470`
- Raw column count: `29`

## Input Columns

The input CSV contains these headers:

```text
batch_item_id
source_query_id
user_query
source_platform_contexts_from_combined
source_label_count
batch_theme
primary_intent
instrument_family
measurement_parameter
location_scope
time_scope
threshold_type
threshold_state
polarity_direction
aggregation_op
ranking_op
comparison_axis
data_quality_flag
depth_axis
output_granularity
platform_context_primary
platform_context_secondary
mapping_reason_codes
needs_clarification
clarification_reason
annotator
reviewer
label_status
notes
```

## How Data Is Used

### Query Input

- `user_query`
  - This is the only user-text input used at inference.
  - It is cleaned, whitespace-normalized, and converted into `normalized_query`.

- `normalized_query`
  - This is not stored in the raw CSV.
  - It is created during training by masking IDs, zone names, type codes, and bare numbers.
  - Vertex embeddings are generated from this normalized text.

### Main Prediction Target

- `platform_context_primary`
  - Main supervised target.
  - The calibrated main classifier head predicts this label.

### Auxiliary Prediction Targets

- `primary_intent`
  - Auxiliary head.
  - Helps the model learn the operation type behind the query.

- `instrument_family`
  - Auxiliary head.
  - Helps the model learn the sensor/instrument domain.

- `measurement_parameter`
  - Auxiliary head.
  - Helps the model learn the physical quantity being requested.

- `threshold_type`
  - Auxiliary head.
  - Helps the model learn review/limit semantics such as alert, alarm, trigger, AAA, or none.

- `time_scope`
  - Auxiliary head.
  - Helps the model learn whether the query refers to current, recent, historical, weekly, monthly, or baseline windows.

### Filtering and Eligibility Columns

- `needs_clarification`
  - Used to exclude unresolved queries by default.
  - Rows where this is `true` are dropped unless explicitly included.

- `label_status`
  - Used to exclude blocked statuses.
  - Current default exclusion is `pending_client_clarification`.

### Split and Audit Columns

- `source_query_id`
  - Required for row traceability and prediction reports.

- `batch_item_id`
  - Preserved for traceability in the raw dataset, but not used directly as a model feature.

- `row_id`
  - Generated during training.
  - Used for split tracking and artifact outputs.

- `split_group`
  - Generated from `normalized_query`.
  - Used for grouped train/validation/test splitting to reduce template leakage.

### Context Columns Preserved but Not Used as Direct Model Inputs

These columns stay in the dataset and are valuable for annotation context, auditing, and future model design, but are not passed into the current embedding classifier as direct features:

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

## Effective Training Data

After filtering:

- Rows after main filters: `469`
- Rows dropped for missing auxiliary targets: `0`
- Final rows used by the embedding model: `469`

All required training targets were populated for the retained rows.

## Encoder and Auth

- Encoder: Vertex AI `text-embedding-004`
- Project ID source: `.streamlit/secrets.toml` via `google_project_id`
- Credentials source: `google_credentials.json`
- Local embedding cache: [cached_master_query_embeddings_vertex.pkl](/mnt/c/Users/maxwe/mission-explore-28-01-2026/gmm_sandbox/Baseline From Scratch/model_artifacts/master_label_baseline_smoke/cached_master_query_embeddings_vertex.pkl)

The model uses normalized query text as the embedding input, not raw query IDs or metadata.

## Training Design

1. Load and filter the combined dataset.
2. Normalize each query into `normalized_query`.
3. Validate that the main target and all auxiliary target columns are non-empty.
4. Create grouped train/validation/test splits from `normalized_query` to reduce template leakage.
5. Generate and cache Vertex embeddings for normalized queries.
6. Train a calibrated main head for `platform_context_primary`.
7. Train auxiliary balanced heads for `primary_intent`, `instrument_family`, `measurement_parameter`, `threshold_type`, and `time_scope`.
8. Save model artifacts, predictions, metrics, and metadata.

## Commands

Train the embedding model:

```bash
python train_master_label_embedding_multitask.py
```

Score a query:

```bash
python score_embedding_multitask_model.py --model-dir master_label_embedding_multitask_v1 --show-aux "Is there any irregularities in the site ?"
```

## Final Training Snapshot

From the current `master_label_embedding_multitask_v1` artifact:

- Filtered rows: `469`
- Main classes: `9`
- Split sizes: `train=327`, `validation=71`, `test=71`
- Main-head best validation trial:
  - `c_value=0.25`
  - `validation accuracy=0.8592`
  - `validation macro_f1=0.8772`
- Final main-head test metrics:
  - `accuracy=0.9155`
  - `macro_f1=0.9289`
  - `weighted_f1=0.9151`

## Why This Model

Compared with the TF-IDF baseline, this version is intended to be stronger on:

- anomaly phrasing
- paraphrases
- wording drift
- shorter messy user queries

It also exposes auxiliary predictions that help explain why the main class was chosen.

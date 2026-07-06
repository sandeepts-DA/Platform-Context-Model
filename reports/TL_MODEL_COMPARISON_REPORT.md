# Platform Context Model Comparison Report

Date: 2026-07-03

## Purpose

This note compares:

1. the original lexical single-head model
2. the latest embedding-based multitask model with richer labeling

The goal is to support a decision on whether we should move from the first model to the latest model for platform context routing.

## Models Compared

### Model A: Original lexical baseline

- Inference input: `user_query` only
- Main target: `platform_context_primary`
- Model family: TF-IDF + Logistic Regression
- Training supervision: only the final route label
- Artifacts:
  - `training_metadata.json`
  - `test_classification_report.csv`
  - `score_saved_model.py`

### Model B: Latest embedding multitask model

- Inference input: `user_query` only
- Main target: `platform_context_primary`
- Auxiliary targets used during training:
  - `primary_intent`
  - `instrument_family`
  - `measurement_parameter`
  - `time_scope`
  - `location_scope_type`
  - `threshold_family`
- Model family: cached text embeddings + calibrated main classifier + auxiliary heads
- Training supervision: final route label plus semantic auxiliary labels
- Artifacts:
  - `schema_v2_experiment/master_label_embedding_multitask_v2/training_metadata.json`
  - `schema_v2_experiment/master_label_embedding_multitask_v2/test_classification_report.csv`
  - `score_embedding_multitask_model.py`

Important clarification:

- Both models read only the raw user query at inference time.
- The latest model does not require the auxiliary columns as runtime input.
- The auxiliary columns are used only during training so the model learns more geotechnical structure.

## Data Scope

- Filtered rows used for routing: `469`
- Main routing classes: `9`
- Both models are built from the same routing problem: `user_query -> platform_context_primary`
- The latest model additionally uses richer Schema V2 labeling for auxiliary supervision

## Executive Summary

Recommendation: adopt the latest embedding multitask model as the preferred model for platform context routing.

Why:

- It improves main-task performance when both models are evaluated on the same grouped split.
- It keeps the inference contract simple: only `user_query` is required.
- It adds explainable semantic outputs that the lexical baseline does not provide.
- It gives a stronger foundation for future model improvement without adding rigid rules at inference time.

## Results

### 1. Saved run snapshot

These are the metrics from the existing saved training runs.

| Model | Test Accuracy | Test Macro F1 | Test Weighted F1 | Note |
|---|---:|---:|---:|---|
| Original lexical baseline | 0.9155 | 0.8970 | 0.9167 | Saved baseline run |
| Latest embedding multitask | 0.9155 | 0.9289 | 0.9151 | Saved latest run |

Important note:

- These two saved runs were produced from different grouped split candidates.
- They are useful as a snapshot, but they are not the fairest head-to-head comparison.

### 2. Controlled shared-split comparison

For a fairer comparison, the lexical baseline was retrained on the exact grouped train/validation/test split used by the latest embedding multitask model.

Generated artifacts:

- `comparison_artifacts/lexical_on_v2_split/comparison_metadata.json`
- `comparison_artifacts/lexical_on_v2_split/test_classification_report.csv`
- `comparison_artifacts/lexical_on_v2_split/test_predictions.csv`

Shared-split main-task results:

| Model | Test Accuracy | Test Macro F1 | Test Weighted F1 |
|---|---:|---:|---:|
| Lexical baseline on latest split | 0.8592 | 0.8387 | 0.8601 |
| Latest embedding multitask | 0.9155 | 0.9289 | 0.9151 |
| Delta (Latest - Lexical) | +0.0563 | +0.0902 | +0.0550 |

Interpretation:

- On the same held-out split, the latest model is clearly stronger than the lexical baseline.
- The latest model gets `4` more queries correct on the `71`-row test split.
- This is the strongest evidence for moving to the latest model.

### 3. Class-level observations on the shared split

Notable improvements from the latest model:

- `compound_instruments` F1: `0.9412 -> 1.0000`
- `elapsed_time` F1: `0.8235 -> 0.9333`
- `hierarchy` F1: `0.6667 -> 1.0000`
- `status` F1: `0.7692 -> 1.0000`

Classes that were broadly unchanged or similar:

- `review_levels`: `0.8571 -> 0.8571`
- `settlement_polarity`: `0.8000 -> 0.8182`

One class where the lexical baseline was slightly stronger on this split:

- `instrument_model`: `1.0000 -> 0.9091`

Overall, the latest model is more balanced across the routing classes.

### 4. Query-level comparison on the shared split

Queries corrected by the latest model but missed by the lexical baseline included:

- `Which level in INC-16 has the smallest movement today?`
- `Which paired instruments are no longer matching each other after recalibration?`
- `Which targets still have blank readings after yesterday's survey?`
- `Show me the points with the strongest heave since baseline.`
- `Show the instruments mapped to Block A only.`

Queries correct in the lexical baseline but missed by the latest model were fewer:

- `Give me all sensors breaching the reading frequency requirement today.`
- `Calculate the average rate of differential increase (mm/day) this month vs last month`
- `Has there been any sudden spike in contaminants recently?`

Net result on the shared split:

- latest model better on `7` queries
- lexical baseline better on `3` queries
- net gain for latest model: `+4` correct predictions

## Added Value Of The Latest Model

The latest model does more than route the query.

For the example query:

`Is there any irregularities in the site ?`

Original lexical baseline output:

- `predicted_platform_context = review_levels`
- top score: `review_levels:0.3672`

Latest embedding multitask output:

- `predicted_platform_context = review_levels`
- top score: `review_levels:0.8061`
- `predicted_primary_intent = I14_REVIEW_LEVEL_CHECK`
- `predicted_instrument_family = other`
- `predicted_measurement_parameter = other`
- `predicted_time_scope = current`
- `predicted_location_scope_type = all_sites`
- `predicted_threshold_family = anomaly_signal`

Why this matters:

- The final route is still available.
- The model also explains what kind of question it thinks this is.
- This makes QA, false-negative review, analytics, and future model improvement much easier.

## Auxiliary Head Performance

Latest model auxiliary test metrics:

| Auxiliary head | Accuracy | Macro F1 |
|---|---:|---:|
| `primary_intent` | 0.8169 | 0.7359 |
| `instrument_family` | 0.8310 | 0.8123 |
| `measurement_parameter` | 0.8028 | 0.8997 |
| `time_scope` | 0.6197 | 0.4702 |
| `location_scope_type` | 0.8873 | 0.4421 |
| `threshold_family` | 0.9296 | 0.7586 |

Interpretation:

- These auxiliary heads are not equally mature.
- `threshold_family`, `location_scope_type`, `instrument_family`, and `measurement_parameter` are already useful.
- `time_scope` is the weakest auxiliary head and still needs more data cleanup and contrast labeling.
- Even where auxiliary heads are imperfect, they do not remove the main benefit of the stronger routing model.

## Recommendation

Adopt the latest embedding multitask model as the preferred model for platform context routing.

Recommended position to share with the TL:

- The latest model is the better production candidate because it improves routing quality on a fair shared-split comparison.
- It keeps the same simple inference input: only the user query is needed.
- It adds semantic outputs that improve explainability and future extensibility.
- The original lexical baseline should be retained as a benchmark and fallback reference, not as the preferred model.

## Suggested Next Steps

1. Promote the latest embedding multitask model as the primary comparison baseline for future experiments.
2. Keep the lexical baseline artifacts for regression checks and rollback safety.
3. Continue improving the weaker auxiliary heads, especially `time_scope`.
4. Use the latest model outputs in the Streamlit testing workflow so users can inspect both the route and the auxiliary predictions.

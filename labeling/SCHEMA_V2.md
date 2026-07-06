# Schema V2

Status: proposed

Scope: this schema is the recommended successor to the current labeling structure used by:
- `router_labeling_master_combined_v1.csv`
- `train_master_label_embedding_multitask.py`
- `score_embedding_multitask_model.py`

This document is intentionally concrete. It defines:
- which fields stay as classifier targets
- which fields move to extraction
- which fields become conditional or derived
- how values should be stored in CSV form
- how training eligibility should be handled

## 1. Goals

Schema V2 is designed to fix four problems in the current dataset:

1. Mixed semantic and entity values in the same column.
2. Flat classification of open-ended values such as site IDs and instrument IDs.
3. Training noise from fields that are filled even when they are not semantically active.
4. Inconsistent use of fallback labels such as `recent`, `other`, `unknown`, and combined values such as `alert;alarm`.

The target outcome is a stronger model on:
- anomaly phrasing
- paraphrases
- wording drift
- unseen site IDs
- unseen instrument IDs
- shorter messy user queries

## 2. Representation Rules

These rules apply to every V2 CSV file.

1. One row represents one user query.
2. Keep the original `user_query` untouched.
3. All booleans use lowercase `true` or `false`.
4. Empty string means "not applicable" or "not extracted".
5. Atomic classifier labels must not contain combined values like `alert;alarm`.
6. Multi-value extracted or semantic fields use semicolon-separated sorted unique atomic values.
7. Multi-entity extracted fields use pipe-separated values only when the query explicitly mentions multiple distinct entities of the same type.
8. Derived fields must be reproducible from the query plus extracted fields.

## 3. High-Level V2 Design

Schema V2 splits fields into four groups:

1. Input and provenance
2. Core semantic classifier targets
3. Extracted entity fields
4. Conditional or derived fields

The key design rule is:

- classify stable meanings
- extract open-ended values
- derive conditional fields only when the relevant semantic trigger exists

## 4. V2 Column Set

### 4.1 Input and Provenance

These columns are not model targets.

| Column | Required | Role |
|---|---|---|
| `batch_item_id` | no | source traceability |
| `source_query_id` | yes | source traceability |
| `user_query` | yes | raw inference input |
| `normalized_query` | yes | normalized text used for feature generation |
| `source_platform_contexts_from_combined` | no | source audit only |
| `source_label_count` | no | source audit only |
| `batch_theme` | no | audit and slicing only |
| `annotator` | no | provenance |
| `reviewer` | no | provenance |
| `label_status` | yes | training eligibility and trust tier |
| `notes` | no | free-form audit notes |

### 4.2 Core Semantic Classifier Targets

These are the fields that should be predicted directly by the multitask model.

| Column | Type | Storage | Notes |
|---|---|---|---|
| `platform_context_primary` | single-label | atomic string | main routing target |
| `primary_intent` | single-label | atomic string | core semantic task |
| `instrument_family` | multi-label | `;`-joined | usually one value, but keep V2 ready for multi-label |
| `measurement_parameter` | multi-label | `;`-joined | do not store combo labels as single classes |
| `time_scope` | single-label | atomic string | cleaned temporal bucket only |
| `location_scope_type` | single-label | atomic string | small controlled set only |
| `threshold_family` | single-label | atomic string | `none`, `named_level`, `custom_numeric`, `anomaly_signal` |

### 4.3 Extracted Entity Fields

These fields should not be trained as flat classification targets.

| Column | Storage | Meaning |
|---|---|---|
| `location_scope_value` | string | normalized value for the chosen `location_scope_type` |
| `instrument_id_values` | pipe-separated | explicit instrument IDs mentioned in the query |
| `site_id_values` | pipe-separated | explicit site IDs or site names |
| `station_id_values` | pipe-separated | explicit station IDs |
| `area_name_values` | pipe-separated | explicit area names |
| `point_id_values` | pipe-separated | explicit monitoring point IDs |
| `structure_name_values` | pipe-separated | explicit structure names |
| `zone_name_values` | pipe-separated | explicit zone names |
| `project_name_values` | pipe-separated | explicit project references |
| `contract_name_values` | pipe-separated | explicit contract references |
| `depth_value_text` | string | raw extracted depth phrase such as `3mPD` |
| `threshold_name_values` | semicolon-separated | `aaa`, `alert`, `alarm`, `trigger`, `screening`, `limit`, `review`, `action` |
| `threshold_numeric_value` | string | exact numeric threshold value such as `5` or `10` |
| `threshold_unit` | string | `mm`, `kPa`, `mm/day`, etc. |
| `threshold_operator` | string | `gt`, `gte`, `lt`, `lte`, `above`, `below`, `approaching`, `exceeding` |
| `time_phrase_text` | string | raw temporal phrase from the query |

### 4.4 Conditional or Derived Fields

These should only be populated when their semantic trigger exists.

| Column | Type | Storage | Populate when |
|---|---|---|---|
| `threshold_state` | single-label | atomic string | threshold language is present |
| `ranking_op` | single-label | atomic string | ranking language is present |
| `comparison_axis` | single-label | atomic string | comparison language is present |
| `aggregation_op` | multi-label | `;`-joined | aggregation language is present |
| `data_quality_flag` | multi-label | `;`-joined | missing/faulty/offline semantics are present |
| `polarity_direction` | multi-label | `;`-joined | directional or change semantics are present |
| `depth_axis` | single-label | atomic string | depth/profile language is present |
| `output_granularity` | single-label | atomic string | answer-shape is inferable |
| `platform_context_secondary` | pipe-separated | ranked secondary contexts | mapping layer only |
| `mapping_reason_codes` | pipe-separated | audit rule IDs | mapping layer only |
| `needs_clarification` | boolean | `true`/`false` | irreducible ambiguity only |
| `clarification_reason` | string | free text | only when clarification is needed |

## 5. Allowed Values

### 5.1 `platform_context_primary`

Allowed values:

- `compound_instruments`
- `derived_instruments`
- `elapsed_time`
- `hierarchy`
- `inclinometers`
- `instrument_model`
- `review_levels`
- `settlement_polarity`
- `status`

### 5.2 `primary_intent`

Allowed values:

- `I01_LIMIT_COMPLIANCE`
- `I02_TREND_DIRECTION`
- `I03_CHANGE_EVENT`
- `I04_VALUE_SNAPSHOT`
- `I05_TIME_SERIES`
- `I06_COMPARISON`
- `I07_AGGREGATE_SUMMARY`
- `I08_RANKING_HOTSPOT`
- `I09_DATA_COMPLETENESS`
- `I10_ASSET_HEALTH`
- `I11_INVENTORY_DISCOVERY`
- `I12_PROFILE_DEPTH_ANALYSIS`
- `I13_UNCERTAIN_OR_OOS`
- `I14_REVIEW_LEVEL_CHECK`

`I14_REVIEW_LEVEL_CHECK` is new in V2. Use it for anomaly, irregularity, abnormality, breach-history, or review-band queries that target review-level behavior but do not name a specific threshold family explicitly.

### 5.3 `instrument_family`

Atomic values:

- `piezometer`
- `inclinometer`
- `extensometer`
- `levelling_point`
- `optical_target`
- `crack_gauge`
- `strain_gauge`
- `load_cell`
- `pressure_cell`
- `vibration_sensor`
- `water_quality_point`
- `tilt_meter`
- `mpx_profile`
- `other`

### 5.4 `measurement_parameter`

Atomic values:

- `groundwater_level`
- `settlement`
- `lateral_displacement`
- `angular_distortion`
- `strain`
- `stress`
- `load`
- `crack_width`
- `pore_pressure`
- `total_pressure`
- `ppv`
- `noise_level`
- `tilt_angle`
- `contaminant_concentration`
- `other`

Do not store `settlement;lateral_displacement` or `strain;stress` as flat classes. Store them as multi-label atomic values.

### 5.5 `location_scope_type`

Allowed values:

- `all_sites`
- `site`
- `area`
- `structure`
- `station`
- `point`
- `instrument`
- `zone`
- `project`
- `contract`
- `profile`
- `stage_group`
- `location_generic`
- `unknown`

Normalization examples:

- `instrument_id:EX-03` -> `location_scope_type=instrument`, `location_scope_value=EX-03`
- `site:ST09` -> `location_scope_type=site`, `location_scope_value=ST09`
- `area:Tunnel` -> `location_scope_type=area`, `location_scope_value=Tunnel`
- `point:DS1` -> `location_scope_type=point`, `location_scope_value=DS1`
- `structures_or_sections` -> `location_scope_type=structure`, `location_scope_value=""`
- `all_sites` -> `location_scope_type=all_sites`, `location_scope_value=""`

### 5.6 `time_scope`

Allowed values:

- `unspecified`
- `current`
- `latest`
- `today`
- `past_24_hours`
- `this_week`
- `last_week`
- `this_month`
- `last_month`
- `last_quarter`
- `last_12_months`
- `since_baseline`
- `since_monitoring_began`
- `historical`
- `recent`
- `all_time`
- `comparative_window`
- `relative_since_event`
- `custom_range`

Concrete criteria:

- `current`: present-state request; signals include `current`, `currently`, `right now`, `at the moment`, `now`
- `latest`: latest recorded reading or latest timestamp; signals include `latest`, `last reading`, `last survey`, `latest timestamp`
- `recent`: vague near-term lookback without exact window; signals include `recent`, `recently`, `unexpected`, `anomalous`, `sudden` when no exact period is given
- `historical`: long-run or general past behavior without a precise bounded window; signals include `historically`, `typically`, `over time`, `so far`, pattern-style temporal summaries
- `comparative_window`: query explicitly compares two or more time windows such as `this week vs last week`
- `relative_since_event`: query anchors time to an event such as `after concreting`, `since excavation started`, `after pumping`
- `custom_range`: query names a date, a date range, or an explicit custom stage window
- `unspecified`: no reliable temporal phrase exists; do not force `recent` as a default

### 5.7 `threshold_family`

Allowed values:

- `none`
- `named_level`
- `custom_numeric`
- `anomaly_signal`

Use:

- `named_level` for `aaa`, `alert`, `alarm`, `trigger`, `screening`, `limit`, `review`, `action`
- `custom_numeric` when a numeric threshold is present, such as `more than 5 mm`
- `anomaly_signal` when the query asks for irregularity, abnormality, unusual values, or review-level behavior without naming an explicit threshold family

### 5.8 `threshold_state`

Allowed values:

- `exceeded`
- `approaching`
- `exceeded_or_approaching`
- `within_limit`
- `entered`
- `unknown`

Only populate when `threshold_family != none`.

### 5.9 `ranking_op`

Allowed values:

- `none`
- `top_n`
- `bottom_n`
- `highest`
- `lowest`

Only populate when ranking language exists.

### 5.10 `comparison_axis`

Allowed values:

- `none`
- `time_vs_time`
- `location_vs_location`
- `instrument_vs_instrument`
- `stage_vs_stage`

Only populate when comparison language exists.

### 5.11 `aggregation_op`

Atomic values:

- `count`
- `max`
- `min`
- `mean`
- `sum`
- `rate`
- `distribution`
- `pattern`
- `none`

Only populate when aggregation language exists.

### 5.12 `data_quality_flag`

Atomic values:

- `missing`
- `stale`
- `irregular_frequency`
- `damaged`
- `offline`
- `out_of_service`
- `under_repair`
- `inaccessible`
- `faulty`
- `other`

Only populate when completeness or asset-health semantics exist.

### 5.13 `polarity_direction`

Atomic values:

- `increase`
- `decrease`
- `stable`
- `reversal`
- `settle`
- `heave`
- `toward_excavation`
- `away_from_excavation`
- `tension`
- `compression`
- `unknown`

Only populate when directional or change semantics exist.

### 5.14 `depth_axis`

Allowed values:

- `by_depth`
- `not_depth`

### 5.15 `output_granularity`

Allowed values:

- `point`
- `instrument`
- `location`
- `site`
- `station`
- `structure`
- `profile`
- `instrument_list`
- `location_list`
- `hierarchy_path`
- `hierarchy_tree`
- `unknown`

## 6. Labeling and Extraction Rules

### 6.1 Primary semantic vs entity extraction

Use this split consistently:

- classify: what the user is asking
- extract: which site, which instrument, which station, which threshold value
- derive: whether comparison, ranking, threshold state, or depth logic applies

### 6.2 `location_scope_type` and entity extraction

Do not classify `site:ST09` and `site:Crossover & Garage` as different classes.

Instead:

- classify `location_scope_type=site`
- extract `site_id_values=ST09` or `site_id_values=Crossover & Garage`

When multiple location types appear:

- choose the dominant scope type for `location_scope_type`
- preserve all extracted values in their dedicated entity columns
- if the query explicitly compares two location types, keep `comparison_axis=location_vs_location`

### 6.3 `time_scope`

Do not use `recent` as a generic fallback.

Use:

- `unspecified` when no trustworthy temporal phrase exists
- `current` for present-state requests
- `latest` for last recorded value requests
- `recent` for vague short-window language
- exact windows when the query names them directly

Examples:

- "What is the current noise level at NB1 right now?" -> `current`
- "Show latest PPV readings for all sensors at Tunnel area" -> `latest`
- "Has there been any sudden increase in settlement recently?" -> `recent`
- "What time of day typically shows the highest noise on site?" -> `historical`
- "Compare noise levels this week vs last week" -> `comparative_window`
- "How has strain changed since concreting was completed" -> `relative_since_event`

### 6.4 `threshold_family`, threshold names, and numeric extraction

Do not store `alert;alarm` as a flat class.

Use:

- `threshold_family=named_level`
- `threshold_name_values=alert;alarm`

Do not store numeric thresholds as class labels.

Use:

- `threshold_family=custom_numeric`
- `threshold_numeric_value=5`
- `threshold_unit=mm`
- `threshold_operator=gt`

Use `threshold_family=anomaly_signal` for:

- irregularities
- anomalies
- unusual values
- review-band checks
- breach-history checks when the threshold name is not explicit

### 6.5 Conditional fields

The following fields are invalid unless their trigger exists:

- `threshold_state` without threshold semantics
- `ranking_op` without ranking language
- `comparison_axis` without comparison language
- `aggregation_op` without aggregation language
- `data_quality_flag` without completeness or health semantics
- `polarity_direction` without directional or change semantics

### 6.6 `I14_REVIEW_LEVEL_CHECK`

Use `I14_REVIEW_LEVEL_CHECK` when the query is about:

- irregularities
- anomalies
- abnormal values
- review-level history
- breach persistence
- review-band entry

and the query does not clearly fit plain `I01_LIMIT_COMPLIANCE`.

Examples:

- "Is there any irregularities in the site?"
- "Which sensors remain in breach after the latest reading?"
- "List the instruments currently inside the amber review band."

## 7. Training Rules

### 7.1 Core V2 heads

Recommended model heads:

- main head:
  - `platform_context_primary`
- always-on auxiliary heads:
  - `primary_intent`
  - `instrument_family`
  - `measurement_parameter`
  - `time_scope`
  - `location_scope_type`
  - `threshold_family`
- conditional auxiliary heads:
  - `threshold_state`
  - `ranking_op`
  - `comparison_axis`
  - `aggregation_op`
  - `data_quality_flag`
  - `polarity_direction`
  - `depth_axis`
  - `output_granularity`

### 7.2 Conditional masking

Conditional heads must use masked loss:

- do not train `threshold_state` when `threshold_family=none`
- do not train `ranking_op` when no ranking trigger exists
- do not train `comparison_axis` when no comparison trigger exists
- do not train `data_quality_flag` when no completeness or health trigger exists
- do not train `polarity_direction` when no directional or change trigger exists

### 7.3 Training filters

Base filters:

- `user_query != ""`
- `platform_context_primary != ""`
- `needs_clarification=false`

Recommended label-status tiers:

- `gold`:
  - `client_confirmed`
- `silver`:
  - `batch1_labeled`
  - manually reviewed future statuses
- `bronze`:
  - `draft_labeled`
  - `codex_auto_labeled`
- `train_only_augmented`:
  - `codex_augmented`
- `hold_out_of_training`:
  - `pending_client_clarification`

Recommended training policy:

1. always exclude `hold_out_of_training`
2. keep `train_only_augmented` out of validation and test
3. compare:
   - gold+silver only
   - gold+silver+bronze
4. report metrics separately by trust tier

### 7.4 Evaluation slices

At minimum, evaluate:

- overall accuracy
- macro-F1
- unseen entity slice
- vague anomaly slice
- explicit threshold slice
- comparison slice
- depth/profile slice
- low-trust vs high-trust label-status slices

## 8. Migration from V1

### 8.1 Columns to keep unchanged

Keep:

- `batch_item_id`
- `source_query_id`
- `user_query`
- `source_platform_contexts_from_combined`
- `source_label_count`
- `batch_theme`
- `platform_context_primary`
- `platform_context_secondary`
- `mapping_reason_codes`
- `needs_clarification`
- `clarification_reason`
- `annotator`
- `reviewer`
- `label_status`
- `notes`

### 8.2 Columns to convert

Convert:

- `location_scope` -> `location_scope_type` + `location_scope_value` + entity columns
- `threshold_type` -> `threshold_family` + `threshold_name_values` + numeric threshold extraction
- combined `measurement_parameter` values -> multi-label atomic values
- combined `polarity_direction` values -> multi-label atomic values
- combined `data_quality_flag` values -> multi-label atomic values
- combined `aggregation_op` values -> multi-label atomic values

### 8.3 New columns to add

Add:

- `normalized_query`
- `location_scope_type`
- `location_scope_value`
- `instrument_id_values`
- `site_id_values`
- `station_id_values`
- `area_name_values`
- `point_id_values`
- `structure_name_values`
- `zone_name_values`
- `project_name_values`
- `contract_name_values`
- `depth_value_text`
- `threshold_family`
- `threshold_name_values`
- `threshold_numeric_value`
- `threshold_unit`
- `threshold_operator`
- `time_phrase_text`

## 9. Minimum Acceptance Criteria for V2

V2 is acceptable only if:

1. no open-ended entity field is trained as a flat class
2. `recent` is no longer used as a default time fallback
3. `location_scope` is split into type and value
4. numeric thresholds are extracted, not class-labeled
5. conditional fields use masked training
6. anomaly and irregularity queries are handled explicitly through `I14_REVIEW_LEVEL_CHECK` or an equivalent reviewed intent policy
7. augmented rows remain train-only

## 10. Immediate Implementation Order

1. create a V1-to-V2 migration script
2. create an audit script for contradictions and conditional-field violations
3. generate a reviewed V2 CSV
4. train a V2 multitask model with masked conditional heads
5. compare V1 and V2 on macro-F1, confidence calibration, and unseen-entity robustness

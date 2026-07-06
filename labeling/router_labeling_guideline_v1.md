# Instrumentation Query Router Labeling Guideline (v1)

Version: 1.0  
Date: 2026-05-25  
Scope: Text query labeling for instrumentation monitoring router

## 1. Objective
Create consistent labels for user queries so the router can:
1. Pick one primary action (`primary_intent`).
2. Extract supporting facets (`facets`) needed to answer correctly.
3. Abstain or request clarification when the query is ambiguous or out-of-scope.

## 2. Annotation Unit
Label one full user query at a time.

If a single query asks two unrelated actions, choose the dominant action as `primary_intent` and keep the secondary signal in facets. Only split into two samples when the query is clearly two separate commands joined together.

## 3. Output Schema
Use this conceptual schema during annotation.

```json
{
  "primary_intent": "Ixx_*",
  "facets": {
    "instrument_family": [],
    "measurement_parameter": [],
    "location_scope": "",
    "time_scope": "",
    "threshold_type": "",
    "threshold_state": "",
    "polarity_direction": "",
    "aggregation_op": "",
    "ranking_op": "",
    "comparison_axis": [],
    "data_quality_flag": [],
    "depth_axis": "",
    "output_granularity": ""
  },
  "needs_clarification": false,
  "clarification_reason": ""
}
```

## 4. Primary Intent Set

| ID | Intent | Use when the query asks for |
|---|---|---|
| `I01_LIMIT_COMPLIANCE` | Limit/trigger compliance | Exceed/approach alert/alarm/AAA/trigger/screening/control band |
| `I02_TREND_DIRECTION` | Trend direction | Rising/falling/stable, heave/settle, toward/away, tension/compression |
| `I03_CHANGE_EVENT` | Event detection | Sudden jump/spike/step-change and often "when started/how much" |
| `I04_VALUE_SNAPSHOT` | Current/recent values | Latest/current values without full trend reconstruction |
| `I05_TIME_SERIES` | Historical series retrieval | Readings over time, trends, plots, timestamped sequences |
| `I06_COMPARISON` | Comparative analysis | A vs B, week vs week, stage vs stage |
| `I07_AGGREGATE_SUMMARY` | Aggregation | Counts, averages, summary statistics, periodic patterns |
| `I08_RANKING_HOTSPOT` | Ranking/hotspot | Top-N, worst/best, highest/maximum entity across set |
| `I09_DATA_COMPLETENESS` | Data availability/completeness | No data, stale data, missed frequency, not measured |
| `I10_ASSET_HEALTH` | Asset status/health | Damaged/inactive/offline/non-operational assets |
| `I11_INVENTORY_DISCOVERY` | Inventory lookup | Which instruments/points exist at a site/area |
| `I12_PROFILE_DEPTH_ANALYSIS` | Depth/profile interpretation | Depth-wise settlement/deflection/profile behavior |
| `I13_UNCERTAIN_OR_OOS` | Uncertain or out-of-scope | Unsupported domain or missing key context preventing reliable routing |

## 5. Facet Vocabulary

### 5.1 `instrument_family` (multi-label)
Allowed values:
`piezometer`, `inclinometer`, `extensometer`, `levelling_point`, `optical_target`, `crack_gauge`, `strain_gauge`, `load_cell`, `pressure_cell`, `vibration_sensor`, `water_quality_point`, `tilt_meter`, `mpx_profile`, `other`

### 5.2 `measurement_parameter` (multi-label)
Allowed values:
`groundwater_level`, `settlement`, `lateral_displacement`, `angular_distortion`, `strain`, `stress`, `load`, `crack_width`, `pore_pressure`, `total_pressure`, `ppv`, `noise_level`, `tilt_angle`, `contaminant_concentration`, `other`

### 5.3 `location_scope`
Use best available form:
`site:<name>`, `area:<name>`, `structure:<name>`, `station:<id>`, `point:<id>`, `instrument_id:<id>`, `all_sites`

### 5.4 `time_scope`
Examples:
`current`, `recent`, `today`, `last_week`, `last_month`, `last_quarter`, `last_12_months`, `since_baseline`, `since_monitoring_began`, `all_time`, `custom_range`

### 5.5 Remaining facets
- `threshold_type`: `aaa`, `alert`, `alarm`, `trigger`, `screening`, `control_band`, `custom_numeric`, `none`
- `threshold_state`: `exceeded`, `approaching`, `within_limit`, `unknown`
- `polarity_direction`: `increase`, `decrease`, `stable`, `heave`, `settle`, `toward_excavation`, `away_from_excavation`, `tension`, `compression`, `reversal`, `unknown`
- `aggregation_op`: `count`, `max`, `min`, `mean`, `sum`, `rate`, `distribution`, `pattern`, `none`
- `ranking_op`: `top_n`, `bottom_n`, `highest`, `lowest`, `none`
- `comparison_axis`: `time_vs_time`, `location_vs_location`, `instrument_vs_instrument`, `stage_vs_stage`
- `data_quality_flag`: `missing`, `stale`, `irregular_frequency`, `damaged`, `inactive`
- `depth_axis`: `by_depth`, `not_depth`
- `output_granularity`: `point`, `instrument`, `location`, `site`, `profile`

## 6. Decision Tree (Intent Selection)

Apply rules in this exact order.

1. If query is outside monitoring scope or key target is undefined beyond recovery, label `I13_UNCERTAIN_OR_OOS`.
2. If query asks damaged/inactive asset status, label `I10_ASSET_HEALTH`.
3. If query asks no data/stale/missed frequency/not measured, label `I09_DATA_COMPLETENESS`.
4. If query asks exceeded/approached thresholds, label `I01_LIMIT_COMPLIANCE`.
5. If query asks sudden jump/spike/change-point (often with when/how much), label `I03_CHANGE_EVENT`.
6. If query explicitly compares two entities/periods/stages, label `I06_COMPARISON`.
7. If query asks top/worst/highest/biggest entity ranking, label `I08_RANKING_HOTSPOT`.
8. If query asks aggregate statistics (count/average/summary/pattern), label `I07_AGGREGATE_SUMMARY`.
9. If query is depth/profile interpretation, label `I12_PROFILE_DEPTH_ANALYSIS`.
10. If query asks directional interpretation (rise/fall/stable/toward/away/tension/compression), label `I02_TREND_DIRECTION`.
11. If query asks instrument/entity lookup at a location, label `I11_INVENTORY_DISCOVERY`.
12. If query asks historical sequence/plot/timestamped trend retrieval, label `I05_TIME_SERIES`.
13. Otherwise if query asks current/latest value retrieval, label `I04_VALUE_SNAPSHOT`.
14. If still unclear, label `I13_UNCERTAIN_OR_OOS`.

## 7. Tie-Break Precedence Rules
Use these when multiple intents appear.

1. `I10` beats `I09` if "damaged/inactive" is explicit; otherwise `I09`.
2. `I01` beats `I02` when both threshold and trend words appear.
3. `I03` beats `I02` when query asks sudden event timing/magnitude.
4. `I06` beats `I05` when explicit A-vs-B comparison is present.
5. `I08` beats `I07` when "which/who has highest/top/worst" entity ranking is requested.
6. `I12` beats `I02` when depth/profile is the main ask.
7. `I13` only when a safe, deterministic intent cannot be assigned.

## 8. Text Normalization Policy (Before Labeling)
Normalize spelling/wording variants without changing meaning.

Recommended normalization map:
- `inclometer` -> `inclinometer`
- `towrads` -> `towards`
- `lagest` or `larget` -> `largest`
- `tention` -> `tension`
- `compresssion` -> `compression`
- `anyload` -> `any load`
- `load load cell` -> `load cell`
- `gauged` (in "strain gauged") -> `gauges`
- `oit` -> `out`

Keep original query text untouched in stored data; normalization is for labeling interpretation only.

## 9. QA Checklist for Annotators
For each query, verify all items:
1. Exactly one `primary_intent` selected.
2. At least `instrument_family` and `measurement_parameter` filled where inferable.
3. `time_scope` captured if any temporal phrase exists.
4. Threshold facets filled only for compliance queries.
5. `needs_clarification=true` only when ambiguity is irreducible.

## 10. 30 Annotated Examples

| # | User Query | Primary Intent | Key Facets (condensed) | Notes |
|---|---|---|---|---|
| 1 | Has PPV exceeded the alert level or alarm level at any point? | `I01_LIMIT_COMPLIANCE` | instrument=`vibration_sensor`; parameter=`ppv`; threshold_type=`alert,alarm`; threshold_state=`exceeded`; time=`all_time` | Threshold compliance check. |
| 2 | Has any inclinometer exceeded Alarm level of total displacement? When and at what depth? | `I01_LIMIT_COMPLIANCE` | instrument=`inclinometer`; parameter=`lateral_displacement`; threshold_type=`alarm`; threshold_state=`exceeded`; depth_axis=`by_depth` | Limit check with depth dimension. |
| 3 | Is any optical target exceeding its current limit / trigger level? Which one and by how much? | `I01_LIMIT_COMPLIANCE` | instrument=`optical_target`; parameter=`settlement`; threshold_type=`trigger`; threshold_state=`exceeded`; time=`current` | Exceedance request with entity list. |
| 4 | List points exceeding the alert and alarm level | `I01_LIMIT_COMPLIANCE` | instrument=`other`; parameter=`other`; threshold_type=`alert,alarm`; threshold_state=`exceeded`; output=`point` | Generic but clearly compliance-focused. |
| 5 | Has the crack width increased overall, remained constant, or shown reversal (closing)? | `I02_TREND_DIRECTION` | instrument=`crack_gauge`; parameter=`crack_width`; polarity=`increase,stable,reversal` | Directional interpretation. |
| 6 | Is the groundwater level rising, falling, or stable over the last week / month? | `I02_TREND_DIRECTION` | instrument=`piezometer`; parameter=`groundwater_level`; time=`last_week,last_month`; polarity=`increase,decrease,stable` | Canonical trend-direction query. |
| 7 | Is the movement towards the excavation/slope (active side) or away from it? | `I02_TREND_DIRECTION` | instrument=`inclinometer`; parameter=`lateral_displacement`; polarity=`toward_excavation,away_from_excavation` | Direction relative to excavation. |
| 8 | Has there been any sudden change or jump in load recently? When did it start & how much? | `I03_CHANGE_EVENT` | instrument=`load_cell`; parameter=`load`; time=`recent`; output=`event + onset + magnitude` | Event detection, not generic trend. |
| 9 | Has there been any sudden or unexpected change in groundwater level recently? | `I03_CHANGE_EVENT` | instrument=`piezometer`; parameter=`groundwater_level`; time=`recent` | Sudden-change detection. |
| 10 | Has there been any sudden spike in contaminants (e.g., heavy metals, coliform) recently? When and how much? | `I03_CHANGE_EVENT` | instrument=`water_quality_point`; parameter=`contaminant_concentration`; time=`recent` | Event-style anomaly detection. |
| 11 | Show current crack widths for all monitored cracks | `I04_VALUE_SNAPSHOT` | instrument=`crack_gauge`; parameter=`crack_width`; time=`current`; location=`all_sites` | Current value retrieval. |
| 12 | What is the current angular distortion ratio for DS1 right now? | `I04_VALUE_SNAPSHOT` | instrument=`other`; parameter=`angular_distortion`; location=`point:DS1`; time=`current` | Single-point current metric. |
| 13 | What is the current total settlement at levelling point 1270-TLP-01? | `I04_VALUE_SNAPSHOT` | instrument=`levelling_point`; parameter=`settlement`; location=`instrument_id:1270-TLP-01`; time=`current` | Current value at known instrument. |
| 14 | What's the current vibration level (PPV) at monitoring point 2064-170046-VIBR-001? | `I04_VALUE_SNAPSHOT` | instrument=`vibration_sensor`; parameter=`ppv`; location=`instrument_id:2064-170046-VIBR-001`; time=`current` | Snapshot retrieval with explicit ID. |
| 15 | Plot the trend of Cd and Pb concentrations over the last 12 months at location L5 | `I05_TIME_SERIES` | instrument=`water_quality_point`; parameter=`contaminant_concentration`; location=`location:L5`; time=`last_12_months` | Time-series/plot request. |
| 16 | Give me the most recent 3 readings (with timestamps) for load cell Ra-CC-01-LC-02. | `I05_TIME_SERIES` | instrument=`load_cell`; parameter=`load`; location=`instrument_id:Ra-CC-01-LC-02`; time=`recent_3_points` | Sequence retrieval with timestamps. |
| 17 | Compare average settlement of Site ST09 & Tunnel this month. | `I06_COMPARISON` | parameter=`settlement`; location=`site:ST09` vs `area:Tunnel`; time=`this_month`; comparison=`location_vs_location`; agg=`mean` | Explicit location comparison. |
| 18 | Compare load trends between adjacent load cells Ra-CC-01-LC-02, Ra-CC-02-LC-01 & Ra-CC-03-LC-01 over the past quarter | `I06_COMPARISON` | instrument=`load_cell`; parameter=`load`; location=`3 instrument_ids`; time=`last_quarter`; comparison=`instrument_vs_instrument` | Multi-entity comparative trend. |
| 19 | Compare noise levels this week vs. last week — any significant changes? | `I06_COMPARISON` | parameter=`noise_level`; time=`this_week vs last_week`; comparison=`time_vs_time` | Period-over-period comparison. |
| 20 | What is the average monthly concentration of Zn in topsoil since monitoring began | `I07_AGGREGATE_SUMMARY` | instrument=`water_quality_point`; parameter=`contaminant_concentration`; agg=`mean`; time=`since_monitoring_began` | Aggregate statistic, not ranking. |
| 21 | What time of day typically shows the highest noise on site? | `I07_AGGREGATE_SUMMARY` | parameter=`noise_level`; agg=`pattern,max`; location=`all_sites`; time=`historical` | Temporal pattern summarization. |
| 22 | List the top 5 points / structures with the worst angular distortion ratios right now. | `I08_RANKING_HOTSPOT` | parameter=`angular_distortion`; ranking=`top_n`; N=`5`; time=`current` | Hotspot ranking intent. |
| 23 | Which extensometer is showing the highest settlement rate across all sites? | `I08_RANKING_HOTSPOT` | instrument=`extensometer`; parameter=`settlement`; ranking=`highest`; location=`all_sites` | Highest-entity selection. |
| 24 | How many instruments do not have ground water level monitoring data for last month? | `I09_DATA_COMPLETENESS` | parameter=`groundwater_level`; data_quality=`missing`; agg=`count`; time=`last_month` | Completeness/count request. |
| 25 | Show which inclinometers have no data in the last month since last reading? | `I09_DATA_COMPLETENESS` | instrument=`inclinometer`; data_quality=`missing,stale`; time=`last_month` | Missing/stale-data query. |
| 26 | Any optical target damaged during last month? | `I10_ASSET_HEALTH` | instrument=`optical_target`; data_quality=`damaged`; time=`last_month` | Asset condition check. |
| 27 | Which piezometers located at the site "Crossover & Garage"? | `I11_INVENTORY_DISCOVERY` | instrument=`piezometer`; location=`site:Crossover & Garage`; output=`instrument list` | Inventory discovery intent. |
| 28 | Is the ground at specific depths settling, heaving or stable? | `I12_PROFILE_DEPTH_ANALYSIS` | instrument=`mpx_profile`; parameter=`settlement`; depth_axis=`by_depth`; polarity=`settle,heave,stable` | Depth-profile interpretation. |
| 29 | How does settlement vary with depth? | `I12_PROFILE_DEPTH_ANALYSIS` | instrument=`mpx_profile`; parameter=`settlement`; depth_axis=`by_depth` | Pure profile-depth analysis. |
| 30 | What is the maximum differential observed so far? | `I13_UNCERTAIN_OR_OOS` | parameter=`unknown`; time=`all_time`; needs_clarification=`true` | "Differential" target not specified; clarification needed. |

## 11. Clarification Templates (for `I13`)
Use concise clarification prompts:
1. "Do you mean differential settlement, differential pressure, or another metric?"
2. "Which instrument group should this differential be calculated from?"
3. "Should this be site-wide or for a specific location?"

## 12. Change Log
- v1.0: Initial guideline with 13 intents, facet schema, precedence rules, and 30 worked examples from production-style instrumentation queries.


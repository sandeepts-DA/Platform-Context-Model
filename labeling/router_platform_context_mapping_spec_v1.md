# Platform Context Mapping Spec (v1)

Date: 2026-05-25  
Status: Draft for production alignment  
Purpose: Keep production router output as `platform_context` while using richer internal signals (`primary_intent + facets`).

## 1. Production Contract
Required output fields:
1. `platform_context_primary` (single label, mandatory)
2. `platform_context_secondary` (list, optional but recommended)
3. `mapping_reason_codes` (list of rule IDs for auditability)

Allowed `platform_context` values:
- `review_levels`
- `settlement_polarity`
- `elapsed_time`
- `status`
- `hierarchy`
- `inclinometers`
- `instrument_model`

## 2. Input Signals to Mapping Layer
Mapping layer takes:
1. `primary_intent` (exactly one)
2. `facets` (multi-field structure)
3. Optional confidence fields (intent and facet confidences)

## 3. Mapping Strategy
The mapping layer has two components:
1. `default_context_by_intent` (base mapping).
2. `facet_overrides` (promote/suppress contexts based on strong facets).

Then it ranks candidates and emits primary + secondary.

## 4. Default Context by Primary Intent

| Primary Intent | Default Primary Context |
|---|---|
| `I01_LIMIT_COMPLIANCE` | `review_levels` |
| `I02_TREND_DIRECTION` | `settlement_polarity` |
| `I03_CHANGE_EVENT` | `settlement_polarity` |
| `I04_VALUE_SNAPSHOT` | `instrument_model` |
| `I05_TIME_SERIES` | `instrument_model` |
| `I06_COMPARISON` | `instrument_model` |
| `I07_AGGREGATE_SUMMARY` | `instrument_model` |
| `I08_RANKING_HOTSPOT` | `instrument_model` |
| `I09_DATA_COMPLETENESS` | `elapsed_time` |
| `I10_ASSET_HEALTH` | `status` |
| `I11_INVENTORY_DISCOVERY` | `hierarchy` |
| `I12_PROFILE_DEPTH_ANALYSIS` | `settlement_polarity` |
| `I13_UNCERTAIN_OR_OOS` | `instrument_model` (fallback) |

## 5. Facet Override Rules (Deterministic)

Rule IDs are required in output for debugging.

### 5.1 Strong Promotion Rules
1. `R1_THRESHOLD_SIGNAL`  
If `threshold_type != none` OR `threshold_state in {exceeded, approaching}` -> promote `review_levels` to top candidate.

2. `R2_DATA_COMPLETENESS_SIGNAL`  
If `data_quality_flag` contains `missing` or `stale` or `irregular_frequency` -> promote `elapsed_time`.

3. `R3_ASSET_HEALTH_SIGNAL`  
If `data_quality_flag` contains `damaged` or `inactive` -> promote `status`.

4. `R4_LOCATION_SCOPE_SIGNAL`  
If explicit grouping scope exists (`site/area/structure/station`) and query asks "which/where/across/by location" -> promote `hierarchy`.

5. `R5_INCLINOMETER_SIGNAL`  
If `instrument_family` includes `inclinometer` and query emphasis is inclinometer-specific behavior/listing -> promote `inclinometers`.

6. `R6_DIRECTIONAL_SIGNAL`  
If `polarity_direction` is set to directional classes (`increase/decrease/stable/heave/settle/toward/away/tension/compression/reversal`) -> promote `settlement_polarity`.

### 5.2 Suppression/Conflict Rules
7. `R7_STATUS_OVER_ELAPSED`  
If both `status` and `elapsed_time` are candidates and `damaged/inactive` appears, keep `status` as primary, move `elapsed_time` secondary.

8. `R8_REVIEW_LEVELS_OVER_POLARITY`  
If both `review_levels` and `settlement_polarity` are candidates and threshold terms exist, keep `review_levels` primary.

9. `R9_HIERARCHY_OVER_INSTRUMENT_MODEL`  
If both `hierarchy` and `instrument_model` are candidates for inventory/location lookup, keep `hierarchy` primary.

10. `R10_FALLBACK_INSTRUMENT_MODEL`  
If no strong promotion rule fires, keep `instrument_model` as primary fallback.

## 6. Ranking Policy (for primary + secondary)
After applying defaults and overrides:
1. Build candidate score map (rule-based priority weights).
2. Select highest score as `platform_context_primary`.
3. Emit remaining high-confidence contexts as `platform_context_secondary` (ordered).

Recommended fixed priority when scores tie:
1. `review_levels`
2. `status`
3. `elapsed_time`
4. `settlement_polarity`
5. `hierarchy`
6. `inclinometers`
7. `instrument_model`

Reason for tie policy: operational safety contexts (threshold/status/data availability) should win over generic contexts.

## 7. Single-Context vs Multi-Context Router Compatibility

### 7.1 If router accepts one context only
- Use `platform_context_primary`.
- Persist `platform_context_secondary` only for logs/analytics.

### 7.2 If router accepts multiple contexts
- Send primary first, then secondary in ranked order.
- Downstream may route to multiple candidate handlers.

## 8. Example Mappings

| Query Pattern | Intent+Facet Signals | Output |
|---|---|---|
| "Has PPV exceeded alert/alarm?" | `I01`, threshold facets set | primary=`review_levels`; secondary=`instrument_model` |
| "Which inclinometers have no data last month?" | `I09`, `instrument_family=inclinometer`, `data_quality=missing` | primary=`elapsed_time`; secondary=`inclinometers` |
| "Any optical target damaged last month?" | `I10`, `data_quality=damaged` | primary=`status`; secondary=`instrument_model` |
| "Which piezometers at site X?" | `I11`, location scope present | primary=`hierarchy`; secondary=`instrument_model` |
| "Is movement toward excavation or away?" | `I02`, directional facet | primary=`settlement_polarity`; secondary=`inclinometers` |
| "Show latest strain values on Ramp" | `I04`, snapshot, location scope | primary=`instrument_model`; secondary=`hierarchy` |

## 9. Governance Rules
1. Mapping rules are versioned (`mapping_spec_version`).
2. Any new `platform_context` value requires explicit sign-off.
3. Every production prediction should log:
   - input intent
   - key facets
   - applied rule IDs
   - primary and secondary contexts

## 10. Acceptance Criteria for v1 Go-Live
1. Mapping layer must preserve backward output contract (`platform_context_primary` always populated).
2. At least 95% of sampled predictions must include valid `mapping_reason_codes`.
3. Offline metrics must improve over baseline:
   - top-1 accuracy (valid GT rows)
   - macro-F1
   - `instrument_model` recall not equal to zero


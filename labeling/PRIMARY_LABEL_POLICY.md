# Primary Label Policy

This policy derives a **single-intent label** from the multi-label master dataset.

## Goal

Choose the label that is **most central to answering the query**, not every
secondary attribute mentioned in the wording.

Examples of secondary attributes:

- instrument type mentioned only to narrow scope
- site / zone mentioned only as a filter
- status mentioned only as follow-up detail to a missing-data question

## Label Families

- **Specialized interpretation**:
  `inclinometers`, `compound_instruments`, `derived_instruments`
- **Operational intent**:
  `elapsed_time`, `review_levels`, `status`, `settlement_polarity`
- **Scope / metadata**:
  `hierarchy`
- **Generic measurement fallback**:
  `instrument_model`

## Decision Rules

The rules are applied in this order.

1. `elapsed_time`
   Use when the main ask is about **missing, overdue, stale, or not-yet-measured data**.
   Typical cues: `missing`, `overdue`, `no data`, `not measured`, `since last reading`.

2. `review_levels`
   Use when the main ask is about **threshold exceedance or proximity to limits**.
   Typical cues: `AAA`, `alert`, `alarm`, `trigger`, `threshold`, `limit`, `exceeded`.

3. `status`
   Use when the query explicitly asks about **instrument condition or reason state**.
   Typical cues: `status`, `damaged`, `offline`, `maintenance`, `decommissioned`, `reason`.

4. `inclinometers`
   Use when the query depends on **inclinometer-specific profile or deflection logic**.
   Typical cues: `deflection`, `profile`, `depth`, `cumulative`, `incremental`, `A-face`, `B-face`, `resultant`.

5. `compound_instruments`
   Use when the query is about **parent-child sensor structure** or sensor-chain membership.

6. `derived_instruments`
   Use when the query is about **derived groups**, especially `tilt`, `differential`, or marker-based derived metrics.

7. `settlement_polarity`
   Use when the main ask is about **direction / sign of movement**.
   Typical cues: `rise or drop`, `rising`, `falling`, `heave`, `upward`, `downward`, `towards`, `away`, `reversal`, `opening`, `closing`, `tension`, `compression`.

8. `hierarchy`
   Use only when the main ask is **inventory or location lookup**, not measurement retrieval.
   Example: `Which piezometers located at the site "Crossover & Garage"?`

9. `instrument_model`
   Use as the default fallback for **generic measurement, value, trend, or reading queries**.

## Important Tie-Breaks

- `elapsed_time` beats `status` when the core ask is missing or overdue data.
- `review_levels` beats `instrument_model` for generic exceedance questions.
- `inclinometers` beats `review_levels` when depth / profile / deflection mechanics are central.
- `hierarchy` is usually secondary when a query asks for a measured value **at** a site or zone.

## Expected Consequence

This policy intentionally produces **few primary `hierarchy` examples** in the
current dataset, because most hierarchy mentions are acting as filters rather
than the dominant intent.

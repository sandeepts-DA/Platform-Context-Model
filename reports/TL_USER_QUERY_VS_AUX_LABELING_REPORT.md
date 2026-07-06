# User Query And Auxiliary Labeling Comparison Report

Date: 2026-07-03

## Purpose

This report compares:

1. the original model trained only for `user_query -> platform_context_primary`
2. the latest model trained on the same routing task, but supported by auxiliary labeling

This is the correct comparison for deciding whether we should move from the first model to the latest model.

## Comparison Summary

| Area | Original model | Latest model |
|---|---|---|
| Runtime input | `user_query` only | `user_query` only |
| Main routing output | `platform_context_primary` | `platform_context_primary` |
| Training supervision | final route label only | final route label + auxiliary semantic labels |
| Explainability | low | high |
| Semantic understanding | shallow lexical pattern learning | richer geotechnical structure learning |
| Future extensibility | limited | strong |

## What Was Different In The Labeling

### Original labeling approach

The first model effectively learned:

- input: `user_query`
- target: `platform_context_primary`

So the model only learned the final route class.

Example:

- query: `Is there any irregularities in the site ?`
- target learned: `review_levels`

This works for routing, but it does not teach the model why the query belongs there.

### Latest auxiliary-labeling approach

The latest model still learns:

- input: `user_query`
- main target: `platform_context_primary`

But during training it also learns supporting labels:

- `primary_intent`
- `instrument_family`
- `measurement_parameter`
- `time_scope`
- `location_scope_type`
- `threshold_family`

So instead of learning only the final route, the model also learns the internal semantics of the query.

Example:

- query: `Is there any irregularities in the site ?`
- main route: `review_levels`
- auxiliary semantics:
  - `primary_intent = I14_REVIEW_LEVEL_CHECK`
  - `time_scope = current`
  - `location_scope_type = all_sites`
  - `threshold_family = anomaly_signal`

Important clarification:

- The latest model does not require these auxiliary columns at inference time.
- They are used only during training.
- At runtime, the input is still only the raw `user_query`.

## Why Auxiliary Labeling Matters

With only `user_query -> platform_context_primary`, the model must jump directly from wording to the final route.

With auxiliary labeling, the model can learn intermediate geotechnical meaning such as:

- what kind of intent the user has
- whether the query is about anomaly or threshold behavior
- whether the query refers to all sites, a site, an area, or an instrument
- what measurement family is implied

This gives three benefits:

1. better routing quality
2. better confidence and explainability
3. better support for future model improvements

## Performance Comparison

### Saved run snapshot

| Model | Test Accuracy | Test Macro F1 | Test Weighted F1 |
|---|---:|---:|---:|
| Original `user_query -> platform_context_primary` model | 0.9155 | 0.8970 | 0.9167 |
| Latest auxiliary-labeling model | 0.9155 | 0.9289 | 0.9151 |

Interpretation:

- The saved standalone runs already show that the latest model is at least as strong on accuracy.
- The latest model is better on macro F1, which means better balance across classes.

### Fair shared-split comparison

To avoid split bias, the original lexical model was retrained on the exact same grouped split used by the latest model.

| Model | Test Accuracy | Test Macro F1 | Test Weighted F1 |
|---|---:|---:|---:|
| Original model on latest split | 0.8592 | 0.8387 | 0.8601 |
| Latest auxiliary-labeling model | 0.9155 | 0.9289 | 0.9151 |
| Delta | +0.0563 | +0.0902 | +0.0550 |

Interpretation:

- On a fair shared split, the latest model is clearly stronger.
- This is the strongest evidence for adopting the latest model.

## What Improved Practically

On the shared split, the latest model corrected more routing mistakes than the original model.

Examples where the latest model was better:

- `Which level in INC-16 has the smallest movement today?`
- `Which paired instruments are no longer matching each other after recalibration?`
- `Which targets still have blank readings after yesterday's survey?`
- `Show me the points with the strongest heave since baseline.`
- `Show the instruments mapped to Block A only.`

Net result on the shared test split:

- latest model better on `7` queries
- original model better on `3` queries
- net gain: `+4` correct predictions

## Additional Value Beyond Routing

The original model returns only the final route.

The latest model returns:

- final route
- richer confidence profile
- auxiliary semantic outputs for inspection and QA

That is useful for:

- false negative review
- classification verification
- label QA
- future data expansion
- discussion with engineering and domain teams

## Risks And Current Limits

The latest model is stronger overall, but some auxiliary heads are still maturing.

Current weaker area:

- `time_scope`

Current stronger auxiliary areas:

- `threshold_family`
- `location_scope_type`
- `instrument_family`
- `measurement_parameter`

This does not reduce the value of the latest model for platform context routing.
It only means we should continue improving the auxiliary labels over time.

## Recommendation

Adopt the latest model as the preferred platform context model.

Reason:

- it keeps the same simple runtime input: `user_query`
- it performs better on a fair like-for-like comparison
- it learns more geotechnical structure through auxiliary labeling
- it is more explainable and easier to improve further

Recommended message to share with the TL:

The latest model should replace the original `user_query -> platform_context_primary` baseline as the preferred model, because it preserves the same user-facing input and routing output, while gaining stronger and more balanced classification performance through richer auxiliary training labels.

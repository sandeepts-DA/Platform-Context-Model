# Team Share Embedding Package

This package is a cleaned team-share bundle for the latest embedding-based platform-context model.

## Folder Structure

- `model/`
  - Latest relabeled embedding model artifact
  - Shared embedding cache used by the scorer and Streamlit app
- `input_data/`
  - Original user-query source file
  - Current relabeled master dataset used for the latest retraining
- `train_test_data/`
  - Filtered dataset used by the latest model
  - Train, validation, and test splits
  - Split summary and split audit
- `labeling/`
  - Label policy, config, labeling guidelines, schema note
  - Settlement relabel audit
  - Extract of all current `settlement_polarity` rows
- `scripts/`
  - Embedding trainer
  - Embedding scorer
  - Streamlit app
  - Shared embedding utilities
  - Reference lexical trainer and report builder
- `reports/`
  - Embedding model creation note
  - TL-facing summaries
  - Excel comparison workbooks

## Latest Model

- Default packaged model:
  - `model/master_label_embedding_multitask_v1_relabel_settlement_2026_07_06`
- Default packaged scripts already point to this model by default.

## Credentials

Secrets are intentionally not included in this package.

Before scoring or running Streamlit, provide:

- `google_credentials.json`
- `.streamlit/secrets.toml`

Example placeholders are included:

- `google_credentials.example.json`
- `.streamlit/secrets.toml.example`

## Common Commands

From the `scripts/` folder:

```bash
python score_embedding_multitask_model.py --show-aux "What is the maximum settlement at Victoria Road Crossover?"
```

```bash
streamlit run streamlit_embedding_model_app.py
```

```bash
python train_master_label_embedding_multitask.py
```

## Notes

- The packaged scorer and Streamlit app were updated to use package-relative paths.
- The copied latest model metadata was also updated so the embedding cache resolves inside this package.
- The lexical trainer is included only as reference support for the older baseline workflow.

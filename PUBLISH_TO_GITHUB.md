# Publish To GitHub

This folder is prepared to be published without real secret files.

## Excluded

- `google_credentials.json`
- `.streamlit/secrets.toml`

The example files remain included:

- `google_credentials.example.json`
- `.streamlit/secrets.toml.example`

## Suggested Repo Name

`Platform-Context-Model`

## Commands

Run these commands from this folder after creating the GitHub repository under your account:

```bash
git init -b main
git add .
git commit -m "Add platform context model package"
git remote add origin https://github.com/sandeepts-DA/Platform-Context-Model.git
git push -u origin main
```

If `git commit` asks for identity, set it locally for this repo:

```bash
git config user.name "Your Name"
git config user.email "your-email@example.com"
```

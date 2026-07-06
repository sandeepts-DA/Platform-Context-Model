#!/usr/bin/env python3
"""Shared helpers for embedding-based geotechnical classifiers."""

from __future__ import annotations

import os
import pickle
import re
import warnings
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np

_ZONE_NAMES = sorted(
    [
        "Crossover & Garage",
        "Hanoi Railway Station",
        "HPLMLP/CP-03",
        "CP-03",
        "ST09",
        "ST10",
        "ST11",
        "ST12",
        "Shaft",
        "Tunnel",
        "Ramp",
    ],
    key=len,
    reverse=True,
)

_INST_TYPES = sorted(
    [
        "GRP_EX_TUN",
        "GRP_DISPALY",
        "INCL_AUTO",
        "LP_DIFF",
        "OT_DS",
        "INCL",
        "CASA",
        "TLP",
        "SWM",
        "MPX",
        "GWM",
        "SQM",
        "LP",
        "OT",
        "EI",
        "CM",
        "TM",
        "PC",
        "SG",
        "LC",
        "EX",
        "RE",
        "CG",
        "W3T",
    ],
    key=len,
    reverse=True,
)

_TYPE_RE = re.compile(r"\b(" + "|".join(re.escape(t) for t in _INST_TYPES) + r")\b")
_INST_ID_RE = re.compile(r"\b[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+\b")
_DEPTH_RE = re.compile(r"_Depth-[\d.]+m")
_PAREN_TYPE_RE = re.compile(r"\s*\([A-Z][A-Z_0-9]*\)")
_BARE_NUM_RE = re.compile(r"\b\d+\b")
_PROJECT_ID_RE = re.compile(r'^google_project_id\s*=\s*["\']?([^"\']+)["\']?\s*$')


def normalize_query(text: str) -> str:
    """Mask entity-specific tokens so the encoder focuses on intent wording."""

    text = str(text or "")
    text = _DEPTH_RE.sub("", text)
    text = _PAREN_TYPE_RE.sub("", text)
    for zone_name in _ZONE_NAMES:
        text = text.replace(zone_name, "ZONE")
    text = _TYPE_RE.sub("TYPE", text)
    text = _INST_ID_RE.sub(
        lambda match: "INSTR_ID" if any(ch.isdigit() for ch in match.group()) else match.group(),
        text,
    )
    text = _BARE_NUM_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def build_feature_text(query: str) -> str:
    raw_query = re.sub(r"\s+", " ", str(query or "")).strip()
    normalized = normalize_query(raw_query)
    return normalized or raw_query


def _find_secrets_file(start_dir: Path) -> Path | None:
    for parent in [start_dir] + list(start_dir.parents):
        candidate = parent / ".streamlit" / "secrets.toml"
        if candidate.exists():
            return candidate
    return None


def _find_credentials_file(start_dir: Path) -> Path | None:
    for parent in [start_dir] + list(start_dir.parents):
        candidate = parent / "google_credentials.json"
        if candidate.exists():
            return candidate
    return None


def read_google_project_id(start_dir: Path) -> str:
    secrets_file = _find_secrets_file(start_dir)
    if secrets_file is None:
        raise FileNotFoundError("Could not find .streamlit/secrets.toml in this workspace tree.")

    for line in secrets_file.read_text(encoding="utf-8").splitlines():
        match = _PROJECT_ID_RE.match(line.strip())
        if match:
            return match.group(1)

    raise ValueError(f"google_project_id not found in {secrets_file}")


def configure_google_credentials(start_dir: Path) -> Path:
    creds = _find_credentials_file(start_dir)
    if creds is None:
        raise FileNotFoundError("Could not find google_credentials.json in this workspace tree.")

    os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", str(creds.resolve()))
    return creds


class VertexTextEmbedder:
    """Thin cached wrapper around Vertex AI text-embedding-004."""

    def __init__(
        self,
        *,
        project_id: str,
        cache_path: Path | None = None,
        model_name: str = "text-embedding-004",
    ):
        warnings.filterwarnings(
            "ignore",
            category=FutureWarning,
            module=r"google\.cloud\.aiplatform\..*",
        )
        warnings.filterwarnings(
            "ignore",
            category=UserWarning,
            module=r"vertexai\._model_garden\._model_garden_models",
        )

        import vertexai
        from vertexai.language_models import TextEmbeddingModel

        vertexai.init(project=project_id)
        self.model = TextEmbeddingModel.from_pretrained(model_name)
        self.model_name = model_name
        self.cache_path = cache_path
        self.cache: dict[str, list[float]] = {}

        if self.cache_path and self.cache_path.exists():
            with self.cache_path.open("rb") as file_obj:
                cached = pickle.load(file_obj)
            if isinstance(cached, dict):
                self.cache = {str(key): list(value) for key, value in cached.items()}

    def _persist_cache(self) -> None:
        if not self.cache_path:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        with self.cache_path.open("wb") as file_obj:
            pickle.dump(self.cache, file_obj)

    def encode(self, texts: Sequence[str], *, batch_size: int = 32) -> np.ndarray:
        ordered = [str(text or "") for text in texts]
        missing = [text for text in dict.fromkeys(ordered) if text not in self.cache]

        for start in range(0, len(missing), batch_size):
            batch = missing[start : start + batch_size]
            if not batch:
                continue
            embeddings = self.model.get_embeddings(batch)
            for text, emb in zip(batch, embeddings):
                self.cache[text] = list(emb.values)

        if missing:
            self._persist_cache()

        return np.asarray([self.cache[text] for text in ordered], dtype=np.float32)


def top_labels(classes: Iterable[str], probs: Iterable[float], *, k: int = 3) -> str:
    pairs = sorted(zip(classes, probs), key=lambda item: item[1], reverse=True)[:k]
    return "|".join(f"{label}:{score:.4f}" for label, score in pairs)

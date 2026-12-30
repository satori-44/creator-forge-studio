"""Shared domain constants, timestamps, and helpers for CINEFORGE Edit Intelligence."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_file(path: str | Path) -> str:
    """Compute SHA-256 hex digest of a file using streamed reads."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    """Compute deterministic SHA-256 hex digest of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def stable_id(prefix: str, *parts: str) -> str:
    """Build a deterministic short identifier from normalized source parts."""
    normalized = "|".join(p.strip().lower() for p in parts if p is not None)
    return f"{prefix}_{sha256_text(normalized)[:12]}"


def load_json(path: str | Path) -> Any:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: str | Path, payload: Any) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, sort_keys=False)
        handle.write("\n")
    return target


class CohortLabel(str, Enum):
    EXCEPTIONAL = "exceptional"
    ORDINARY = "ordinary"
    WEAK = "weak"
    EXPERIMENTAL = "experimental"
    EMERGING_CREATOR = "emerging_creator"


class ValidationStage(str, Enum):
    OBSERVED = "OBSERVED"
    PROPOSED = "PROPOSED"
    EVIDENCE_REVIEW = "EVIDENCE_REVIEW"
    CROSS_CREATOR_COMPARISON = "CROSS_CREATOR_COMPARISON"
    BENCHMARK_TEST = "BENCHMARK_TEST"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    VERSIONED_KNOWLEDGE = "VERSIONED_KNOWLEDGE"


class PrincipleScope(str, Enum):
    UNIVERSAL = "universal"
    GENRE_SPECIFIC = "genre_specific"
    STYLE_SPECIFIC = "style_specific"
    EXPERIMENTAL = "experimental"
    REJECTED = "rejected"


VALIDATION_TRANSITIONS: dict[ValidationStage, set[ValidationStage]] = {
    ValidationStage.OBSERVED: {ValidationStage.PROPOSED},
    ValidationStage.PROPOSED: {ValidationStage.EVIDENCE_REVIEW},
    ValidationStage.EVIDENCE_REVIEW: {
        ValidationStage.CROSS_CREATOR_COMPARISON,
        ValidationStage.REJECTED,
    },
    ValidationStage.CROSS_CREATOR_COMPARISON: {
        ValidationStage.BENCHMARK_TEST,
        ValidationStage.REJECTED,
    },
    ValidationStage.BENCHMARK_TEST: {
        ValidationStage.APPROVED,
        ValidationStage.REJECTED,
    },
    ValidationStage.APPROVED: {ValidationStage.VERSIONED_KNOWLEDGE},
    ValidationStage.REJECTED: set(),
    ValidationStage.VERSIONED_KNOWLEDGE: set(),
}


DEFAULT_RESEARCH_NICHES: tuple[str, ...] = (
    "cinematic movie edits",
    "dark cinematic edits",
    "emotional movie edits",
    "character edits",
    "villain edits",
    "hero edits",
    "velocity edits",
    "hardtekk edits",
    "phonk edits",
    "hip-hop edits",
    "anime edits",
    "trailer edits",
    "action edits",
    "romantic edits",
    "atmospheric edits",
    "storytelling edits",
    "beat synchronization edits",
    "experimental editing",
)

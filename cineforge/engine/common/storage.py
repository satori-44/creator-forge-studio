"""Append-only versioned persistence for CINEFORGE intelligence stores.

Rule 12: Never overwrite existing research records. Use versioned observations
and dated performance snapshots.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from cineforge.engine.common.models import sha256_text, utc_now_iso


INTELLIGENCE_ROOT = Path(__file__).resolve().parents[2] / "intelligence"


class VersionedStore:
    """Append-only versioned store for research entities and dated snapshots."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root is not None else INTELLIGENCE_ROOT
        self.root.mkdir(parents=True, exist_ok=True)

    def _category_dir(self, category: str) -> Path:
        path = self.root / category
        path.mkdir(parents=True, exist_ok=True)
        return path

    def write_versioned_record(
        self,
        category: str,
        entity_id: str,
        payload: dict[str, Any],
    ) -> Path:
        """Write an immutable versioned record without overwriting prior versions."""
        category_dir = self._category_dir(category)
        safe_id = entity_id.replace("/", "_").replace(":", "_")
        existing = sorted(category_dir.glob(f"{safe_id}.v*.json"))
        next_version = len(existing) + 1
        recorded_at = utc_now_iso()
        envelope = {
            "entity_id": entity_id,
            "category": category,
            "version": next_version,
            "recorded_at": recorded_at,
            "content_sha256": sha256_text(json.dumps(payload, sort_keys=True)),
            "data": payload,
        }
        target = category_dir / f"{safe_id}.v{next_version:04d}.json"
        if target.exists():
            raise FileExistsError(f"Refusing to overwrite immutable record: {target}")
        with target.open("w", encoding="utf-8") as handle:
            json.dump(envelope, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        return target

    def append_snapshot(self, category: str, stream_name: str, entry: dict[str, Any]) -> Path:
        """Append a dated observation to an append-only JSONL ledger."""
        category_dir = self._category_dir(category)
        ledger = category_dir / f"{stream_name}.jsonl"
        record = {
            "recorded_at": utc_now_iso(),
            **entry,
        }
        with ledger.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return ledger

    def read_latest_version(self, category: str, entity_id: str) -> dict[str, Any] | None:
        category_dir = self._category_dir(category)
        safe_id = entity_id.replace("/", "_").replace(":", "_")
        existing = sorted(category_dir.glob(f"{safe_id}.v*.json"))
        if not existing:
            return None
        with existing[-1].open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def list_latest_records(self, category: str) -> list[dict[str, Any]]:
        category_dir = self._category_dir(category)
        grouped: dict[str, list[Path]] = {}
        for file_path in sorted(category_dir.glob("*.v*.json")):
            prefix = file_path.name.rsplit(".v", 1)[0]
            grouped.setdefault(prefix, []).append(file_path)
        latest: list[dict[str, Any]] = []
        for files in grouped.values():
            with files[-1].open("r", encoding="utf-8") as handle:
                latest.append(json.load(handle))
        return latest

    def read_snapshots(self, category: str, stream_name: str) -> list[dict[str, Any]]:
        ledger = self._category_dir(category) / f"{stream_name}.jsonl"
        if not ledger.exists():
            return []
        rows: list[dict[str, Any]] = []
        with ledger.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

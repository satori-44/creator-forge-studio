"""Immutable SHA-256 provenance ledger for acquired reference assets."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any

from cineforge.engine.common.models import sha256_file, utc_now_iso


@dataclass(frozen=True)
class ProvenanceRecord:
    video_id: str
    source_url: str
    source_provider: str
    acquisition_mode: str
    permission_status: str
    permission_reason: str
    license_notes: str
    retrieved_at: str
    local_media_path: str | None = None
    media_sha256: str | None = None
    file_size_bytes: int | None = None


class ProvenanceLedger:
    """Append-only provenance registry preventing duplicate or unverified assets."""

    def __init__(self, ledger_path: str | Path) -> None:
        self.ledger_path = Path(ledger_path)
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)

    def register(
        self,
        *,
        video_id: str,
        source_url: str,
        source_provider: str,
        acquisition_mode: str,
        permission_status: str,
        permission_reason: str,
        license_notes: str = "",
        local_media_path: str | Path | None = None,
    ) -> ProvenanceRecord:
        media_sha: str | None = None
        size_bytes: int | None = None
        media_str: str | None = None

        if local_media_path is not None:
            path = Path(local_media_path)
            if not path.exists() or not path.is_file():
                raise FileNotFoundError(f"Cannot register missing media file: {path}")
            size_bytes = path.stat().st_size
            if size_bytes <= 0:
                raise ValueError(f"Media file integrity check failed (0 bytes): {path}")
            media_sha = sha256_file(path)
            media_str = str(path.resolve())

        record = ProvenanceRecord(
            video_id=video_id,
            source_url=source_url,
            source_provider=source_provider,
            acquisition_mode=acquisition_mode,
            permission_status=permission_status,
            permission_reason=permission_reason,
            license_notes=license_notes,
            retrieved_at=utc_now_iso(),
            local_media_path=media_str,
            media_sha256=media_sha,
            file_size_bytes=size_bytes,
        )

        with self.ledger_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")
        return record

    def list_records(self) -> list[dict[str, Any]]:
        if not self.ledger_path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with self.ledger_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def has_video(self, video_id: str) -> bool:
        return any(row.get("video_id") == video_id for row in self.list_records())

    def find_by_sha256(self, digest: str) -> dict[str, Any] | None:
        for row in self.list_records():
            if row.get("media_sha256") == digest:
                return row
        return None

"""Policy-gated yt-dlp media acquisition with integrity verification and provenance logging."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any
from urllib.parse import urlparse

from cineforge.engine.acquisition.permissions.policy import PermissionDecision, PermissionPolicy
from cineforge.engine.acquisition.provenance.ledger import ProvenanceLedger, ProvenanceRecord
from cineforge.engine.common.models import write_json


@dataclass(frozen=True)
class AcquisitionResult:
    video_id: str
    status: str  # acquired | supplied_local | metadata_only | denied | failed
    decision: PermissionDecision
    local_media_path: str | None
    media_sha256: str | None
    metadata_path: str | None
    provenance: ProvenanceRecord | None
    note: str = ""


class YtDlpAcquirer:
    """Authorized media acquirer wrapping yt-dlp behind PermissionPolicy and ProvenanceLedger."""

    def __init__(
        self,
        *,
        reference_dir: str | Path,
        policy: PermissionPolicy,
        ledger: ProvenanceLedger,
        ytdlp_bin: str = "yt-dlp",
    ) -> None:
        self.reference_dir = Path(reference_dir)
        self.reference_dir.mkdir(parents=True, exist_ok=True)
        self.archive_file = self.reference_dir / "download_archive.txt"
        self.policy = policy
        self.ledger = ledger
        self.ytdlp_bin = ytdlp_bin

    def is_ytdlp_installed(self) -> bool:
        return shutil.which(self.ytdlp_bin) is not None

    def inspect_metadata(self, url: str) -> dict[str, Any]:
        decision = self.policy.evaluate(url, intent="metadata")
        if not decision.allowed:
            raise PermissionError(f"Metadata inspection denied for {url}: {decision.reason}")
        if not self.is_ytdlp_installed():
            return {"status": "yt_dlp_missing", "url": url}

        proc = subprocess.run(
            [self.ytdlp_bin, "--dump-single-json", "--no-download", "--no-warnings", url],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        if proc.returncode != 0:
            return {"status": "extractor_error", "url": url, "stderr": proc.stderr.strip()}
        return json.loads(proc.stdout)

    def acquire(
        self,
        *,
        video_id: str,
        source_url: str,
        source_provider: str = "yt_dlp",
        explicit_consent: bool = False,
        license_notes: str = "",
        supplied_local_path: str | Path | None = None,
        dry_run: bool = False,
    ) -> AcquisitionResult:
        # Handle user-supplied local asset first if provided.
        if supplied_local_path is not None:
            local_file = Path(supplied_local_path)
            local_url = f"local://{local_file.name}"
            decision = self.policy.evaluate(local_url, intent="download", license_notes=license_notes)
            if not decision.allowed or not local_file.exists():
                return AcquisitionResult(
                    video_id=video_id,
                    status="denied" if not decision.allowed else "failed",
                    decision=decision,
                    local_media_path=None,
                    media_sha256=None,
                    metadata_path=None,
                    provenance=None,
                    note="Supplied file missing or disallowed by policy.",
                )

            dest_dir = self.reference_dir / video_id
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_file = dest_dir / local_file.name
            if local_file.resolve() != dest_file.resolve():
                shutil.copy2(local_file, dest_file)

            prov = self.ledger.register(
                video_id=video_id,
                source_url=source_url,
                source_provider=source_provider,
                acquisition_mode="supplied_local_file",
                permission_status=decision.permission_status,
                permission_reason=decision.reason,
                license_notes=decision.license_notes,
                local_media_path=dest_file,
            )
            meta_path = write_json(
                dest_dir / f"{video_id}.metadata.json",
                {
                    "video_id": video_id,
                    "source_url": source_url,
                    "media_sha256": prov.media_sha256,
                    "acquisition_mode": "supplied_local_file",
                },
            )
            return AcquisitionResult(
                video_id=video_id,
                status="supplied_local",
                decision=decision,
                local_media_path=prov.local_media_path,
                media_sha256=prov.media_sha256,
                metadata_path=str(meta_path),
                provenance=prov,
                note="Isolated copy verified and registered with SHA-256 provenance.",
            )

        decision = self.policy.evaluate(
            source_url,
            intent="download",
            explicit_consent=explicit_consent,
            license_notes=license_notes,
        )
        if not decision.allowed:
            prov = self.ledger.register(
                video_id=video_id,
                source_url=source_url,
                source_provider=source_provider,
                acquisition_mode=decision.acquisition_mode,
                permission_status=decision.permission_status,
                permission_reason=decision.reason,
                license_notes=decision.license_notes,
                local_media_path=None,
            )
            status = "metadata_only" if decision.permission_status == "metadata_only" else "denied"
            return AcquisitionResult(
                video_id=video_id,
                status=status,
                decision=decision,
                local_media_path=None,
                media_sha256=None,
                metadata_path=None,
                provenance=prov,
                note=decision.reason,
            )

        if dry_run or not self.is_ytdlp_installed():
            prov = self.ledger.register(
                video_id=video_id,
                source_url=source_url,
                source_provider=source_provider,
                acquisition_mode="metadata_only",
                permission_status="metadata_only",
                permission_reason="Dry run or yt-dlp unavailable; recorded metadata_only provenance.",
                license_notes=decision.license_notes,
                local_media_path=None,
            )
            return AcquisitionResult(
                video_id=video_id,
                status="metadata_only",
                decision=decision,
                local_media_path=None,
                media_sha256=None,
                metadata_path=None,
                provenance=prov,
                note="Dry run or yt-dlp unavailable; no binary media downloaded.",
            )

        dest_dir = self.reference_dir / video_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        out_template = str(dest_dir / f"{video_id}.%(ext)s")
        cmd = [
            self.ytdlp_bin,
            "--no-playlist",
            "--download-archive",
            str(self.archive_file),
            "--write-info-json",
            "-f",
            "mp4/bestvideo+bestaudio/best",
            "-o",
            out_template,
            source_url,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=180)
        if proc.returncode != 0:
            return AcquisitionResult(
                video_id=video_id,
                status="failed",
                decision=decision,
                local_media_path=None,
                media_sha256=None,
                metadata_path=None,
                provenance=None,
                note=f"yt-dlp exited {proc.returncode}: {proc.stderr.strip()[:300]}",
            )

        media_candidates = [
            p for p in dest_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}
        ]
        if not media_candidates:
            return AcquisitionResult(
                video_id=video_id,
                status="failed",
                decision=decision,
                local_media_path=None,
                media_sha256=None,
                metadata_path=None,
                provenance=None,
                note="yt-dlp succeeded but produced no media file.",
            )

        media_file = media_candidates[0]
        prov = self.ledger.register(
            video_id=video_id,
            source_url=source_url,
            source_provider=source_provider,
            acquisition_mode="authorized_download",
            permission_status="approved",
            permission_reason=decision.reason,
            license_notes=decision.license_notes,
            local_media_path=media_file,
        )
        info_json = dest_dir / f"{video_id}.info.json"
        return AcquisitionResult(
            video_id=video_id,
            status="acquired",
            decision=decision,
            local_media_path=prov.local_media_path,
            media_sha256=prov.media_sha256,
            metadata_path=str(info_json) if info_json.exists() else None,
            provenance=prov,
            note="Authorized media acquired, verified, and logged.",
        )

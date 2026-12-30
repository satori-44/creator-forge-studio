"""Workflow Step 4: Policy-gated reference media acquisition and SHA-256 provenance logging."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.acquisition.permissions.policy import PermissionPolicy
from cineforge.engine.acquisition.provenance.ledger import ProvenanceLedger
from cineforge.engine.acquisition.ytdlp.acquirer import YtDlpAcquirer
from cineforge.engine.common.models import load_json, write_json


def run_acquire_references(
    *,
    catalog: list[dict[str, Any]],
    output_dir: str | Path,
    policy: PermissionPolicy | None = None,
    supplied_media_map: dict[str, str | Path] | None = None,
    dry_run: bool = True,
) -> list[dict[str, Any]]:
    out = Path(output_dir)
    active_policy = policy or PermissionPolicy()
    ledger = ProvenanceLedger(out / "provenance_ledger.jsonl")
    acquirer = YtDlpAcquirer(
        reference_dir=out / "reference_media",
        policy=active_policy,
        ledger=ledger,
    )
    media_map = supplied_media_map or {}

    for video in catalog:
        vid = video["video_id"]
        res = acquirer.acquire(
            video_id=vid,
            source_url=video["source_url"],
            source_provider=video["provenance"]["source_provider"],
            supplied_local_path=media_map.get(vid),
            dry_run=dry_run,
        )
        video["local_media_path"] = res.local_media_path
        video["media_sha256"] = res.media_sha256
        if res.provenance is not None:
            video["provenance"] = {
                "source_provider": res.provenance.source_provider,
                "acquisition_mode": res.provenance.acquisition_mode,
                "permission_status": res.provenance.permission_status,
                "permission_reason": res.provenance.permission_reason,
                "license_notes": res.provenance.license_notes,
                "retrieved_at": res.provenance.retrieved_at,
            }

    write_json(out / "reference_video_catalog.json", catalog)
    return catalog


def main() -> None:
    parser = argparse.ArgumentParser(description="Acquire authorized media and log SHA-256 provenance.")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--live-download", action="store_true", help="Execute yt-dlp for explicitly authorized URLs.")
    args = parser.parse_args()
    out = Path(args.output_dir)
    catalog = run_acquire_references(
        catalog=load_json(out / "reference_video_catalog.json"),
        output_dir=out,
        dry_run=not args.live_download,
    )
    print(f"Processed provenance for {len(catalog)} reference videos.")


if __name__ == "__main__":
    main()

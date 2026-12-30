"""Workflow Step 1: Discover editing niches and recurring creators."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.acquisition.tiktok.providers import (
    ManualReferenceProvider,
    ProviderRegistry,
    TikTokBusinessAPIProvider,
    TikTokResearchAPIProvider,
)
from cineforge.engine.common.models import write_json
from cineforge.engine.research.discovery.discoverer import ResearchDiscoverer


def run_discover_creators(
    *,
    dataset_path: str | Path,
    output_dir: str | Path,
    niches: list[str] | None = None,
) -> dict[str, Any]:
    registry = ProviderRegistry(
        providers=[
            TikTokResearchAPIProvider(),
            TikTokBusinessAPIProvider(),
            ManualReferenceProvider(dataset_path),
        ]
    )
    discoverer = ResearchDiscoverer(registry)
    result = discoverer.discover_creators_and_videos(niches=niches)

    out = Path(output_dir)
    write_json(out / "creator_profiles.json", result["creators"])
    write_json(out / "discovered_candidates.json", result["videos"])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage A-B: Discover creators across editing niches.")
    parser.add_argument("--dataset", required=True, help="Path to manual/exported reference dataset JSON.")
    parser.add_argument("--output-dir", required=True, help="Output directory for run artifacts.")
    args = parser.parse_args()
    res = run_discover_creators(dataset_path=args.dataset, output_dir=args.output_dir)
    print(f"Discovered {len(res['creators'])} creators and {len(res['videos'])} candidate videos.")


if __name__ == "__main__":
    main()

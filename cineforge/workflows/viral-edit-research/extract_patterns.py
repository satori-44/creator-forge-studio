"""Workflow Step 7: Comparative editing pattern extraction across cohorts and creators."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.common.models import load_json, write_json
from cineforge.engine.research.pattern_extraction.extractor import PatternExtractor


def run_extract_patterns(
    *,
    video_analyses: list[dict[str, Any]],
    audience_insights: list[dict[str, Any]],
    output_dir: str | Path,
) -> list[dict[str, Any]]:
    patterns = PatternExtractor().extract(
        video_analyses=video_analyses,
        audience_insights=audience_insights,
    )
    write_json(Path(output_dir) / "editing_patterns.json", patterns)
    return patterns


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract comparative editing patterns.")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    res = run_extract_patterns(
        video_analyses=load_json(out / "video_analysis.json"),
        audience_insights=load_json(out / "audience_insights.json"),
        output_dir=out,
    )
    print(f"Extracted {len(res)} comparative editing patterns.")


if __name__ == "__main__":
    main()

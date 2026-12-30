"""Workflow Step 6: Permitted audience comment acquisition and multi-dimensional analysis."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.acquisition.comments.provider import (
    CommentProviderRouter,
    ManualCommentExportProvider,
)
from cineforge.engine.common.models import load_json, write_json
from cineforge.engine.research.comments.intelligence import AudienceCommentAnalyzer


def run_analyze_comments(
    *,
    catalog: list[dict[str, Any]],
    comments_path: str | Path | None,
    output_dir: str | Path,
) -> list[dict[str, Any]]:
    router = CommentProviderRouter(
        providers=[ManualCommentExportProvider(comments_path)]
    )
    analyzer = AudienceCommentAnalyzer()
    insights: list[dict[str, Any]] = []

    for video in catalog:
        vid = video["video_id"]
        comments, provider_name = router.fetch_comments(vid, max_comments=250)
        report = analyzer.analyze_video_comments(
            video_id=vid,
            comments=comments,
            source_provider=provider_name if provider_name != "unavailable" else "user_comment_export",
        )
        insights.append(report)

    write_json(Path(output_dir) / "audience_insights.json", insights)
    return insights


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze audience comments into structured insight reports.")
    parser.add_argument("--comments", required=True, help="Path to permitted comments export JSON.")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    res = run_analyze_comments(
        catalog=load_json(out / "reference_video_catalog.json"),
        comments_path=args.comments,
        output_dir=out,
    )
    print(f"Generated audience insight reports for {len(res)} videos.")


if __name__ == "__main__":
    main()

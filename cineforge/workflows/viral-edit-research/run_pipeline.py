"""End-to-End CINEFORGE Viral Edit Intelligence Research Pipeline Orchestrator.

Produces all 10 required research run outputs:
1. research_manifest.json
2. creator_profiles.json
3. reference_video_catalog.json
4. engagement_metrics.json
5. audience_insights.json
6. video_analysis.json
7. shot_analysis.json
8. editing_patterns.json
9. editing_principles.json
10. research_report.md
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

WORKFLOW_DIR = Path(__file__).resolve().parent
REPO_ROOT = WORKFLOW_DIR.parents[2]
for p in (str(REPO_ROOT), str(WORKFLOW_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from acquire_references import run_acquire_references
from analyze_comments import run_analyze_comments
from analyze_references import run_analyze_references
from collect_metadata import run_collect_metadata
from discover_creators import run_discover_creators
from discover_edits import run_discover_edits
from extract_patterns import run_extract_patterns
from generate_principles import run_generate_principles
from validate_knowledge import run_validate_knowledge

from cineforge.engine.common.models import load_json, stable_id, utc_now_iso, write_json


REQUIRED_RUN_ARTIFACTS: tuple[str, ...] = (
    "research_manifest.json",
    "creator_profiles.json",
    "reference_video_catalog.json",
    "engagement_metrics.json",
    "audience_insights.json",
    "video_analysis.json",
    "shot_analysis.json",
    "editing_patterns.json",
    "editing_principles.json",
    "research_report.md",
)


def _render_report_markdown(
    *,
    run_id: str,
    creators: list[dict[str, Any]],
    catalog: list[dict[str, Any]],
    patterns: list[dict[str, Any]],
    principles: list[dict[str, Any]],
    validation: dict[str, Any],
) -> str:
    lines = [
        f"# CINEFORGE Edit Intelligence Research Report ({run_id})",
        "",
        f"- **Generated:** {utc_now_iso()}",
        f"- **Creators Studied:** {len(creators)}",
        f"- **Reference Videos Analyzed:** {len(catalog)}",
        f"- **Patterns Extracted:** {len(patterns)}",
        f"- **Principles Approved:** {validation['approved_count']}",
        f"- **Principles Rejected:** {validation['rejected_count']}",
        f"- **Quality Gates Passed:** `{validation['quality_gates']['passed']}`",
        "",
        "## Top Creators (Ranked by Consistency, Not Follower Count)",
        "",
        "| Rank | Creator | Consistency Score | Followers | Videos |",
        "|---:|---|---:|---:|---:|",
    ]
    for c in creators[:5]:
        lines.append(
            f"| {c.get('creator_rank')} | `{c['username']}` | {c.get('consistency_score')} | "
            f"{c.get('follower_count', 'N/A')} | {len(c.get('known_video_ids', []))} |"
        )

    lines.extend(
        [
            "",
            "## Comparative Pattern Lift (Exceptional vs. Weak)",
            "",
            "| Pattern | Classification | Creators | Exceptional Rate | Weak Rate | Lift |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for p in patterns:
        st = p["comparative_stats"]
        lines.append(
            f"| {p['pattern_name']} | `{p['classification']}` | {p['independent_creator_count']} | "
            f"{st['exceptional_rate']:.2f} | {st['weak_rate']:.2f} | {st['discriminative_lift']:+.2f} |"
        )

    lines.extend(["", "## Validated Editing Principles", ""])
    for pr in principles:
        bench = pr.get("benchmark_summary") or {}
        lines.append(
            f"- **{pr['title']}** (`{pr['validation_stage']}`, scope=`{pr['scope']}`, "
            f"creators={pr['independent_creator_count']}, "
            f"benchmark_win_rate={bench.get('human_preference_win_rate', 'N/A')})"
        )

    lines.extend(
        [
            "",
            "## Quality Gate Summary",
            "",
            f"- Failures: {validation['quality_gates']['failure_count']}",
            f"- Warnings: {validation['quality_gates']['warning_count']}",
        ]
    )
    for w in validation["quality_gates"]["warnings"]:
        lines.append(f"  - Warning: {w}")
    for f in validation["quality_gates"]["failures"]:
        lines.append(f"  - Failure: {f}")
    lines.append("")
    return "\n".join(lines)


def run_full_pipeline(
    *,
    dataset_path: str | Path,
    comments_path: str | Path | None,
    output_dir: str | Path,
    supplied_media_map: dict[str, str | Path] | None = None,
    intelligence_root: str | Path | None = None,
    commercial_mode: bool = True,
) -> dict[str, Any]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    started_at = utc_now_iso()
    run_id = stable_id("run", str(dataset_path), started_at)

    disc = run_discover_creators(dataset_path=dataset_path, output_dir=out)
    ranked = run_discover_edits(
        creators=disc["creators"],
        candidate_videos=disc["videos"],
        output_dir=out,
    )
    catalog = run_collect_metadata(candidate_videos=disc["videos"], output_dir=out)
    catalog = run_acquire_references(
        catalog=catalog,
        output_dir=out,
        supplied_media_map=supplied_media_map,
        dry_run=True,
    )
    ref_analysis = run_analyze_references(
        catalog=catalog,
        raw_candidates=disc["videos"],
        output_dir=out,
        commercial_mode=commercial_mode,
    )
    audience = run_analyze_comments(
        catalog=catalog,
        comments_path=comments_path,
        output_dir=out,
    )
    patterns = run_extract_patterns(
        video_analyses=ref_analysis["video_analyses"],
        audience_insights=audience,
        output_dir=out,
    )
    run_generate_principles(patterns=patterns, output_dir=out)
    validation = run_validate_knowledge(
        output_dir=out,
        intelligence_root=intelligence_root,
        promote_approved=True,
    )

    principles = load_json(out / "editing_principles.json")
    report_md = _render_report_markdown(
        run_id=run_id,
        creators=ranked["creators"],
        catalog=catalog,
        patterns=patterns,
        principles=principles,
        validation=validation,
    )
    (out / "research_report.md").write_text(report_md, encoding="utf-8")

    manifest = {
        "run_id": run_id,
        "subsystem": "CINEFORGE / INTELLIGENCE / EDIT INTELLIGENCE",
        "started_at": started_at,
        "completed_at": utc_now_iso(),
        "commercial_mode": commercial_mode,
        "inputs": {
            "dataset_path": str(Path(dataset_path).resolve()),
            "comments_path": str(Path(comments_path).resolve()) if comments_path else None,
        },
        "counts": {
            "creators": len(ranked["creators"]),
            "reference_videos": len(catalog),
            "audience_reports": len(audience),
            "patterns": len(patterns),
            "principles_total": len(principles),
            "principles_approved": validation["approved_count"],
            "principles_rejected": validation["rejected_count"],
        },
        "cohorts": ranked["cohorts"],
        "quality_gates": validation["quality_gates"],
        "artifacts": list(REQUIRED_RUN_ARTIFACTS),
    }
    write_json(out / "research_manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the complete CINEFORGE Viral Edit Intelligence pipeline.")
    parser.add_argument("--input-dir", required=True, help="Directory containing sample_dataset.json and sample_comments.json.")
    parser.add_argument("--output-dir", required=True, help="Directory where all 10 run artifacts will be written.")
    parser.add_argument("--persist-store", action="store_true", help="Persist versioned knowledge into cineforge/intelligence/.")
    args = parser.parse_args()

    in_dir = Path(args.input_dir)
    manifest = run_full_pipeline(
        dataset_path=in_dir / "sample_dataset.json",
        comments_path=in_dir / "sample_comments.json",
        output_dir=args.output_dir,
        intelligence_root=(REPO_ROOT / "cineforge" / "intelligence") if args.persist_store else None,
    )
    print(
        f"Run {manifest['run_id']} finished: quality_gates_passed={manifest['quality_gates']['passed']}, "
        f"approved_principles={manifest['counts']['principles_approved']}"
    )


if __name__ == "__main__":
    main()

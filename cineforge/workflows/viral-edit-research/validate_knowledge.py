"""Workflow Step 9: Run 7-stage validation, benchmark testing, quality gates, and versioned promotion."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.common.models import load_json, write_json
from cineforge.engine.common.storage import VersionedStore
from cineforge.engine.research.creative_director_bridge import CreativeDirectorBridge
from cineforge.engine.research.validation.benchmark import EditingIntelligenceBenchmark
from cineforge.engine.research.validation.quality_gates import evaluate_research_quality_gates
from cineforge.engine.research.validation.validator import KnowledgeValidator


def run_validate_knowledge(
    *,
    output_dir: str | Path,
    intelligence_root: str | Path | None = None,
    promote_approved: bool = True,
) -> dict[str, Any]:
    out = Path(output_dir)
    creators = load_json(out / "creator_profiles.json")
    catalog = load_json(out / "reference_video_catalog.json")
    engagement = load_json(out / "engagement_metrics.json")
    audience = load_json(out / "audience_insights.json")
    shots = load_json(out / "shot_analysis.json")
    patterns = load_json(out / "editing_patterns.json")
    principles = load_json(out / "editing_principles.json")

    store = VersionedStore(intelligence_root) if intelligence_root is not None else None

    # Load benchmark suite if present
    bench_file = REPO_ROOT / "cineforge" / "intelligence" / "validation_history" / "benchmark_suite.json"
    cases = load_json(bench_file).get("cases") if bench_file.exists() else None
    benchmark = EditingIntelligenceBenchmark(cases=cases)

    validator = KnowledgeValidator(benchmark=benchmark, store=store)
    val_result = validator.validate_principles(
        principles=principles,
        patterns=patterns,
        promote_approved=promote_approved,
    )

    write_json(out / "editing_principles.json", principles)
    write_json(out / "validation_history.json", val_result["history"])

    gate_report = evaluate_research_quality_gates(
        creators=creators,
        reference_videos=catalog,
        engagement_snapshots=engagement,
        audience_insights=audience,
        shot_analyses=shots,
        patterns=patterns,
        principles=principles,
    )

    if store is not None and gate_report.passed:
        for c in creators:
            store.write_versioned_record("creators", c["creator_id"], c)
        for v in catalog:
            store.write_versioned_record("reference_catalog", v["video_id"], v)
        for a in audience:
            store.write_versioned_record("audience_insights", a["video_id"], a)
        for p in patterns:
            store.write_versioned_record("editing_patterns", p["pattern_id"], p)

    brief = CreativeDirectorBridge().build_guidance_brief(
        principles=principles,
        patterns=patterns,
        creators=creators,
        audience_insights=audience,
    )
    write_json(out / "creative_director_brief.json", brief)

    return {
        "approved_count": len(val_result["approved"]),
        "rejected_count": len(val_result["rejected"]),
        "quality_gates": gate_report.to_dict(),
        "creative_director_brief": brief,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate principles, run benchmark, and enforce quality gates.")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--persist-store", action="store_true", help="Write versioned records to cineforge/intelligence.")
    args = parser.parse_args()
    res = run_validate_knowledge(
        output_dir=args.output_dir,
        intelligence_root=(REPO_ROOT / "cineforge" / "intelligence") if args.persist_store else None,
    )
    print(
        f"Validation complete: {res['approved_count']} approved, {res['rejected_count']} rejected, "
        f"quality_gates_passed={res['quality_gates']['passed']}"
    )


if __name__ == "__main__":
    main()

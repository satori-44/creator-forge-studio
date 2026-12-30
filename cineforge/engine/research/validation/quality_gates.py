"""Fail-closed Research Quality Gates (Section 11 & Section 14 enforcement)."""

from __future__ import annotations

from typing import Any

from cineforge.engine.common.models import ValidationStage
from cineforge.engine.common.schema_validator import validate_against_schema


class QualityGateReport:
    def __init__(self, passed: bool, failures: list[str], warnings: list[str]) -> None:
        self.passed = passed
        self.failures = failures
        self.warnings = warnings

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "failure_count": len(self.failures),
            "warning_count": len(self.warnings),
            "failures": self.failures,
            "warnings": self.warnings,
        }


def evaluate_research_quality_gates(
    *,
    creators: list[dict[str, Any]],
    reference_videos: list[dict[str, Any]],
    engagement_snapshots: list[dict[str, Any]],
    audience_insights: list[dict[str, Any]],
    shot_analyses: list[dict[str, Any]],
    patterns: list[dict[str, Any]],
    principles: list[dict[str, Any]],
) -> QualityGateReport:
    """Validate all Section 11 quality gates and schema contracts."""
    failures: list[str] = []
    warnings: list[str] = []

    # 1. Schema validation across all structured records
    for c in creators:
        for err in validate_against_schema(c, "creator"):
            failures.append(f"creator[{c.get('creator_id')}]: {err}")
    for v in reference_videos:
        for err in validate_against_schema(v, "reference-video"):
            failures.append(f"video[{v.get('video_id')}]: {err}")
    for e in engagement_snapshots:
        for err in validate_against_schema(e, "engagement"):
            failures.append(f"engagement[{e.get('snapshot_id')}]: {err}")
    for a in audience_insights:
        for err in validate_against_schema(a, "comment-analysis"):
            failures.append(f"audience[{a.get('video_id')}]: {err}")
    for p in patterns:
        for err in validate_against_schema(p, "editing-pattern"):
            failures.append(f"pattern[{p.get('pattern_id')}]: {err}")
    for pr in principles:
        for err in validate_against_schema(pr, "editing-principle"):
            failures.append(f"principle[{pr.get('principle_id')}]: {err}")

    # 2. Duplicate video detection
    video_ids = [v["video_id"] for v in reference_videos]
    if len(video_ids) != len(set(video_ids)):
        failures.append("Duplicate video_id detected in reference_video_catalog.")

    # 3. Creator identity merge / collision check
    creator_ids = [c["creator_id"] for c in creators]
    if len(creator_ids) != len(set(creator_ids)):
        failures.append("Duplicate creator_id detected in creator_profiles.")
    creator_set = set(creator_ids)
    for v in reference_videos:
        if v["creator_id"] not in creator_set:
            failures.append(f"Video {v['video_id']} references unknown creator_id {v['creator_id']}.")

    # 4. Media provenance & unauthorized download check
    for v in reference_videos:
        prov = v.get("provenance", {})
        if not prov.get("source_provider") or not prov.get("retrieved_at"):
            failures.append(f"Missing media provenance fields on video {v['video_id']}.")
        if prov.get("permission_status") == "denied" and v.get("local_media_path"):
            failures.append(f"Unauthorized media acquisition detected on denied video {v['video_id']}.")
        if v.get("local_media_path") and not v.get("media_sha256"):
            failures.append(f"Local media on video {v['video_id']} is missing SHA-256 checksum.")

    # 5. Timestamps present on shots and pattern observations
    for sa in shot_analyses:
        shots = sa.get("shots", [])
        if not shots:
            failures.append(f"Shot analysis missing shot boundaries for video {sa.get('video_id')}.")
        for s in shots:
            if float(s.get("end_sec", 0)) < float(s.get("start_sec", 0)):
                failures.append(f"Invalid shot timestamps on {sa.get('video_id')}:{s.get('shot_id')}.")

    for p in patterns:
        if not p.get("observation_timestamps"):
            failures.append(f"Pattern {p['pattern_id']} missing observation timestamps.")
        for ts in p.get("observation_timestamps", []):
            if float(ts["end_sec"]) < float(ts["start_sec"]):
                failures.append(f"Invalid pattern timestamp on {p['pattern_id']}.")

    # 6. Audience caveats mandatory (never treat comments as universal sentiment)
    for a in audience_insights:
        if not a.get("pii_scrubbed"):
            failures.append(f"PII scrubbing flag false on audience insight {a['video_id']}.")
        if not a.get("caveats"):
            failures.append(f"Missing audience bias/sample-size caveats on {a['video_id']}.")

    # 7. Unvalidated knowledge promotion check
    promoted_stages = {ValidationStage.APPROVED.value, ValidationStage.VERSIONED_KNOWLEDGE.value}
    for pr in principles:
        if pr["validation_stage"] in promoted_stages:
            bench = pr.get("benchmark_summary")
            if not bench or not bench.get("passed"):
                failures.append(
                    f"Principle {pr['principle_id']} reached {pr['validation_stage']} without passing benchmark."
                )
            if int(pr.get("independent_creator_count", 0)) < 2:
                failures.append(
                    f"Principle {pr['principle_id']} promoted with fewer than 2 independent creators."
                )

    # 8. Comparative balance advisory
    cohorts = {v.get("cohort") for v in reference_videos}
    if "weak" not in cohorts and "ordinary" not in cohorts:
        warnings.append("No ordinary or weak comparison videos present; comparative lift may be biased.")

    return QualityGateReport(passed=len(failures) == 0, failures=failures, warnings=warnings)

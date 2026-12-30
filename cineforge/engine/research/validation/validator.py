"""Strict 7-stage Knowledge Validation State Machine.

Stages:
OBSERVED -> PROPOSED -> EVIDENCE_REVIEW -> CROSS_CREATOR_COMPARISON
-> BENCHMARK_TEST -> APPROVED | REJECTED -> VERSIONED_KNOWLEDGE
"""

from __future__ import annotations

from typing import Any

from cineforge.engine.common.models import (
    VALIDATION_TRANSITIONS,
    PrincipleScope,
    ValidationStage,
    utc_now_iso,
)
from cineforge.engine.common.storage import VersionedStore
from cineforge.engine.research.validation.benchmark import EditingIntelligenceBenchmark


class ValidationTransitionError(ValueError):
    """Raised when an invalid stage jump is attempted."""


class KnowledgeValidator:
    """Enforces evidence review, cross-creator comparison, benchmark testing, and versioned promotion."""

    def __init__(
        self,
        *,
        benchmark: EditingIntelligenceBenchmark | None = None,
        store: VersionedStore | None = None,
        min_independent_creators: int = 2,
        min_supporting_videos: int = 2,
        min_discriminative_lift: float = 0.20,
    ) -> None:
        self.benchmark = benchmark or EditingIntelligenceBenchmark()
        self.store = store
        self.min_independent_creators = min_independent_creators
        self.min_supporting_videos = min_supporting_videos
        self.min_discriminative_lift = min_discriminative_lift

    @staticmethod
    def transition(principle: dict[str, Any], target: ValidationStage, *, reason: str, history: list[dict[str, Any]]) -> None:
        current = ValidationStage(principle["validation_stage"])
        if target not in VALIDATION_TRANSITIONS[current]:
            raise ValidationTransitionError(
                f"Illegal transition for {principle['principle_id']}: {current.value} -> {target.value}"
            )
        principle["validation_stage"] = target.value
        principle["updated_at"] = utc_now_iso()
        history.append(
            {
                "principle_id": principle["principle_id"],
                "from_stage": current.value,
                "to_stage": target.value,
                "reason": reason,
                "timestamp": principle["updated_at"],
            }
        )

    def validate_principles(
        self,
        *,
        principles: list[dict[str, Any]],
        patterns: list[dict[str, Any]],
        promote_approved: bool = True,
        external_benchmark_scores: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        patterns_by_id = {p["pattern_id"]: p for p in patterns}
        history: list[dict[str, Any]] = []
        approved: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []

        for principle in principles:
            # Ensure starting at PROPOSED if created at OBSERVED.
            if principle["validation_stage"] == ValidationStage.OBSERVED.value:
                self.transition(principle, ValidationStage.PROPOSED, reason="Queued for validation", history=history)

            # Stage 1: EVIDENCE_REVIEW
            self.transition(principle, ValidationStage.EVIDENCE_REVIEW, reason="Beginning evidence review", history=history)
            src_patterns = [
                patterns_by_id[pid]
                for pid in principle.get("source_pattern_ids", [])
                if pid in patterns_by_id
            ]
            if not src_patterns or len(principle.get("supporting_video_ids", [])) < self.min_supporting_videos:
                principle["scope"] = PrincipleScope.REJECTED.value
                self.transition(
                    principle,
                    ValidationStage.REJECTED,
                    reason=f"Insufficient supporting videos (<{self.min_supporting_videos}) or missing source patterns.",
                    history=history,
                )
                rejected.append(principle)
                continue

            max_lift = max(float(p["comparative_stats"]["discriminative_lift"]) for p in src_patterns)
            if max_lift < self.min_discriminative_lift:
                principle["scope"] = PrincipleScope.REJECTED.value
                self.transition(
                    principle,
                    ValidationStage.REJECTED,
                    reason=f"Comparative discriminative lift {max_lift:.2f} below threshold {self.min_discriminative_lift:.2f}.",
                    history=history,
                )
                rejected.append(principle)
                continue

            # Stage 2: CROSS_CREATOR_COMPARISON
            self.transition(
                principle,
                ValidationStage.CROSS_CREATOR_COMPARISON,
                reason="Evidence review passed; verifying cross-creator independence",
                history=history,
            )
            creator_count = int(principle.get("independent_creator_count", 0))
            if creator_count < self.min_independent_creators:
                principle["scope"] = PrincipleScope.REJECTED.value
                self.transition(
                    principle,
                    ValidationStage.REJECTED,
                    reason=(
                        f"Isolated creator observation (independent_creator_count={creator_count} "
                        f"< {self.min_independent_creators}); cannot promote as general principle."
                    ),
                    history=history,
                )
                rejected.append(principle)
                continue

            # Stage 3: BENCHMARK_TEST
            self.transition(
                principle,
                ValidationStage.BENCHMARK_TEST,
                reason="Cross-creator comparison passed; running unseen movie-and-music benchmark",
                history=history,
            )
            ext = (external_benchmark_scores or {}).get(principle["principle_id"])
            bench = self.benchmark.evaluate_principle(
                principle=principle,
                supporting_patterns=src_patterns,
                external_scores=ext,
            )
            principle["benchmark_summary"] = bench.to_dict()

            if not bench.passed:
                principle["scope"] = PrincipleScope.REJECTED.value
                self.transition(
                    principle,
                    ValidationStage.REJECTED,
                    reason=f"Benchmark failed: win_rate={bench.human_preference_win_rate}, cross_genre={bench.cross_genre_pass_rate}, regressions={bench.regressions_detected}",
                    history=history,
                )
                rejected.append(principle)
                continue

            # Stage 4: APPROVED
            self.transition(
                principle,
                ValidationStage.APPROVED,
                reason="Passed evidence review, cross-creator comparison, and unseen benchmark",
                history=history,
            )

            # Stage 5: VERSIONED_KNOWLEDGE (only when promotion enabled)
            if promote_approved:
                self.transition(
                    principle,
                    ValidationStage.VERSIONED_KNOWLEDGE,
                    reason="Promoted to versioned CINEFORGE editing intelligence store",
                    history=history,
                )
                if self.store is not None:
                    self.store.write_versioned_record(
                        "editing_principles",
                        principle["principle_id"],
                        principle,
                    )
            approved.append(principle)

        if self.store is not None:
            for item in history:
                self.store.append_snapshot("validation_history", "transitions", item)

        return {
            "approved": approved,
            "rejected": rejected,
            "history": history,
        }

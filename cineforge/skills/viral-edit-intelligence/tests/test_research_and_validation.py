"""Tests for ranking, audience intelligence, comparative patterns, validation state machine, and quality gates."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from cineforge.engine.common.models import ValidationStage, load_json
from cineforge.engine.common.storage import VersionedStore
from cineforge.engine.research.comments.intelligence import AudienceCommentAnalyzer
from cineforge.engine.research.creator_ranking.ranker import CreatorRanker
from cineforge.engine.research.engagement.tracker import build_engagement_snapshot
from cineforge.engine.research.pattern_extraction.extractor import PatternExtractor
from cineforge.engine.research.principle_generation.generator import PrincipleGenerator
from cineforge.engine.research.validation.quality_gates import evaluate_research_quality_gates
from cineforge.engine.research.validation.validator import (
    KnowledgeValidator,
    ValidationTransitionError,
)
from cineforge.engine.research.video_ranking.ranker import EditRanker


EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"


class TestResearchAndValidation(unittest.TestCase):
    def test_creator_ranking_prefers_consistency_over_follower_count(self) -> None:
        dataset = load_json(EXAMPLES_DIR / "sample_dataset.json")
        creators = [dict(c, niches=["cinematic movie edits"], known_video_ids=[]) for c in dataset["creators"]]
        creators_by_id = {c["creator_id"]: c for c in creators}
        snaps = [
            build_engagement_snapshot(
                video=v,
                creator_followers=creators_by_id[v["creator_id"]]["follower_count"],
            )
            for v in dataset["videos"]
        ]
        EditRanker().rank_snapshots(snaps)
        ranked_creators = CreatorRanker().rank_creators(creators, snaps)

        # flash_spam has the highest follower count (210k) but must rank LAST due to weak craft & engagement
        self.assertEqual(ranked_creators[-1]["creator_id"], "cr_flash_spam")
        self.assertNotEqual(ranked_creators[0]["creator_id"], "cr_flash_spam")

    def test_audience_comment_sarcasm_slang_and_contradictions(self) -> None:
        analyzer = AudienceCommentAnalyzer()
        comments = [
            {"comment_id": "1", "text": "Bro cooked, this scene hits different and beat sync is insane"},
            {"comment_id": "2", "text": "Totally smooth lol /s"},
            {"comment_id": "3", "text": "W"},
            {"comment_id": "4", "text": "The first scene was better, pacing dragged"},
            {"comment_id": "5", "text": "I felt that ending"},
        ]
        report = analyzer.analyze_video_comments(video_id="v_demo", comments=comments)
        self.assertTrue(report["pii_scrubbed"])
        self.assertEqual(report["sarcasm_flagged_count"], 1)
        self.assertEqual(report["filtered_low_signal_count"], 1)
        self.assertGreaterEqual(report["dimensions"]["emotional_response"].get("satisfaction", 0), 1)
        self.assertGreaterEqual(len(report["contradictory_responses"]), 1)
        self.assertGreaterEqual(len(report["caveats"]), 1)

    def test_comparative_lift_rejects_weak_edit_false_positives(self) -> None:
        analyses = [
            {
                "video_id": "e1", "creator_id": "c1", "niche": "dark cinematic edits", "cohort": "exceptional",
                "observed_techniques": [
                    {"technique_key": "pre_drop_anticipation_hold", "start_sec": 3.0, "end_sec": 5.0},
                    {"technique_key": "rapid_opening_hook", "start_sec": 0.0, "end_sec": 1.2},
                ],
            },
            {
                "video_id": "e2", "creator_id": "c2", "niche": "emotional movie edits", "cohort": "exceptional",
                "observed_techniques": [
                    {"technique_key": "pre_drop_anticipation_hold", "start_sec": 4.0, "end_sec": 6.0},
                    {"technique_key": "rapid_opening_hook", "start_sec": 0.0, "end_sec": 1.5},
                ],
            },
            {
                "video_id": "w1", "creator_id": "c3", "niche": "velocity edits", "cohort": "weak",
                "observed_techniques": [
                    {"technique_key": "rapid_opening_hook", "start_sec": 0.0, "end_sec": 1.1},
                    {"technique_key": "heavy_effect_saturation", "start_sec": 1.0, "end_sec": 8.0},
                ],
            },
            {
                "video_id": "w2", "creator_id": "c3", "niche": "hardtekk edits", "cohort": "weak",
                "observed_techniques": [
                    {"technique_key": "rapid_opening_hook", "start_sec": 0.0, "end_sec": 1.3},
                    {"technique_key": "heavy_effect_saturation", "start_sec": 1.0, "end_sec": 9.0},
                ],
            },
        ]
        patterns = PatternExtractor().extract(video_analyses=analyses, audience_insights=[])
        by_name = {p["pattern_name"]: p for p in patterns}

        self.assertEqual(by_name["Pre-Drop Visual Anticipation Hold"]["classification"], "repeated")
        self.assertEqual(by_name["Rapid Opening Hook"]["classification"], "baseline_non_discriminative")
        self.assertEqual(by_name["Heavy Effect & Transition Saturation"]["classification"], "failed")

        principles = PrincipleGenerator().generate(patterns=patterns)
        titles = [pr["title"] for pr in principles]
        self.assertTrue(any("Anticipation" in t for t in titles))
        self.assertFalse(any("Saturation" in t for t in titles))
        self.assertFalse(any("Rapid Opening" in t for t in titles))

    def test_validation_state_machine_prevents_stage_skipping_and_single_creator_promotion(self) -> None:
        dummy_principle = {
            "principle_id": "princ_test",
            "validation_stage": ValidationStage.PROPOSED.value,
        }
        with self.assertRaises(ValidationTransitionError):
            KnowledgeValidator.transition(
                dummy_principle,
                ValidationStage.APPROVED,
                reason="Illegal jump",
                history=[],
            )

        single_creator_pattern = {
            "pattern_id": "pat_solo",
            "pattern_name": "Solo Trick",
            "description": "Only seen once.",
            "category": "experimental",
            "classification": "rare_successful",
            "supporting_references": ["v1", "v2"],
            "independent_creator_count": 1,
            "observation_timestamps": [{"video_id": "v1", "start_sec": 0.0, "end_sec": 1.0}],
            "comparative_stats": {"exceptional_rate": 0.8, "ordinary_rate": 0.0, "weak_rate": 0.0, "discriminative_lift": 0.8},
            "audience_evidence": [],
            "exceptions": [],
            "confidence": 0.6,
            "validation_status": "OBSERVED",
        }
        proposals = PrincipleGenerator().generate(patterns=[single_creator_pattern])
        val = KnowledgeValidator().validate_principles(principles=proposals, patterns=[single_creator_pattern])
        self.assertEqual(len(val["approved"]), 0)
        self.assertEqual(len(val["rejected"]), 1)
        self.assertEqual(val["rejected"][0]["validation_stage"], ValidationStage.REJECTED.value)

    def test_versioned_store_never_overwrites_prior_versions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = VersionedStore(tmp)
            p1 = store.write_versioned_record("creators", "cr_1", {"score": 80})
            p2 = store.write_versioned_record("creators", "cr_1", {"score": 88})
            self.assertNotEqual(p1, p2)
            self.assertTrue(p1.exists() and p2.exists())
            latest = store.read_latest_version("creators", "cr_1")
            self.assertEqual(latest["version"], 2)
            self.assertEqual(latest["data"]["score"], 88)

    def test_quality_gates_fail_on_unbenchmarked_promotion(self) -> None:
        bad_principle = {
            "principle_id": "princ_bad",
            "version": 1,
            "title": "Unvalidated Rule",
            "technique": "Some technique text",
            "purpose": "Some purpose text",
            "when_appropriate": "Sometimes",
            "when_to_avoid": "Other times",
            "musical_conditions": "Any",
            "storytelling_conditions": "Any",
            "visual_conditions": "Any",
            "supporting_audience_responses": [],
            "observed_exceptions": [],
            "test_protocol": "Test it",
            "source_pattern_ids": ["pat_1"],
            "supporting_video_ids": ["v1"],
            "independent_creator_count": 1,
            "scope": "universal",
            "validation_stage": "APPROVED",
            "benchmark_summary": None,
            "created_at": "2026-12-15T00:00:00Z",
        }
        gate = evaluate_research_quality_gates(
            creators=[],
            reference_videos=[],
            engagement_snapshots=[],
            audience_insights=[],
            shot_analyses=[],
            patterns=[],
            principles=[bad_principle],
        )
        self.assertFalse(gate.passed)
        self.assertTrue(any("without passing benchmark" in f for f in gate.failures))


if __name__ == "__main__":
    unittest.main()

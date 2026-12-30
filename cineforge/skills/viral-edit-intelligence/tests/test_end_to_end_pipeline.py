"""End-to-end verification of the 9-stage CINEFORGE Viral Edit Intelligence pipeline."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[4]
WORKFLOW_DIR = REPO_ROOT / "cineforge" / "workflows" / "viral-edit-research"
EXAMPLES_DIR = REPO_ROOT / "cineforge" / "skills" / "viral-edit-intelligence" / "examples"

for p in (str(REPO_ROOT), str(WORKFLOW_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from run_pipeline import REQUIRED_RUN_ARTIFACTS, run_full_pipeline
from cineforge.engine.common.models import load_json
from cineforge.engine.common.storage import VersionedStore


class TestEndToEndPipeline(unittest.TestCase):
    def test_full_pipeline_emits_all_ten_artifacts_and_passes_quality_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "run_out"
            intel_dir = tmp_path / "intelligence"

            manifest = run_full_pipeline(
                dataset_path=EXAMPLES_DIR / "sample_dataset.json",
                comments_path=EXAMPLES_DIR / "sample_comments.json",
                output_dir=out_dir,
                intelligence_root=intel_dir,
                commercial_mode=True,
            )

            self.assertTrue(
                manifest["quality_gates"]["passed"],
                msg=f"Quality gates failed: {manifest['quality_gates']['failures']}",
            )
            self.assertGreaterEqual(manifest["counts"]["creators"], 4)
            self.assertEqual(manifest["counts"]["reference_videos"], 8)
            self.assertGreaterEqual(manifest["counts"]["principles_approved"], 3)

            for artifact in REQUIRED_RUN_ARTIFACTS:
                artifact_path = out_dir / artifact
                self.assertTrue(artifact_path.exists(), msg=f"Missing required artifact: {artifact}")

            brief = load_json(out_dir / "creative_director_brief.json")
            self.assertGreaterEqual(brief["approved_principle_count"], 3)
            self.assertIn("NOT compulsory", brief["advisory_notice"])
            self.assertTrue(
                any(m["pattern_name"] == "Heavy Effect & Transition Saturation" for m in brief["known_editing_mistakes"])
            )

            store = VersionedStore(intel_dir)
            self.assertGreaterEqual(len(store.list_latest_records("editing_principles")), 3)
            self.assertGreaterEqual(len(store.list_latest_records("creators")), 4)


if __name__ == "__main__":
    unittest.main()

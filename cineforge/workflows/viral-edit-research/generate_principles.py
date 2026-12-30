"""Workflow Step 8: Generate actionable pending-validation editing principles."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.common.models import load_json, write_json
from cineforge.engine.research.principle_generation.generator import PrincipleGenerator


def run_generate_principles(
    *,
    patterns: list[dict[str, Any]],
    output_dir: str | Path,
) -> list[dict[str, Any]]:
    principles = PrincipleGenerator().generate(patterns=patterns)
    write_json(Path(output_dir) / "editing_principles.json", principles)
    return principles


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthesize candidate editing principles.")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    res = run_generate_principles(
        patterns=load_json(out / "editing_patterns.json"),
        output_dir=out,
    )
    print(f"Generated {len(res)} candidate editing principles.")


if __name__ == "__main__":
    main()

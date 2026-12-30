"""Workflow Step 5: Dual-granularity VideoRAG + PySceneDetect/FFmpeg + Audio/Visual deconstruction."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.common.models import load_json, write_json
from cineforge.engine.reference_analysis.audio_analysis.analyzer import AudioSyncAnalyzer
from cineforge.engine.reference_analysis.frame_extraction.extractor import FrameExtractor
from cineforge.engine.reference_analysis.shot_detection.detector import ShotDetector
from cineforge.engine.reference_analysis.videorag.adapter import VideoRAGAdapter
from cineforge.engine.reference_analysis.visual_analysis.analyzer import VisualEditingAnalyzer


def run_analyze_references(
    *,
    catalog: list[dict[str, Any]],
    raw_candidates: list[dict[str, Any]],
    output_dir: str | Path,
    commercial_mode: bool = True,
    encoder_name: str = "siglip-so400m-apache2",
) -> dict[str, Any]:
    out = Path(output_dir)
    raw_by_id = {str(r["video_id"]): r for r in raw_candidates}

    videorag = VideoRAGAdapter(encoder_name=encoder_name, commercial_mode=commercial_mode)
    shot_detector = ShotDetector()
    frame_extractor = FrameExtractor()
    audio_analyzer = AudioSyncAnalyzer()
    visual_analyzer = VisualEditingAnalyzer()

    video_analyses: list[dict[str, Any]] = []
    shot_analyses: list[dict[str, Any]] = []

    for video in catalog:
        vid = video["video_id"]
        raw = raw_by_id.get(vid, {})

        vrag_doc = videorag.index_video(
            video_id=vid,
            duration_seconds=float(video["duration_seconds"]),
            title=video.get("title", ""),
            description=video.get("description", ""),
            transcript=str(raw.get("transcript", "")),
            scene_notes=raw.get("scene_notes"),
        )

        local_media = video.get("local_media_path")
        if local_media and Path(local_media).exists():
            shot_doc = shot_detector.detect_from_media(
                video_id=vid,
                media_path=local_media,
                segments=vrag_doc["segments"],
            )
            wav_path = frame_extractor.extract_audio_wav(
                media_path=local_media,
                output_wav=out / "extracted_audio" / f"{vid}.wav",
            )
            frame_extractor.extract_shot_keyframes(
                media_path=local_media,
                shots=shot_doc["shots"],
                output_dir=out / "keyframes" / vid,
                max_frames=12,
            )
            if wav_path:
                audio_doc = audio_analyzer.analyze_from_wav(
                    video_id=vid,
                    wav_path=wav_path,
                    shots=shot_doc["shots"],
                )
            else:
                audio_doc = audio_analyzer.analyze_from_annotations(
                    video_id=vid,
                    audio_annotations=raw.get("audio_annotations", {}),
                    shots=shot_doc["shots"],
                )
        else:
            shot_annotations = raw.get("shot_annotations") or [
                {"start_sec": 0.0, "end_sec": float(video["duration_seconds"]), "transition_in": "opening"}
            ]
            shot_doc = shot_detector.build_from_annotations(
                video_id=vid,
                duration_seconds=float(video["duration_seconds"]),
                shot_annotations=shot_annotations,
                segments=vrag_doc["segments"],
            )
            audio_doc = audio_analyzer.analyze_from_annotations(
                video_id=vid,
                audio_annotations=raw.get("audio_annotations", {}),
                shots=shot_doc["shots"],
            )

        visual_doc = visual_analyzer.analyze(
            video_record=video,
            shot_analysis=shot_doc,
            audio_analysis=audio_doc,
            videorag_index=vrag_doc,
            editorial_notes=raw.get("editorial_notes"),
        )
        visual_doc["audio_sync"] = audio_doc
        visual_doc["videorag_summary"] = {
            "encoder_name": vrag_doc["encoder_name"],
            "segment_count": vrag_doc["segment_count"],
            "segments": vrag_doc["segments"],
        }

        shot_analyses.append(shot_doc)
        video_analyses.append(visual_doc)

    cross_links = videorag.cross_video_connections()
    write_json(out / "shot_analysis.json", shot_analyses)
    write_json(out / "video_analysis.json", video_analyses)
    write_json(out / "videorag_connections.json", cross_links)
    return {
        "video_analyses": video_analyses,
        "shot_analyses": shot_analyses,
        "cross_video_connections": cross_links,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run VideoRAG, shot detection, visual, and audio sync analysis.")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    res = run_analyze_references(
        catalog=load_json(out / "reference_video_catalog.json"),
        raw_candidates=load_json(out / "discovered_candidates.json"),
        output_dir=out,
    )
    print(f"Analyzed {len(res['video_analyses'])} reference videos.")


if __name__ == "__main__":
    main()

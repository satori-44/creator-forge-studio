"""VideoRAG contextual segmentation & cross-video retrieval adapter.

Key architectural safeguards:
1. Enforces commercial licensing compliance: blocks Meta ImageBind (non-commercial)
   whenever commercial_mode=True.
2. Produces ~30-second contextual segments with rough/fine frame timestamps and
   cross-video retrieval IDs, paired with frame-accurate shot detection elsewhere.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
import re
from typing import Any

from cineforge.engine.common.models import stable_id


NON_COMMERCIAL_ENCODERS = {"imagebind", "imagebind_huge", "meta/imagebind"}
COMMERCIAL_SAFE_ENCODERS = {
    "siglip-so400m-apache2",
    "openclip-vit-h-mit",
    "qwen2-vl-apache2",
    "local-lexical-commercial",
}


class CommercialLicenseViolationError(RuntimeError):
    """Raised when a non-commercial model is selected in commercial mode."""


@dataclass
class ContextualSegment:
    segment_id: str
    video_id: str
    segment_index: int
    start_sec: float
    end_sec: float
    rough_sample_timestamps: list[float]
    fine_sample_timestamps: list[float]
    visual_description: str
    transcript: str
    entities: list[str]
    emotional_beat: str


class VideoRAGAdapter:
    """Hierarchical contextual indexing and retrieval across reference videos."""

    def __init__(
        self,
        *,
        encoder_name: str = "siglip-so400m-apache2",
        commercial_mode: bool = True,
        segment_duration_sec: float = 30.0,
    ) -> None:
        normalized = encoder_name.strip().lower()
        if commercial_mode and normalized in NON_COMMERCIAL_ENCODERS:
            raise CommercialLicenseViolationError(
                f"Encoder {encoder_name!r} carries a non-commercial license (ImageBind CC-BY-NC) "
                "and is blocked in commercial_mode=True. Select a commercially licensed encoder "
                f"such as one of {sorted(COMMERCIAL_SAFE_ENCODERS)}."
            )
        self.encoder_name = encoder_name
        self.commercial_mode = commercial_mode
        self.segment_duration_sec = max(5.0, float(segment_duration_sec))
        self._segments_by_video: dict[str, list[ContextualSegment]] = {}
        self._entity_graph: dict[str, set[str]] = {}

    def index_video(
        self,
        *,
        video_id: str,
        duration_seconds: float,
        title: str = "",
        description: str = "",
        transcript: str = "",
        scene_notes: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Partition a reference video into ~30s contextual segments and update the graph."""
        total_duration = max(1.0, float(duration_seconds))
        num_segments = max(1, math.ceil(total_duration / self.segment_duration_sec))
        segments: list[ContextualSegment] = []

        for idx in range(num_segments):
            start = round(idx * self.segment_duration_sec, 3)
            end = round(min(total_duration, (idx + 1) * self.segment_duration_sec), 3)
            span = max(0.5, end - start)
            rough_step = max(1.0, span / 4.0)
            fine_step = max(0.5, span / 10.0)
            rough_ts = [round(start + rough_step * k, 2) for k in range(4) if start + rough_step * k < end]
            fine_ts = [round(start + fine_step * k, 2) for k in range(10) if start + fine_step * k < end]

            note = scene_notes[idx] if scene_notes and idx < len(scene_notes) else {}
            visual_desc = str(
                note.get("visual_description")
                or f"Contextual segment {idx + 1}/{num_segments} of '{title or video_id}': {description[:180]}"
            ).strip()
            seg_transcript = str(note.get("transcript") or (transcript if idx == 0 else "")).strip()
            entities = list(note.get("entities") or self._extract_entities(f"{title} {visual_desc} {seg_transcript}"))
            emotional_beat = str(note.get("emotional_beat") or self._infer_beat(idx, num_segments))

            seg_id = stable_id("seg", video_id, str(idx), str(start))
            seg = ContextualSegment(
                segment_id=seg_id,
                video_id=video_id,
                segment_index=idx,
                start_sec=start,
                end_sec=end,
                rough_sample_timestamps=rough_ts or [start],
                fine_sample_timestamps=fine_ts or [start],
                visual_description=visual_desc,
                transcript=seg_transcript,
                entities=entities,
                emotional_beat=emotional_beat,
            )
            segments.append(seg)
            for entity in entities:
                self._entity_graph.setdefault(entity.lower(), set()).add(seg_id)

        self._segments_by_video[video_id] = segments
        return {
            "video_id": video_id,
            "encoder_name": self.encoder_name,
            "commercial_mode": self.commercial_mode,
            "segment_duration_sec": self.segment_duration_sec,
            "segment_count": len(segments),
            "segments": [asdict(s) for s in segments],
        }

    def retrieve(self, query: str, *, top_k: int = 5) -> list[dict[str, Any]]:
        """Retrieve relevant contextual moments across indexed reference videos."""
        tokens = {t for t in re.findall(r"[a-z0-9_]+", query.lower()) if len(t) > 2}
        scored: list[tuple[float, ContextualSegment]] = []
        for segs in self._segments_by_video.values():
            for seg in segs:
                haystack = " ".join(
                    [seg.visual_description, seg.transcript, seg.emotional_beat, " ".join(seg.entities)]
                ).lower()
                hay_tokens = set(re.findall(r"[a-z0-9_]+", haystack))
                overlap = len(tokens & hay_tokens)
                if overlap > 0:
                    score = overlap / max(1, len(tokens))
                    scored.append((round(score, 4), seg))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [
            {"score": score, **asdict(seg)}
            for score, seg in scored[:top_k]
        ]

    def cross_video_connections(self) -> dict[str, list[str]]:
        """Return entities shared across two or more contextual segments."""
        return {
            entity: sorted(seg_ids)
            for entity, seg_ids in self._entity_graph.items()
            if len(seg_ids) >= 2
        }

    @staticmethod
    def _extract_entities(text: str) -> list[str]:
        stop = {
            "this", "that", "with", "from", "into", "over", "under", "about",
            "segment", "contextual", "edit", "video", "scene", "movie",
        }
        tokens = [t for t in re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", text) if t.lower() not in stop]
        deduped: list[str] = []
        seen: set[str] = set()
        for tok in tokens:
            low = tok.lower()
            if low not in seen:
                seen.add(low)
                deduped.append(tok)
        return deduped[:8]

    @staticmethod
    def _infer_beat(idx: int, total: int) -> str:
        if total == 1:
            return "complete_arc"
        if idx == 0:
            return "hook_and_setup"
        if idx == total - 1:
            return "climax_and_payoff"
        return "escalation_development"

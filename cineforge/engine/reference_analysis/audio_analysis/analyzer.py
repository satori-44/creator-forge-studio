"""Audio structure and visual-to-beat synchronization analysis."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any
import wave


class AudioSyncAnalyzer:
    """Analyzes BPM, beat grids, musical buildup/drop timestamps, and cut-to-beat sync."""

    def analyze_from_wav(
        self,
        *,
        video_id: str,
        wav_path: str | Path,
        shots: list[dict[str, Any]],
        beat_tolerance_sec: float = 0.12,
    ) -> dict[str, Any]:
        """Fast deterministic WAV analysis using stdlib wave + numpy (avoids slow numba JIT stalls)."""
        path = Path(wav_path)
        if not path.exists():
            raise FileNotFoundError(f"WAV file not found: {path}")

        try:
            import numpy as np  # type: ignore

            with wave.open(str(path), "rb") as wf:
                sr = wf.getframerate()
                n_channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                n_frames = wf.getnframes()
                raw = wf.readframes(n_frames)

            duration = float(n_frames / sr) if sr else 0.0
            if sampwidth == 2 and n_frames > 0:
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                if n_channels > 1:
                    samples = samples.reshape(-1, n_channels).mean(axis=1)
            else:
                samples = np.zeros(max(1, n_frames), dtype=np.float32)

            hop = max(256, int(sr * 0.05))  # 50ms analysis frames
            frame_count = max(1, len(samples) // hop)
            trimmed = samples[: frame_count * hop].reshape(frame_count, hop)
            rms = np.sqrt(np.mean(trimmed * trimmed, axis=1) + 1e-12)
            times = np.arange(frame_count, dtype=np.float32) * (hop / float(sr or 22050))

            # Estimate onsets and beat grid from positive RMS flux
            flux = np.maximum(0.0, np.diff(rms, prepend=rms[0]))
            threshold = float(np.mean(flux) + 1.2 * np.std(flux))
            peaks: list[float] = []
            for idx in range(1, len(flux) - 1):
                if flux[idx] > threshold and flux[idx] >= flux[idx - 1] and flux[idx] >= flux[idx + 1]:
                    ts = round(float(times[idx]), 3)
                    if not peaks or ts - peaks[-1] >= 0.25:
                        peaks.append(ts)

            if len(peaks) >= 2:
                intervals = [peaks[i] - peaks[i - 1] for i in range(1, len(peaks)) if 0.25 <= peaks[i] - peaks[i - 1] <= 1.2]
                median_int = float(np.median(intervals)) if intervals else 0.5
                bpm = round(60.0 / max(0.25, median_int), 2)
                beats = peaks
            else:
                bpm = 120.0
                beats = [round(t, 3) for t in np.arange(0.0, max(0.5, duration), 0.5)]

            drops = self._detect_energy_drops(rms, times)
            return self._compute_sync(
                video_id=video_id,
                backend="numpy_wav_rms",
                bpm=bpm,
                beats=beats,
                drops=drops,
                shots=shots,
                duration_sec=duration,
                tolerance=beat_tolerance_sec,
            )
        except Exception:
            # Pure stdlib wave duration fallback
            duration = 0.0
            try:
                with wave.open(str(path), "rb") as wf:
                    duration = float(wf.getnframes() / max(1, wf.getframerate()))
            except Exception:
                pass
            bpm = 120.0
            beats = [round(i * 0.5, 3) for i in range(max(1, int(math.ceil(duration / 0.5))))]
            return self._compute_sync(
                video_id=video_id,
                backend="stdlib_wav_fallback",
                bpm=bpm,
                beats=beats,
                drops=[],
                shots=shots,
                duration_sec=duration,
                tolerance=beat_tolerance_sec,
            )

    def analyze_from_annotations(
        self,
        *,
        video_id: str,
        audio_annotations: dict[str, Any],
        shots: list[dict[str, Any]],
        beat_tolerance_sec: float = 0.12,
    ) -> dict[str, Any]:
        bpm = float(audio_annotations.get("bpm") or 120.0)
        beats = [round(float(b), 3) for b in audio_annotations.get("beat_timestamps", [])]
        drops = [round(float(d), 3) for d in audio_annotations.get("drop_timestamps", [])]
        duration = max((float(s["end_sec"]) for s in shots), default=0.0)
        if not beats and bpm > 0 and duration > 0:
            interval = 60.0 / bpm
            t = 0.0
            while t <= duration:
                beats.append(round(t, 3))
                t += interval
        return self._compute_sync(
            video_id=video_id,
            backend="structured_audio_annotation",
            bpm=round(bpm, 2),
            beats=beats,
            drops=drops,
            shots=shots,
            duration_sec=duration,
            tolerance=beat_tolerance_sec,
        )

    @staticmethod
    def _detect_energy_drops(rms: Any, times: Any) -> list[float]:
        if len(rms) < 12:
            return []
        drops: list[float] = []
        window = 8
        for idx in range(window, len(rms) - 2):
            prev_mean = float(sum(rms[idx - window : idx]) / window)
            curr = float(rms[idx])
            if prev_mean > 0 and curr > prev_mean * 1.65 and curr > float(max(rms)) * 0.55:
                ts = round(float(times[idx]), 3)
                if not drops or ts - drops[-1] >= 2.5:
                    drops.append(ts)
        return drops[:4]

    @staticmethod
    def _compute_sync(
        *,
        video_id: str,
        backend: str,
        bpm: float,
        beats: list[float],
        drops: list[float],
        shots: list[dict[str, Any]],
        duration_sec: float,
        tolerance: float,
    ) -> dict[str, Any]:
        cut_times = [float(s["start_sec"]) for s in shots[1:]]
        aligned_cuts = 0
        for cut in cut_times:
            if any(abs(cut - b) <= tolerance for b in beats):
                aligned_cuts += 1
        beat_sync_ratio = round(aligned_cuts / len(cut_times), 4) if cut_times else 0.0

        drop_anticipation_observed = False
        drop_alignment_details: list[dict[str, Any]] = []
        for drop_ts in drops:
            preceding = [s for s in shots if float(s["start_sec"]) < drop_ts <= float(s["end_sec"]) + tolerance]
            following = [s for s in shots if drop_ts - tolerance <= float(s["start_sec"]) <= drop_ts + 0.35]
            pre_dur = float(preceding[-1]["duration_sec"]) if preceding else 0.0
            post_dur = float(following[0]["duration_sec"]) if following else 0.0
            # Anticipation hold: a deliberately longer hold (>= 1.2s) landing ON the drop
            # followed by a tighter post-drop shot (<= 75% of pre-drop duration).
            cut_on_drop = bool(following)
            has_hold = cut_on_drop and pre_dur >= 1.2 and 0.0 < post_dur <= pre_dur * 0.75
            if has_hold:
                drop_anticipation_observed = True
            drop_alignment_details.append(
                {
                    "drop_timestamp_sec": drop_ts,
                    "preceding_shot_duration_sec": round(pre_dur, 3),
                    "post_drop_shot_duration_sec": round(post_dur, 3),
                    "cut_aligned_to_drop": bool(following),
                    "anticipation_hold_detected": has_hold,
                }
            )

        sync_score = round(
            min(100.0, (beat_sync_ratio * 75.0) + (25.0 if any(d["cut_aligned_to_drop"] for d in drop_alignment_details) else 0.0)),
            2,
        )
        return {
            "video_id": video_id,
            "audio_backend": backend,
            "bpm": bpm,
            "duration_seconds": round(duration_sec, 3),
            "beat_count": len(beats),
            "beat_timestamps": beats[:120],
            "drop_timestamps": drops,
            "cut_count": len(cut_times),
            "beat_aligned_cut_count": aligned_cuts,
            "beat_sync_ratio": beat_sync_ratio,
            "musical_sync_score": sync_score,
            "drop_anticipation_observed": drop_anticipation_observed,
            "drop_alignment_details": drop_alignment_details,
        }

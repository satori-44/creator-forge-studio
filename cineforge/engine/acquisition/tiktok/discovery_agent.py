"""CINEFORGE TikTok Reference Discovery & Acquisition Agent Engine.

Implements the complete 12-section specification:
- Multi-family discovery (5 categories A-E + adaptive gap-filling queries)
- Deduplication by platform video ID and canonical URL
- Strict separation of verified facts vs estimates/analysis (zero fabrication)
- 6 comparative performance tiers + video-age & reach-aware scoring
- Paced read-only API Anything metadata retrieval + policy-gated yt-dlp acquisition
- Prioritized FFmpeg / PySceneDetect / VideoRAG analysis handoff
- Permanent reference library under cineforge/intelligence/tiktok_research/
- All 11 session deliverables in structured JSON and Markdown
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlparse

from cineforge.engine.acquisition.api_anything.adapter import (
    APIAnythingAdapter,
    APIAnythingCLIError,
    TIKTOK_VIDEO_URL_RE,
    run_api_anything_cli,
)
from cineforge.engine.acquisition.permissions.policy import PermissionPolicy
from cineforge.engine.acquisition.provenance.ledger import ProvenanceLedger
from cineforge.engine.acquisition.ytdlp.acquirer import YtDlpAcquirer
from cineforge.engine.common.models import load_json, stable_id, utc_now_iso, write_json
from cineforge.engine.common.schema_validator import validate_against_schema
from cineforge.engine.reference_analysis.audio_analysis.analyzer import AudioSyncAnalyzer
from cineforge.engine.reference_analysis.frame_extraction.extractor import FrameExtractor
from cineforge.engine.reference_analysis.shot_detection.detector import ShotDetector
from cineforge.engine.reference_analysis.videorag.adapter import VideoRAGAdapter
from cineforge.engine.research.comments.intelligence import AudienceCommentAnalyzer
from cineforge.engine.research.video_ranking.ranker import DEFAULT_EDIT_WEIGHTS


REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_LIBRARY_ROOT = REPO_ROOT / "cineforge" / "intelligence" / "tiktok_research"
DEFAULT_QUERY_FAMILIES_PATH = (
    REPO_ROOT / "cineforge" / "agents" / "tiktok-discovery-acquisition-agent" / "query_families.json"
)

ALL_PERFORMANCE_TIERS: tuple[str, ...] = (
    "exceptional",
    "above_average",
    "average",
    "weak",
    "modest_reach_high_craft",
    "popular_simple_editing",
)

EDITING_TAG_HINTS: dict[str, tuple[str, ...]] = {
    "velocity_and_speed_ramp": ("velocity", "speedramp", "twixtor", "slowmo", "slowmotion"),
    "beat_sync": ("beatsync", "sync", "phonk", "hardtekk", "bass"),
    "transitions_and_match_cuts": ("transition", "matchcut", "masking", "smooth"),
    "color_and_cinematography": ("colorgrading", "4k", "cinematography", "aesthetic", "cinema"),
    "musical_montage": ("musical", "broadway", "orchestral", "soundtrack", "score"),
}

STORYTELLING_TAG_HINTS: dict[str, tuple[str, ...]] = {
    "character_arc": ("character", "villain", "hero", "antihero", "redemption", "revenge", "downfall"),
    "emotional_payoff": ("emotional", "sad", "tragic", "friendship", "nostalgia", "love"),
    "epic_trailer_montage": ("trailer", "epic", "battle", "doomsday", "avengers", "cinema"),
    "character_duality": ("batman", "007", "jamesbond", "transformation", "duality"),
}


def canonicalize_tiktok_url(url: str) -> tuple[str, str, str] | None:
    """Extract (canonical_url, username, platform_video_id) from direct or DuckDuckGo redirect URLs."""
    raw = url.strip()
    if "duckduckgo.com/l/?" in raw:
        parsed = urlparse(raw)
        uddg = parse_qs(parsed.query).get("uddg", [])
        if uddg:
            raw = unquote(uddg[0])

    match = TIKTOK_VIDEO_URL_RE.search(raw)
    if not match:
        return None
    username = match.group(1).lstrip("@").strip()
    video_id = match.group(2).strip()
    if not username or not video_id.isdigit():
        return None
    canonical = f"https://www.tiktok.com/@{username}/video/{video_id}"
    return canonical, username, video_id


def _epoch_to_iso(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, str) and "T" in value and value.endswith("Z"):
        return value
    try:
        ts = int(str(value).strip())
        if ts > 0:
            return datetime.fromtimestamp(ts, tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except (ValueError, OSError):
        return None
    return None


def _compute_age_days(published_at: str | None, collected_at: str) -> float | None:
    if not published_at:
        return None
    try:
        pub = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        col = datetime.fromisoformat(collected_at.replace("Z", "+00:00"))
        delta = (col - pub).total_seconds() / 86400.0
        return round(max(0.0, delta), 2)
    except ValueError:
        return None


def _infer_category(text: str, hashtags: list[str], mapping: dict[str, tuple[str, ...]], default: str) -> str:
    hay = (text + " " + " ".join(hashtags)).lower()
    for cat, keywords in mapping.items():
        if any(k in hay for k in keywords):
            return cat
    return default


def _extract_movie_hint(caption: str, hashtags: list[str]) -> str | None:
    known_patterns = (
        ("The Greatest Showman", ("thegreatestshowman", "greatest showman")),
        ("Harry Potter", ("harrypotter", "harry potter")),
        ("The Batman", ("batman", "robertpattinson")),
        ("James Bond / 007", ("007", "jamesbond", "james bond")),
        ("Avengers: Doomsday", ("doomsday", "avengers")),
        ("Dune", ("dune", "atreides")),
        ("Blade Runner 2049", ("bladerunner", "blade runner")),
        ("Oppenheimer", ("oppenheimer",)),
        ("Interstellar", ("interstellar",)),
        ("Top Gun: Maverick", ("topgun", "maverick")),
    )
    hay = (caption + " " + " ".join(hashtags)).lower()
    for title, keys in known_patterns:
        if any(k in hay for k in keys):
            return title
    return None


class TikTokResearchLibrary:
    """Permanent structured library under cineforge/intelligence/tiktok_research/."""

    SUBDIRS = (
        "creators",
        "videos",
        "metadata",
        "comments",
        "thumbnails",
        "downloads",
        "manifests",
        "reports",
    )

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root is not None else DEFAULT_LIBRARY_ROOT
        for sub in self.SUBDIRS:
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self.dedup_index_path = self.root / "manifests" / "dedup_index.json"
        self.query_history_path = self.root / "manifests" / "query_history.jsonl"
        self.manifest_ledger_path = self.root / "manifests" / "acquisition_manifest.jsonl"

    def _load_dedup_index(self) -> dict[str, Any]:
        if self.dedup_index_path.exists():
            return load_json(self.dedup_index_path)
        return {"by_platform_video_id": {}, "by_canonical_url": {}}

    def _save_dedup_index(self, idx: dict[str, Any]) -> None:
        write_json(self.dedup_index_path, idx)

    def find_existing_reference_id(self, *, platform_video_id: str, canonical_url: str) -> str | None:
        idx = self._load_dedup_index()
        return idx["by_platform_video_id"].get(platform_video_id) or idx["by_canonical_url"].get(canonical_url)

    def register_video(self, record: dict[str, Any], *, raw_metadata: dict[str, Any] | None = None) -> Path:
        validate_against_schema(record, "tiktok-reference-video", raise_on_error=True)
        ref_id = record["reference_id"]
        path = self.root / "videos" / f"{ref_id}.reference_video.json"
        write_json(path, record)

        if raw_metadata is not None:
            write_json(self.root / "metadata" / f"{ref_id}.raw_metadata.json", raw_metadata)

        idx = self._load_dedup_index()
        if record.get("platform_video_id"):
            idx["by_platform_video_id"][record["platform_video_id"]] = ref_id
        idx["by_canonical_url"][record["video_url"]] = ref_id
        self._save_dedup_index(idx)
        return path

    def upsert_creator(self, record: dict[str, Any]) -> Path:
        validate_against_schema(record, "tiktok-creator-profile", raise_on_error=True)
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", record["username"].lower())
        path = self.root / "creators" / f"{safe_name}.creator_profile.json"
        if path.exists():
            existing = load_json(path)
            merged_refs = sorted(set(existing.get("reference_video_ids", [])) | set(record.get("reference_video_ids", [])))
            merged_niches = sorted(set(existing.get("editing_niches", [])) | set(record.get("editing_niches", [])))
            merged_tech = sorted(set(existing.get("recurring_techniques", [])) | set(record.get("recurring_techniques", [])))
            record["reference_video_ids"] = merged_refs
            record["editing_niches"] = merged_niches
            record["recurring_techniques"] = merged_tech
        write_json(path, record)
        return path

    def record_manifest_entry(self, entry: dict[str, Any]) -> None:
        validate_against_schema(entry, "tiktok-acquisition-manifest", raise_on_error=True)
        with self.manifest_ledger_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def record_query(self, *, category: str, query: str, found_count: int) -> None:
        row = {
            "searched_at": utc_now_iso(),
            "category": category,
            "query": query,
            "found_count": found_count,
        }
        with self.query_history_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def list_videos(self) -> list[dict[str, Any]]:
        return [load_json(p) for p in sorted((self.root / "videos").glob("*.reference_video.json"))]

    def list_creators(self) -> list[dict[str, Any]]:
        return [load_json(p) for p in sorted((self.root / "creators").glob("*.creator_profile.json"))]

    def list_searched_queries(self) -> set[str]:
        if not self.query_history_path.exists():
            return set()
        seen: set[str] = set()
        with self.query_history_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    seen.add(str(json.loads(line).get("query", "")).lower())
        return seen


class TikTokDiscoveryAcquisitionAgent:
    """Autonomous TikTok Reference Discovery & Acquisition Agent."""

    def __init__(
        self,
        *,
        library: TikTokResearchLibrary | None = None,
        api_anything: APIAnythingAdapter | None = None,
        policy: PermissionPolicy | None = None,
        query_families_path: str | Path | None = None,
        link_search_fn: Callable[[str], list[dict[str, Any]]] | None = None,
        weights: dict[str, float] | None = None,
        retry_backoff_seconds: float = 3.0,
    ) -> None:
        self.library = library or TikTokResearchLibrary()
        self.api_anything = api_anything or APIAnythingAdapter.with_live_cli(min_interval_seconds=2.5)
        self.policy = policy or PermissionPolicy()
        self.ledger = ProvenanceLedger(self.library.root / "manifests" / "provenance_ledger.jsonl")
        self.acquirer = YtDlpAcquirer(
            reference_dir=self.library.root / "downloads",
            policy=self.policy,
            ledger=self.ledger,
        )
        self.query_families = load_json(query_families_path or DEFAULT_QUERY_FAMILIES_PATH)
        self.link_search_fn = link_search_fn or self._default_duckduckgo_tiktok_search
        self.weights = dict(weights or DEFAULT_EDIT_WEIGHTS)
        self.retry_backoff_seconds = max(0.0, retry_backoff_seconds)
        self.comment_analyzer = AudienceCommentAnalyzer()

    @staticmethod
    def _default_duckduckgo_tiktok_search(query: str) -> list[dict[str, Any]]:
        raw = run_api_anything_cli("duckduckgo", "search", {"q": query}, timeout_seconds=35)
        return list(raw.get("data") or [])

    def discover_urls_for_query(self, *, category: str, query: str, limit: int = 8) -> list[dict[str, str]]:
        """Run public read-only link discovery for TikTok video URLs."""
        search_q = query if "site:tiktok.com" in query.lower() else f"site:tiktok.com/@ {query}"
        found: list[dict[str, str]] = []
        seen_ids: set[str] = set()
        try:
            results = self.link_search_fn(search_q)
        except Exception:
            results = []

        for item in results:
            parsed = canonicalize_tiktok_url(str(item.get("url", "")))
            if not parsed:
                continue
            canonical_url, username, video_id = parsed
            if video_id in seen_ids:
                continue
            seen_ids.add(video_id)
            found.append(
                {
                    "video_url": canonical_url,
                    "username": username,
                    "platform_video_id": video_id,
                    "category": category,
                    "query": query,
                    "search_snippet": str(item.get("snippet", "")),
                    "search_title": str(item.get("title", "")),
                }
            )
            if len(found) >= limit:
                break

        self.library.record_query(category=category, query=query, found_count=len(found))
        return found

    def _call_with_polite_retry(self, fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        try:
            return fn()
        except APIAnythingCLIError:
            if self.retry_backoff_seconds > 0:
                time.sleep(self.retry_backoff_seconds)
            return fn()

    def score_and_classify_video(
        self,
        *,
        metrics: dict[str, Any],
        follower_count: int | None,
        creative_estimates: dict[str, float] | None = None,
    ) -> tuple[float | None, str]:
        """Compute preliminary research score (0-100) and assign one of the 6 comparison tiers."""
        views = metrics.get("views")
        likes = metrics.get("likes")
        shares = metrics.get("shares")
        comments = metrics.get("comments")
        saves = metrics.get("saves")

        if views is None or views <= 0:
            return None, "unclassified"

        eng_rate = ((likes or 0) + (shares or 0) + (comments or 0) + (saves or 0)) / views
        share_rate = (shares or 0) / views
        comment_rate = (comments or 0) / views
        metrics["relative_engagement_rate"] = round(eng_rate, 5)
        metrics["share_rate"] = round(share_rate, 5)
        metrics["comment_rate"] = round(comment_rate, 5)
        metrics["views_to_followers_ratio"] = (
            round(views / follower_count, 3) if follower_count and follower_count > 0 else None
        )

        eng_s = min(100.0, (eng_rate / 0.22) * 100.0)
        share_s = min(100.0, (share_rate / 0.03) * 100.0)
        comm_s = min(100.0, (comment_rate / 0.01) * 100.0)

        # Creative/story/sync scores remain neutral (50) until video analysis runs unless explicitly evaluated.
        est = creative_estimates or {}
        edit_q = float(est.get("editing_quality", 50.0))
        story_q = float(est.get("storytelling_quality", 50.0))
        sync_q = float(est.get("musical_synchronization", 50.0))

        score = round(
            eng_s * self.weights.get("engagement_relative_to_reach", 0.20)
            + share_s * self.weights.get("share_performance", 0.20)
            + comm_s * self.weights.get("comment_engagement", 0.15)
            + edit_q * self.weights.get("creative_editing_quality", 0.20)
            + story_q * self.weights.get("storytelling_quality", 0.15)
            + sync_q * self.weights.get("musical_synchronization", 0.10),
            2,
        )

        # Assign one of the 6 required comparison performance categories.
        if edit_q >= 78.0 and views < 50000:
            tier = "modest_reach_high_craft"
        elif views >= 500000 and edit_q <= 45.0:
            tier = "popular_simple_editing"
        elif score >= 70.0 or (eng_rate >= 0.18 and share_rate >= 0.015):
            tier = "exceptional"
        elif score >= 55.0 or eng_rate >= 0.12:
            tier = "above_average"
        elif score >= 40.0 or eng_rate >= 0.06:
            tier = "average"
        else:
            tier = "weak"

        return score, tier

    def handoff_video_for_analysis(
        self,
        *,
        reference_record: dict[str, Any],
        min_priority_score: float = 45.0,
        commercial_mode: bool = True,
    ) -> dict[str, Any]:
        """Section 8: Verify readable file -> FFmpeg info/thumb/contact sheet -> PySceneDetect -> VideoRAG."""
        ref_id = reference_record["reference_id"]
        score = reference_record.get("preliminary_score")
        local_path = reference_record.get("local_file_path")

        if score is not None and score < min_priority_score:
            reference_record["analysis_status"] = "skipped_low_priority"
            return {"reference_id": ref_id, "status": "skipped_low_priority"}

        if not local_path:
            reference_record["analysis_status"] = "awaiting_media"
            return {"reference_id": ref_id, "status": "awaiting_media"}

        media = Path(local_path)
        if not media.is_absolute():
            media = (REPO_ROOT / media).resolve()
        if not media.exists():
            reference_record["analysis_status"] = "awaiting_media"
            return {"reference_id": ref_id, "status": "awaiting_media"}
        if media.stat().st_size <= 0:
            reference_record["analysis_status"] = "failed"
            return {"reference_id": ref_id, "status": "failed", "error": "Empty media file"}

        detector = ShotDetector()
        extractor = FrameExtractor()
        vrag = VideoRAGAdapter(encoder_name="siglip-so400m-apache2", commercial_mode=commercial_mode)

        stream_info = detector.probe_video_stream(media)
        duration = float(stream_info.get("duration_sec") or reference_record.get("duration") or 10.0)
        vrag_doc = vrag.index_video(
            video_id=ref_id,
            duration_seconds=duration,
            title=str(reference_record.get("caption") or ref_id),
            description=str(reference_record.get("caption") or ""),
        )
        shot_doc = detector.detect_from_media(
            video_id=ref_id,
            media_path=media,
            segments=vrag_doc["segments"],
        )

        thumbs_dir = self.library.root / "thumbnails"
        keyframes = extractor.extract_shot_keyframes(
            media_path=media,
            shots=shot_doc["shots"][:1],
            output_dir=thumbs_dir,
            max_frames=1,
        )
        contact_sheet = extractor.build_contact_sheet(
            media_path=media,
            output_path=thumbs_dir / f"{ref_id}_contact_sheet.jpg",
            columns=3,
            rows=2,
            interval_sec=max(0.5, duration / 6.0),
        )
        wav = extractor.extract_audio_wav(
            media_path=media,
            output_wav=self.library.root / "metadata" / f"{ref_id}.wav",
        )
        audio_doc = (
            AudioSyncAnalyzer().analyze_from_wav(video_id=ref_id, wav_path=wav, shots=shot_doc["shots"])
            if wav
            else None
        )

        handoff_doc = {
            "reference_id": ref_id,
            "analyzed_at": utc_now_iso(),
            "stream_info": stream_info,
            "thumbnail_path": keyframes[0] if keyframes else None,
            "contact_sheet_path": contact_sheet,
            "shot_analysis": shot_doc,
            "audio_analysis": audio_doc,
            "videorag_index": vrag_doc,
        }
        write_json(self.library.root / "metadata" / f"{ref_id}.analysis_handoff.json", handoff_doc)
        reference_record["analysis_status"] = "completed"
        return handoff_doc

    def identify_coverage_gaps(self) -> tuple[list[str], list[str]]:
        """Section 9 & 11: Detect missing genres, tiers, and suggest new search queries."""
        all_videos = self.library.list_videos()
        searched = self.library.list_searched_queries()

        gaps: list[str] = []
        suggestions: list[str] = []

        tier_counts = Counter(v.get("performance_tier", "unclassified") for v in all_videos)
        for tier in ALL_PERFORMANCE_TIERS:
            if tier_counts[tier] == 0:
                gaps.append(f"Missing performance comparison tier: {tier}")

        covered_editing = {v.get("editing_category") for v in all_videos}
        for cat_key, cat_def in self.query_families.get("categories", {}).items():
            unsearched = [q for q in cat_def["queries"] if q.lower() not in searched]
            if unsearched:
                gaps.append(f"Unsearched queries in {cat_def['label']} ({len(unsearched)} remaining)")
                suggestions.append(unsearched[0])

        # Adaptive combinations based on discovered hashtags/movies
        discovered_movies = [v["source_movie"] for v in all_videos if v.get("source_movie")]
        if discovered_movies:
            top_movie = Counter(discovered_movies).most_common(1)[0][0]
            adaptive = f"{top_movie} beat sync storytelling edit"
            if adaptive.lower() not in searched:
                suggestions.append(adaptive)

        if "velocity_and_speed_ramp" not in covered_editing:
            suggestions.append("Velocity speed ramp cinematic movie edit")
        if "beat_sync" not in covered_editing:
            suggestions.append("Phonk beat sync villain movie edit")

        # Deduplicate suggestions preserving order
        unique_suggestions: list[str] = []
        for s in suggestions:
            if s not in unique_suggestions:
                unique_suggestions.append(s)

        return gaps[:10], unique_suggestions[:8]

    def run_session(
        self,
        *,
        seed_usernames: list[str] | None = None,
        seed_video_urls: list[str] | None = None,
        queries: list[tuple[str, str]] | None = None,
        supplied_media_map: dict[str, str | Path] | None = None,
        comments_by_url: dict[str, list[dict[str, Any]]] | None = None,
        max_videos_per_session: int = 8,
        attempt_authorized_download: bool = False,
    ) -> dict[str, Any]:
        """Execute a complete TikTok discovery, metadata, QC, manifest, handoff, and reporting session."""
        started_at = utc_now_iso()
        session_id = stable_id("ttsess", started_at, str(seed_usernames or queries or "run"))

        newly_discovered_videos: list[dict[str, Any]] = []
        newly_discovered_creators: list[dict[str, Any]] = []
        manifest_entries: list[dict[str, Any]] = []
        audience_insights: list[dict[str, Any]] = []
        acquired_media: list[dict[str, Any]] = []
        failed_or_restricted: list[dict[str, Any]] = []

        creators_cache: dict[str, dict[str, Any]] = {}
        existing_creators = {c["username"].lower() for c in self.library.list_creators()}

        # Step 1: Collect candidate video links from seed URLs, seed usernames, and query families.
        candidate_items: list[dict[str, str]] = []
        seen_candidate_ids: set[str] = set()

        for url in seed_video_urls or []:
            parsed = canonicalize_tiktok_url(url)
            if parsed and parsed[2] not in seen_candidate_ids:
                seen_candidate_ids.add(parsed[2])
                candidate_items.append(
                    {
                        "video_url": parsed[0],
                        "username": parsed[1],
                        "platform_video_id": parsed[2],
                        "category": "cinematic_movie_edits",
                        "query": "seed_video_url",
                        "search_snippet": "",
                        "search_title": "",
                    }
                )

        for handle in seed_usernames or []:
            clean = handle.lstrip("@").strip()
            if not clean:
                continue
            for hit in self.discover_urls_for_query(
                category="creator_portfolio_discovery",
                query=f"site:tiktok.com/@{clean}/video",
                limit=max_videos_per_session,
            ):
                if hit["platform_video_id"] not in seen_candidate_ids:
                    seen_candidate_ids.add(hit["platform_video_id"])
                    candidate_items.append(hit)

        for cat_key, q in queries or []:
            for hit in self.discover_urls_for_query(category=cat_key, query=q, limit=4):
                if hit["platform_video_id"] not in seen_candidate_ids:
                    seen_candidate_ids.add(hit["platform_video_id"])
                    candidate_items.append(hit)

        # Fetch profiles for seed usernames first.
        handles_to_fetch = {h.lstrip("@").strip().lower() for h in (seed_usernames or []) if h.strip()}
        for item in candidate_items[:max_videos_per_session]:
            handles_to_fetch.add(item["username"].lower())

        for handle in sorted(handles_to_fetch):
            try:
                prof = self._call_with_polite_retry(lambda h=handle: self.api_anything.get_public_profile(h))
                if prof.get("status") == "unavailable":
                    raise APIAnythingCLIError(prof.get("note", "api-anything profile unavailable"))
                missing = [k for k in ("display_name", "bio", "follower_count") if prof.get(k) in (None, "")]
                creator_rec = {
                    "creator_id": str(prof["creator_id"]),
                    "username": str(prof["username"]),
                    "display_name": prof.get("display_name"),
                    "bio": prof.get("bio"),
                    "profile_url": str(prof["profile_url"]),
                    "follower_count": prof.get("follower_count"),
                    "published_video_count": prof.get("video_count"),
                    "total_likes": prof.get("total_likes"),
                    "editing_niches": [],
                    "recurring_techniques": [],
                    "distinctive_style": None,
                    "storytelling_characteristics": None,
                    "music_preferences": [],
                    "typical_audience_reactions": [],
                    "reference_video_ids": [],
                    "consistency_score": None,
                    "research_notes": "Discovered via read-only api-anything public profile lookup.",
                    "missing_fields": missing,
                    "observed_at": utc_now_iso(),
                    "source_provider": str(prof.get("source_provider") or "api_anything_tiktok"),
                }
                self.library.upsert_creator(creator_rec)
                creators_cache[handle] = creator_rec
                if handle not in existing_creators:
                    newly_discovered_creators.append(creator_rec)
                    existing_creators.add(handle)
            except Exception as exc:
                failed_or_restricted.append(
                    {
                        "target": f"https://www.tiktok.com/@{handle}",
                        "type": "creator_profile",
                        "error": str(exc),
                    }
                )

        # Step 2: Fetch individual video metadata, deduplicate, score, check permissions, and register.
        supplied_map = supplied_media_map or {}
        comments_map = comments_by_url or {}

        for item in candidate_items[:max_videos_per_session]:
            canonical_url = item["video_url"]
            plat_vid = item["platform_video_id"]
            username = item["username"]
            now = utc_now_iso()

            existing_ref = self.library.find_existing_reference_id(
                platform_video_id=plat_vid,
                canonical_url=canonical_url,
            )
            if existing_ref is not None:
                entry = {
                    "reference_id": existing_ref,
                    "source_url": canonical_url,
                    "acquisition_method": "api_anything",
                    "authorization_status": "metadata_only",
                    "download_status": "duplicate_skipped",
                    "file_location": None,
                    "media_sha256": None,
                    "error_details": "Already catalogued in deduplication index.",
                    "timestamp": now,
                }
                self.library.record_manifest_entry(entry)
                manifest_entries.append(entry)
                continue

            ref_id = stable_id("ttref", plat_vid)
            raw_video_meta: dict[str, Any] | None = None
            fetch_error: str | None = None

            try:
                raw_video_meta = self._call_with_polite_retry(
                    lambda u=canonical_url: self.api_anything.get_video_info(u)
                )
                if raw_video_meta.get("status") == "unavailable":
                    raise APIAnythingCLIError(raw_video_meta.get("note", "unavailable"))
            except Exception as exc:
                fetch_error = str(exc)

            if raw_video_meta is None:
                entry = {
                    "reference_id": ref_id,
                    "source_url": canonical_url,
                    "acquisition_method": "api_anything",
                    "authorization_status": "metadata_only",
                    "download_status": "failed",
                    "file_location": None,
                    "media_sha256": None,
                    "error_details": fetch_error,
                    "timestamp": now,
                }
                self.library.record_manifest_entry(entry)
                manifest_entries.append(entry)
                failed_or_restricted.append(entry)
                continue

            raw_block = raw_video_meta.get("raw") or {}
            author_handle = str(raw_video_meta.get("username") or username)
            creator_rec = creators_cache.get(author_handle.lower())
            creator_id = creator_rec["creator_id"] if creator_rec else str(raw_video_meta.get("creator_id") or author_handle)
            follower_count = creator_rec.get("follower_count") if creator_rec else None

            caption = raw_video_meta.get("description") or raw_video_meta.get("title") or None
            hashtags = list(raw_video_meta.get("hashtags") or [])
            published_at = _epoch_to_iso(raw_block.get("createTime") or raw_video_meta.get("published_at"))
            duration = raw_video_meta.get("duration_seconds")
            soundtrack = raw_video_meta.get("music_title") or None
            source_movie = _extract_movie_hint(str(caption or ""), hashtags)

            raw_metrics = raw_video_meta.get("metrics") or {}
            metrics_snapshot = {
                "collected_at": now,
                "video_age_days": _compute_age_days(published_at, now),
                "views": raw_metrics.get("views"),
                "likes": raw_metrics.get("likes"),
                "comments": raw_metrics.get("comments"),
                "shares": raw_metrics.get("shares"),
                "saves": raw_metrics.get("saves"),
                "relative_engagement_rate": None,
                "share_rate": None,
                "comment_rate": None,
                "views_to_followers_ratio": None,
            }

            score, tier = self.score_and_classify_video(
                metrics=metrics_snapshot,
                follower_count=follower_count,
            )

            editing_cat = _infer_category(str(caption or ""), hashtags, EDITING_TAG_HINTS, "cinematic_movie_edits")
            story_cat = _infer_category(str(caption or ""), hashtags, STORYTELLING_TAG_HINTS, "general_cinematic_narrative")

            missing_fields = [
                field_name
                for field_name, val in (
                    ("source_movie", source_movie),
                    ("soundtrack", soundtrack),
                    ("published_at", published_at),
                    ("duration", duration),
                    ("follower_count", follower_count),
                )
                if val is None
            ]

            # Permission & optional authorized acquisition
            supplied_file = supplied_map.get(canonical_url) or supplied_map.get(plat_vid)
            acq_res = self.acquirer.acquire(
                video_id=ref_id,
                source_url=canonical_url,
                source_provider=str(raw_video_meta.get("source_provider") or "api_anything_tiktok"),
                supplied_local_path=supplied_file,
                dry_run=not attempt_authorized_download,
            )

            if acq_res.status in {"acquired", "supplied_local"}:
                acq_status = "acquired"
                dl_status = "downloaded"
                acquired_media.append(
                    {
                        "reference_id": ref_id,
                        "source_url": canonical_url,
                        "local_file_path": acq_res.local_media_path,
                        "media_sha256": acq_res.media_sha256,
                    }
                )
            elif acq_res.status == "denied":
                acq_status = "restricted"
                dl_status = "skipped_not_authorized"
            elif acq_res.status == "failed":
                acq_status = "failed"
                dl_status = "failed"
            else:
                acq_status = "metadata_only"
                dl_status = "metadata_only"

            ref_record = {
                "reference_id": ref_id,
                "platform_video_id": plat_vid,
                "platform": "tiktok",
                "video_url": canonical_url,
                "creator_id": creator_id,
                "creator_username": author_handle,
                "caption": caption,
                "hashtags": hashtags,
                "source_movie": source_movie,
                "soundtrack": soundtrack,
                "duration": float(duration) if duration is not None else None,
                "published_at": published_at,
                "discovered_at": now,
                "metrics_snapshot": metrics_snapshot,
                "editing_category": editing_cat,
                "storytelling_category": story_cat,
                "performance_tier": tier,
                "preliminary_score": score,
                "acquisition_status": acq_status,
                "download_permission_status": acq_res.decision.permission_status,
                "local_file_path": acq_res.local_media_path,
                "media_sha256": acq_res.media_sha256,
                "analysis_status": "queued" if acq_res.local_media_path else "awaiting_media",
                "missing_fields": missing_fields,
                "verified_facts": {
                    "platform_video_id": plat_vid,
                    "author": author_handle,
                    "metrics_collected_at": now,
                    "raw_counts": raw_metrics,
                },
                "estimates_and_analysis": {
                    "preliminary_score": score,
                    "performance_tier": tier,
                    "inferred_editing_category": editing_cat,
                    "inferred_storytelling_category": story_cat,
                    "inferred_source_movie": source_movie,
                },
                "source_provider": str(raw_video_meta.get("source_provider") or "api_anything_tiktok"),
            }

            # Optional authorized analysis handoff if local media acquired
            if acq_res.local_media_path:
                self.handoff_video_for_analysis(reference_record=ref_record)

            self.library.register_video(ref_record, raw_metadata=raw_video_meta)
            newly_discovered_videos.append(ref_record)

            # Link video back to creator profile
            if creator_rec is not None:
                creator_rec["reference_video_ids"] = sorted(set(creator_rec["reference_video_ids"]) | {ref_id})
                creator_rec["editing_niches"] = sorted(set(creator_rec["editing_niches"]) | {editing_cat})
                if soundtrack:
                    creator_rec["music_preferences"] = sorted(set(creator_rec["music_preferences"]) | {soundtrack})
                self.library.upsert_creator(creator_rec)

            # Optional permitted comments analysis
            video_comments = comments_map.get(canonical_url) or comments_map.get(plat_vid)
            if video_comments:
                aud_report = self.comment_analyzer.analyze_video_comments(
                    video_id=ref_id,
                    comments=video_comments,
                    source_provider="authorized_comment_export",
                )
                write_json(self.library.root / "comments" / f"{ref_id}.comments.json", aud_report)
                audience_insights.append(aud_report)

            manifest_entry = {
                "reference_id": ref_id,
                "source_url": canonical_url,
                "acquisition_method": "supplied_local_file" if supplied_file else ("yt_dlp" if acq_status == "acquired" else "api_anything"),
                "authorization_status": acq_res.decision.permission_status,
                "download_status": dl_status,
                "file_location": acq_res.local_media_path,
                "media_sha256": acq_res.media_sha256,
                "error_details": None if acq_status in {"acquired", "metadata_only"} else acq_res.note,
                "timestamp": now,
            }
            self.library.record_manifest_entry(manifest_entry)
            manifest_entries.append(manifest_entry)
            if acq_status in {"restricted", "failed"}:
                failed_or_restricted.append(manifest_entry)

        # Save session acquisition_manifest.json
        write_json(
            self.library.root / "manifests" / f"{session_id}.acquisition_manifest.json",
            manifest_entries,
        )

        # Build all 11 deliverables across library state
        all_videos = self.library.list_videos()
        ranked_videos = sorted(
            all_videos,
            key=lambda v: float(v.get("preliminary_score") or 0.0),
            reverse=True,
        )
        gaps, suggested_queries = self.identify_coverage_gaps()

        deliverables = {
            "session_id": session_id,
            "started_at": started_at,
            "completed_at": utc_now_iso(),
            "library_root": str(self.library.root.resolve()),
            "1_newly_discovered_videos": newly_discovered_videos,
            "2_newly_discovered_creators": newly_discovered_creators,
            "3_highest_ranked_references": ranked_videos[:5],
            "4_average_performing_comparison_references": [
                v for v in all_videos if v.get("performance_tier") == "average"
            ][:5],
            "5_weak_performing_comparison_references": [
                v for v in all_videos if v.get("performance_tier") == "weak"
            ][:5],
            "6_available_audience_insights": audience_insights,
            "7_successfully_acquired_media": acquired_media,
            "8_failed_or_restricted_acquisition_attempts": failed_or_restricted,
            "9_videos_awaiting_deeper_analysis": [
                v["reference_id"] for v in all_videos if v.get("analysis_status") in {"awaiting_media", "queued"}
            ],
            "10_research_coverage_gaps": gaps,
            "11_suggested_new_search_queries": suggested_queries,
        }

        summary_path = write_json(
            self.library.root / "reports" / f"{session_id}.session_summary.json",
            deliverables,
        )
        report_md = self._render_session_report(deliverables)
        report_path = self.library.root / "reports" / f"{session_id}.research_report.md"
        report_path.write_text(report_md, encoding="utf-8")

        deliverables["session_summary_path"] = str(summary_path)
        deliverables["research_report_path"] = str(report_path)
        return deliverables

    @staticmethod
    def _render_session_report(d: dict[str, Any]) -> str:
        lines = [
            f"# CINEFORGE TikTok Discovery & Acquisition Session (`{d['session_id']}`)",
            "",
            f"- **Completed:** {d['completed_at']}",
            f"- **Newly Discovered Videos:** {len(d['1_newly_discovered_videos'])}",
            f"- **Newly Discovered Creators:** {len(d['2_newly_discovered_creators'])}",
            f"- **Successfully Acquired Media:** {len(d['7_successfully_acquired_media'])}",
            f"- **Failed / Restricted Attempts:** {len(d['8_failed_or_restricted_acquisition_attempts'])}",
            "",
            "## 1. Newly Discovered Videos",
            "",
        ]
        if d["1_newly_discovered_videos"]:
            lines.append("| Ref ID | Creator | Tier | Score | Views | Likes | Shares | Duration | Status |")
            lines.append("|---|---|---|---:|---:|---:|---:|---:|---|")
            for v in d["1_newly_discovered_videos"]:
                m = v["metrics_snapshot"]
                lines.append(
                    f"| `{v['reference_id']}` | `@{v['creator_username']}` | `{v['performance_tier']}` | "
                    f"{v.get('preliminary_score')} | {m.get('views')} | {m.get('likes')} | {m.get('shares')} | "
                    f"{v.get('duration')}s | `{v['acquisition_status']}` |"
                )
        else:
            lines.append("- None in this session (or duplicates skipped).")

        lines.extend(["", "## 2. Newly Discovered Creators", ""])
        for c in d["2_newly_discovered_creators"]:
            lines.append(
                f"- **`@{c['username']}`** (followers={c.get('follower_count')}, "
                f"videos={c.get('published_video_count')}, total_likes={c.get('total_likes')})"
            )
        if not d["2_newly_discovered_creators"]:
            lines.append("- None newly added.")

        lines.extend(["", "## 3. Highest-Ranked References", ""])
        for v in d["3_highest_ranked_references"]:
            lines.append(
                f"- `{v['reference_id']}` (`@{v['creator_username']}`, tier=`{v['performance_tier']}`, "
                f"score={v.get('preliminary_score')}): {(v.get('caption') or '')[:80]}"
            )

        lines.extend(["", "## 4. Average-Performing Comparison References", ""])
        for v in d["4_average_performing_comparison_references"]:
            lines.append(f"- `{v['reference_id']}` (`@{v['creator_username']}`, score={v.get('preliminary_score')})")
        if not d["4_average_performing_comparison_references"]:
            lines.append("- None yet — targeted in coverage gaps.")

        lines.extend(["", "## 5. Weak-Performing Comparison References", ""])
        for v in d["5_weak_performing_comparison_references"]:
            lines.append(f"- `{v['reference_id']}` (`@{v['creator_username']}`, score={v.get('preliminary_score')})")
        if not d["5_weak_performing_comparison_references"]:
            lines.append("- None yet — targeted in coverage gaps.")

        lines.extend(["", "## 6. Available Audience Insights", ""])
        if d["6_available_audience_insights"]:
            for ins in d["6_available_audience_insights"]:
                lines.append(f"- `{ins['video_id']}`: n={ins['sample_size']} comments analyzed (pii_scrubbed={ins['pii_scrubbed']})")
        else:
            lines.append("- No authorized comment exports provided in this session.")

        lines.extend(["", "## 7. Successfully Acquired Media", ""])
        for acq in d["7_successfully_acquired_media"]:
            lines.append(f"- `{acq['reference_id']}` -> `{acq['local_file_path']}` (sha256=`{str(acq['media_sha256'])[:16]}...`)")
        if not d["7_successfully_acquired_media"]:
            lines.append("- Metadata-only session (no authorized binary downloads executed).")

        lines.extend(["", "## 8. Failed or Restricted Acquisition Attempts", ""])
        for err in d["8_failed_or_restricted_acquisition_attempts"]:
            lines.append(f"- `{err.get('source_url') or err.get('target')}`: {err.get('error_details') or err.get('error')}")
        if not d["8_failed_or_restricted_acquisition_attempts"]:
            lines.append("- None.")

        lines.extend(["", "## 9. Videos Awaiting Deeper Analysis", ""])
        lines.append(", ".join(f"`{r}`" for r in d["9_videos_awaiting_deeper_analysis"]) or "- None.")

        lines.extend(["", "## 10. Research Coverage Gaps", ""])
        for g in d["10_research_coverage_gaps"]:
            lines.append(f"- {g}")

        lines.extend(["", "## 11. Suggested New Search Queries", ""])
        for q in d["11_suggested_new_search_queries"]:
            lines.append(f"- `{q}`")

        lines.append("")
        return "\n".join(lines)

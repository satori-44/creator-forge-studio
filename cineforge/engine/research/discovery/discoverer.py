"""Multi-stage niche, creator, and comparative cohort discovery engine."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from cineforge.engine.acquisition.tiktok.providers import ProviderRegistry
from cineforge.engine.common.models import (
    DEFAULT_RESEARCH_NICHES,
    CohortLabel,
    utc_now_iso,
)


QUERY_AXIS_SUFFIXES: tuple[str, ...] = (
    "edit",
    "cinematic transition",
    "beat sync",
    "storytelling",
    "4k edit",
)


class ResearchDiscoverer:
    """Executes Stage A-E discovery while preventing echo-chamber selection bias."""

    def __init__(
        self,
        registry: ProviderRegistry,
        *,
        niches: tuple[str, ...] = DEFAULT_RESEARCH_NICHES,
    ) -> None:
        self.registry = registry
        self.niches = niches

    def generate_query_families(
        self,
        *,
        niches: list[str] | None = None,
        extra_sounds: list[str] | None = None,
    ) -> list[dict[str, str]]:
        """Generate multi-axis search queries across editing niches."""
        target_niches = niches or list(self.niches)
        queries: list[dict[str, str]] = []
        for niche in target_niches:
            queries.append({"niche": niche, "axis": "core_niche", "query": niche})
            base = niche.replace(" edits", "").replace(" editing", "")
            for suffix in QUERY_AXIS_SUFFIXES[:2]:
                queries.append({"niche": niche, "axis": "technique", "query": f"{base} {suffix}"})
        for sound in extra_sounds or []:
            queries.append({"niche": "beat synchronization edits", "axis": "sound", "query": sound})
        return queries

    def discover_creators_and_videos(
        self,
        *,
        niches: list[str] | None = None,
        min_creator_appearances: int = 1,
        limit_per_query: int = 25,
    ) -> dict[str, Any]:
        """Stage A & B: Discover candidate videos across niches and build creator profiles."""
        observed_at = utc_now_iso()
        query_plan = self.generate_query_families(niches=niches)

        videos_by_id: dict[str, dict[str, Any]] = {}
        creator_appearances: dict[str, int] = defaultdict(int)
        creator_niches: dict[str, set[str]] = defaultdict(set)
        creator_videos: dict[str, set[str]] = defaultdict(set)
        creator_meta_hints: dict[str, dict[str, Any]] = {}

        for q in query_plan:
            hits = self.registry.search_videos(q["query"], niche=q["niche"], limit=limit_per_query)
            for hit in hits:
                vid = str(hit.get("video_id", "")).strip()
                cid = str(hit.get("creator_id", "")).strip()
                if not vid or not cid:
                    continue
                if vid not in videos_by_id:
                    videos_by_id[vid] = dict(hit)
                creator_appearances[cid] += 1
                creator_niches[cid].add(str(hit.get("niche") or q["niche"]))
                creator_videos[cid].add(vid)
                creator_meta_hints.setdefault(cid, hit)

        # Build creator profiles only when evidence meets threshold and without merging distinct IDs.
        creator_profiles: list[dict[str, Any]] = []
        for cid, appearances in sorted(creator_appearances.items()):
            if appearances < min_creator_appearances:
                continue
            profile = self.registry.get_creator_profile(cid) or {}
            hint = creator_meta_hints[cid]
            username = str(profile.get("username") or hint.get("username") or cid)
            platform = str(profile.get("platform") or hint.get("platform") or "tiktok")
            profile_url = str(
                profile.get("profile_url")
                or (f"https://www.tiktok.com/@{username}" if platform == "tiktok" else f"local://{username}")
            )
            portfolio = self.registry.list_creator_videos(cid, limit=50)
            for pvid in portfolio:
                pid = str(pvid.get("video_id", "")).strip()
                if pid:
                    videos_by_id.setdefault(pid, dict(pvid))
                    creator_videos[cid].add(pid)
                    if pvid.get("niche"):
                        creator_niches[cid].add(str(pvid["niche"]))

            creator_profiles.append(
                {
                    "creator_id": cid,
                    "platform": platform,
                    "username": username,
                    "display_name": str(profile.get("display_name") or username),
                    "profile_url": profile_url,
                    "bio": str(profile.get("bio") or ""),
                    "follower_count": profile.get("follower_count"),
                    "niches": sorted(creator_niches[cid]) or ["cinematic movie edits"],
                    "known_video_ids": sorted(creator_videos[cid]),
                    "recurring_style_tags": list(profile.get("recurring_style_tags", [])),
                    "consistency_score": None,
                    "creator_rank": None,
                    "evidence_appearances": appearances,
                    "observation_date": observed_at,
                    "source_provider": str(profile.get("source_provider") or hint.get("source_provider") or "manual_reference_submission"),
                }
            )

        return {
            "query_count": len(query_plan),
            "creators": creator_profiles,
            "videos": list(videos_by_id.values()),
        }

    @staticmethod
    def assign_comparative_cohorts(
        videos: list[dict[str, Any]],
        edit_scores_by_video: dict[str, float],
        creators_by_id: dict[str, dict[str, Any]],
    ) -> dict[str, list[str]]:
        """Stage D: Partition batch into exceptional, ordinary, weak, experimental, emerging cohorts."""
        cohorts: dict[str, list[str]] = {c.value: [] for c in CohortLabel}

        scored_values = sorted(edit_scores_by_video.values())
        high_cut = scored_values[int(len(scored_values) * 0.70)] if scored_values else 75.0
        low_cut = scored_values[int(len(scored_values) * 0.25)] if scored_values else 45.0

        for video in videos:
            vid = str(video["video_id"])
            explicit = video.get("cohort")
            if explicit in cohorts:
                cohorts[explicit].append(vid)
                continue

            score = edit_scores_by_video.get(vid, 50.0)
            creator = creators_by_id.get(str(video.get("creator_id")), {})
            followers = creator.get("follower_count")

            if "experimental" in str(video.get("niche", "")).lower():
                label = CohortLabel.EXPERIMENTAL.value
            elif score >= high_cut and followers is not None and followers < 25000:
                label = CohortLabel.EMERGING_CREATOR.value
            elif score >= high_cut:
                label = CohortLabel.EXCEPTIONAL.value
            elif score <= low_cut:
                label = CohortLabel.WEAK.value
            else:
                label = CohortLabel.ORDINARY.value

            video["cohort"] = label
            cohorts[label].append(vid)

        return cohorts

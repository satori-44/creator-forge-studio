"""Replaceable TikTok & reference metadata provider abstraction.

Priority chain:
1. TikTokResearchAPIProvider (requires approved non-profit/academic credentials)
2. TikTokBusinessAPIProvider (requires authorized owned-account OAuth token)
3. APIAnythingAdapter (public profile + single video metadata only)
4. ManualReferenceProvider (permanent local JSON/export fallback)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import json
import os
from pathlib import Path
from typing import Any
import urllib.request

from cineforge.engine.acquisition.api_anything.adapter import APIAnythingAdapter
from cineforge.engine.common.models import load_json


class TikTokDataProvider(ABC):
    provider_name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """Return True when credentials/data source are configured and permitted."""

    @abstractmethod
    def search_videos(self, query: str, *, niche: str, limit: int = 25) -> list[dict[str, Any]]:
        """Discover candidate videos for a query and niche."""

    @abstractmethod
    def get_creator_profile(self, username_or_id: str) -> dict[str, Any] | None:
        """Retrieve public creator profile metadata."""

    @abstractmethod
    def list_creator_videos(self, creator_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        """List available public videos for a creator."""


class TikTokResearchAPIProvider(TikTokDataProvider):
    """Official TikTok Research API client (eligible approved projects only)."""

    provider_name = "tiktok_research_api"
    VIDEO_QUERY_ENDPOINT = "https://open.tiktokapis.com/v2/research/video/query/"
    USER_INFO_ENDPOINT = "https://open.tiktokapis.com/v2/research/user/info/"

    def __init__(
        self,
        *,
        access_token: str | None = None,
        approved_project_id: str | None = None,
    ) -> None:
        self.access_token = access_token or os.getenv("TIKTOK_RESEARCH_ACCESS_TOKEN")
        self.approved_project_id = approved_project_id or os.getenv("TIKTOK_RESEARCH_PROJECT_ID")

    def is_available(self) -> bool:
        return bool(self.access_token and self.approved_project_id)

    def _post_json(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        if not self.is_available():
            raise PermissionError(
                "TikTok Research API requires approved research project credentials."
            )
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def search_videos(self, query: str, *, niche: str, limit: int = 25) -> list[dict[str, Any]]:
        payload = {
            "query": {"and": [{"operation": "IN", "field_name": "keyword", "field_values": [query]}]},
            "max_count": min(limit, 100),
        }
        data = self._post_json(self.VIDEO_QUERY_ENDPOINT, payload)
        videos = data.get("data", {}).get("videos", [])
        return [
            {
                "video_id": str(item.get("id")),
                "creator_id": str(item.get("username") or item.get("author_id", "")),
                "username": str(item.get("username", "")),
                "platform": "tiktok",
                "source_url": f"https://www.tiktok.com/@{item.get('username', 'unknown')}/video/{item.get('id')}",
                "title": item.get("video_description", "")[:140],
                "description": item.get("video_description", ""),
                "niche": niche,
                "duration_seconds": float(item.get("duration") or 15.0),
                "hashtags": item.get("hashtag_names", []),
                "views": int(item.get("view_count", 0)),
                "likes": int(item.get("like_count", 0)),
                "shares": int(item.get("share_count", 0)),
                "comments": int(item.get("comment_count", 0)),
                "source_provider": self.provider_name,
            }
            for item in videos
        ]

    def get_creator_profile(self, username_or_id: str) -> dict[str, Any] | None:
        data = self._post_json(self.USER_INFO_ENDPOINT, {"username": username_or_id})
        user = data.get("data")
        if not user:
            return None
        return {
            "creator_id": str(user.get("username") or username_or_id),
            "platform": "tiktok",
            "username": str(user.get("username") or username_or_id),
            "display_name": user.get("display_name", ""),
            "profile_url": f"https://www.tiktok.com/@{user.get('username', username_or_id)}",
            "bio": user.get("bio_description", ""),
            "follower_count": user.get("follower_count"),
            "source_provider": self.provider_name,
        }

    def list_creator_videos(self, creator_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        payload = {
            "query": {"and": [{"operation": "EQ", "field_name": "username", "field_values": [creator_id]}]},
            "max_count": min(limit, 100),
        }
        data = self._post_json(self.VIDEO_QUERY_ENDPOINT, payload)
        return data.get("data", {}).get("videos", [])


class TikTokBusinessAPIProvider(TikTokDataProvider):
    """Authorized Business API provider for owned-account analytics only."""

    provider_name = "tiktok_business_api"

    def __init__(self, *, access_token: str | None = None, owned_creator_id: str | None = None) -> None:
        self.access_token = access_token or os.getenv("TIKTOK_BUSINESS_ACCESS_TOKEN")
        self.owned_creator_id = owned_creator_id or os.getenv("TIKTOK_OWNED_CREATOR_ID")

    def is_available(self) -> bool:
        return bool(self.access_token and self.owned_creator_id)

    def search_videos(self, query: str, *, niche: str, limit: int = 25) -> list[dict[str, Any]]:
        # Business API is scoped to owned accounts and does not offer public viral search.
        return []

    def get_creator_profile(self, username_or_id: str) -> dict[str, Any] | None:
        if not self.is_available() or username_or_id != self.owned_creator_id:
            return None
        return {
            "creator_id": self.owned_creator_id,
            "platform": "tiktok",
            "username": self.owned_creator_id,
            "profile_url": f"https://www.tiktok.com/@{self.owned_creator_id}",
            "source_provider": self.provider_name,
        }

    def list_creator_videos(self, creator_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        return []


class ManualReferenceProvider(TikTokDataProvider):
    """Permanent fallback loading structured research datasets or curated submissions."""

    provider_name = "manual_reference_submission"

    def __init__(self, dataset_path: str | Path | None = None, *, payload: dict[str, Any] | None = None) -> None:
        self.dataset_path = Path(dataset_path) if dataset_path else None
        self._payload = payload

    def _load(self) -> dict[str, Any]:
        if self._payload is not None:
            return self._payload
        if self.dataset_path and self.dataset_path.exists():
            return load_json(self.dataset_path)
        return {"creators": [], "videos": []}

    def is_available(self) -> bool:
        if self._payload is not None:
            return True
        return bool(self.dataset_path and self.dataset_path.exists())

    def search_videos(self, query: str, *, niche: str, limit: int = 25) -> list[dict[str, Any]]:
        data = self._load()
        q_tokens = {tok.lower() for tok in query.split() if len(tok) > 2}
        niche_lower = niche.lower()
        matches: list[dict[str, Any]] = []
        for video in data.get("videos", []):
            haystack = " ".join(
                [
                    str(video.get("title", "")),
                    str(video.get("description", "")),
                    str(video.get("niche", "")),
                    str(video.get("music_genre", "")),
                    " ".join(video.get("hashtags", [])),
                ]
            ).lower()
            if niche_lower in str(video.get("niche", "")).lower() or any(t in haystack for t in q_tokens):
                item = dict(video)
                item.setdefault("source_provider", self.provider_name)
                matches.append(item)
        return matches[:limit]

    def get_creator_profile(self, username_or_id: str) -> dict[str, Any] | None:
        data = self._load()
        target = username_or_id.lower()
        for creator in data.get("creators", []):
            if (
                str(creator.get("creator_id", "")).lower() == target
                or str(creator.get("username", "")).lower() == target
            ):
                item = dict(creator)
                item.setdefault("source_provider", self.provider_name)
                return item
        return None

    def list_creator_videos(self, creator_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        data = self._load()
        return [
            dict(v)
            for v in data.get("videos", [])
            if str(v.get("creator_id", "")).lower() == creator_id.lower()
        ][:limit]


class ProviderRegistry:
    """Ordered provider fallback router combining TikTok providers + API Anything."""

    def __init__(
        self,
        providers: list[TikTokDataProvider],
        api_anything: APIAnythingAdapter | None = None,
    ) -> None:
        self.providers = providers
        self.api_anything = api_anything or APIAnythingAdapter()

    def active_providers(self) -> list[TikTokDataProvider]:
        return [p for p in self.providers if p.is_available()]

    def search_videos(self, query: str, *, niche: str, limit: int = 25) -> list[dict[str, Any]]:
        seen: set[str] = set()
        results: list[dict[str, Any]] = []
        for provider in self.active_providers():
            for item in provider.search_videos(query, niche=niche, limit=limit):
                vid = str(item.get("video_id", ""))
                if vid and vid not in seen:
                    seen.add(vid)
                    results.append(item)
            if len(results) >= limit:
                break
        return results[:limit]

    def get_creator_profile(self, username_or_id: str) -> dict[str, Any] | None:
        # Try API Anything public profile first if configured, then provider chain.
        try:
            res = self.api_anything.get_public_profile(username_or_id)
            if res.get("status") != "unavailable":
                return res
        except (KeyError, ValueError):
            pass

        for provider in self.active_providers():
            profile = provider.get_creator_profile(username_or_id)
            if profile is not None:
                return profile
        return None

    def list_creator_videos(self, creator_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        for provider in self.active_providers():
            videos = provider.list_creator_videos(creator_id, limit=limit)
            if videos:
                return videos
        return []

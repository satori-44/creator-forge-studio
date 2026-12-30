"""Permitted audience comment acquisition with mandatory PII scrubbing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
import re
from typing import Any

from cineforge.engine.common.models import load_json, utc_now_iso


EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}\b")
HANDLE_RE = re.compile(r"(?<!\w)@[A-Za-z0-9._]{2,32}\b")
URL_RE = re.compile(r"https?://\S+")


def scrub_pii(text: str) -> str:
    """Remove personally identifying markers from viewer comments prior to storage."""
    cleaned = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    cleaned = PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    cleaned = HANDLE_RE.sub("@[REDACTED_USER]", cleaned)
    cleaned = URL_RE.sub("[REDACTED_URL]", cleaned)
    return cleaned.strip()


class CommentProvider(ABC):
    provider_name: str = "base_comment_provider"

    @abstractmethod
    def is_available(self) -> bool:
        """Whether this permitted comment source is configured."""

    @abstractmethod
    def fetch_comments(self, video_id: str, *, max_comments: int = 200) -> list[dict[str, Any]]:
        """Fetch paginated comments and return PII-scrubbed standardized records."""


class ManualCommentExportProvider(CommentProvider):
    """Reads user-supplied or exported comment datasets with PII scrubbing."""

    provider_name = "user_comment_export"

    def __init__(
        self,
        comments_path: str | Path | None = None,
        *,
        comments_by_video: dict[str, list[dict[str, Any]]] | None = None,
    ) -> None:
        self.comments_path = Path(comments_path) if comments_path else None
        self._comments_by_video = comments_by_video

    def is_available(self) -> bool:
        if self._comments_by_video is not None:
            return True
        return bool(self.comments_path and self.comments_path.exists())

    def _load_all(self) -> dict[str, list[dict[str, Any]]]:
        if self._comments_by_video is not None:
            return self._comments_by_video
        if self.comments_path and self.comments_path.exists():
            raw = load_json(self.comments_path)
            if isinstance(raw, dict):
                return raw
            grouped: dict[str, list[dict[str, Any]]] = {}
            for row in raw:
                vid = str(row.get("video_id", ""))
                grouped.setdefault(vid, []).append(row)
            return grouped
        return {}

    def fetch_comments(self, video_id: str, *, max_comments: int = 200) -> list[dict[str, Any]]:
        raw_comments = self._load_all().get(video_id, [])[:max_comments]
        retrieved_at = utc_now_iso()
        sanitized: list[dict[str, Any]] = []
        for idx, row in enumerate(raw_comments):
            sanitized.append(
                {
                    "comment_id": str(row.get("comment_id") or f"{video_id}_c{idx:04d}"),
                    "video_id": video_id,
                    "text": scrub_pii(str(row.get("text", ""))),
                    "like_count": max(0, int(row.get("like_count", 0))),
                    "reply_count": max(0, int(row.get("reply_count", 0))),
                    "parent_comment_id": row.get("parent_comment_id"),
                    "created_at": str(row.get("created_at") or retrieved_at),
                    "retrieved_at": retrieved_at,
                    "source_provider": str(row.get("source_provider") or self.provider_name),
                }
            )
        return sanitized


class CommentProviderRouter:
    """Routes comment acquisition in priority order without falling back to unauthorized scraping."""

    def __init__(self, providers: list[CommentProvider]) -> None:
        self.providers = providers

    def fetch_comments(self, video_id: str, *, max_comments: int = 200) -> tuple[list[dict[str, Any]], str]:
        for provider in self.providers:
            if provider.is_available():
                comments = provider.fetch_comments(video_id, max_comments=max_comments)
                if comments:
                    return comments, provider.provider_name
        return [], "unavailable"

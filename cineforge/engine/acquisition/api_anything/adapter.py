"""API Anything discovery and public metadata adapter.

Documents and enforces the real architectural scope of API Anything (v0.7+):
- Built-in documented TikTok operations: public profile info (getProfile) &
  individual video info (getVideo).
- Does NOT assume built-in TikTok viral search or comment search.
- Supports live CLI execution via `npx -y api-anything call <site> <op> ...`
  alongside injectable transports for deterministic tests.
- Allows registering additional validated, permitted read-only operations
  (e.g., YouTube search/video/channel and DuckDuckGo public link discovery).
- Enforces request pacing, validation, and failure/limitation logging.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import re
import shutil
import subprocess
import time
from typing import Any, Callable

from cineforge.engine.common.models import utc_now_iso


TIKTOK_VIDEO_URL_RE = re.compile(r"tiktok\.com/@([^/?#]+)/video/(\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class APIOperation:
    name: str
    platform: str
    read_only: bool
    documented: bool
    required_params: tuple[str, ...]
    expected_fields: tuple[str, ...]
    description: str
    handler: Callable[[dict[str, Any]], dict[str, Any]] | None = None


@dataclass
class OperationExecutionLog:
    operation_name: str
    timestamp: str
    status: str  # ok | unavailable | validation_failed | rejected | network_error
    params: dict[str, Any]
    note: str = ""


class APIAnythingCLIError(RuntimeError):
    """Raised when the underlying `api-anything` CLI returns an error or times out."""


def run_api_anything_cli(
    site: str,
    op: str,
    params: dict[str, Any],
    *,
    timeout_seconds: int = 35,
) -> dict[str, Any]:
    """Execute a read-only `npx -y api-anything call <site> <op> k=v` command."""
    npx_bin = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx_bin:
        raise APIAnythingCLIError("npx is not installed on PATH; Node.js >=22.13 is required for api-anything.")

    cmd = [npx_bin, "-y", "api-anything", "call", site, op]
    for key, value in params.items():
        if value is not None and str(value) != "":
            cmd.append(f"{key}={value}")

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=timeout_seconds,
    )
    stdout = (proc.stdout or "").strip()
    parsed: dict[str, Any] | None = None
    for line in stdout.splitlines():
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                parsed = json.loads(line)
                break
            except json.JSONDecodeError:
                continue

    if parsed is None:
        raise APIAnythingCLIError(
            f"api-anything returned non-JSON output (exit={proc.returncode}): {(proc.stderr or stdout)[:250]}"
        )
    if not parsed.get("ok"):
        reason = parsed.get("reason") or parsed.get("error") or "unknown error"
        raise APIAnythingCLIError(f"api-anything {site}.{op} failed: {reason}")
    return parsed


def _parse_int(value: Any) -> int | None:
    if value is None:
        return None
    digits = re.sub(r"[^0-9]", "", str(value))
    return int(digits) if digits else None


def _live_tiktok_profile(params: dict[str, Any]) -> dict[str, Any]:
    username = str(params["username"]).lstrip("@").strip()
    raw = run_api_anything_cli("tiktok", "getProfile", {"username": username})
    data = raw.get("data") or {}
    handle = str(data.get("username") or username)
    return {
        "creator_id": str(data.get("userId") or handle),
        "platform": "tiktok",
        "username": handle,
        "display_name": str(data.get("nickname") or handle),
        "profile_url": f"https://www.tiktok.com/@{handle}",
        "bio": str(data.get("bio") or ""),
        "follower_count": _parse_int(data.get("followers")),
        "total_likes": _parse_int(data.get("likes")),
        "video_count": _parse_int(data.get("videos")),
        "verified": bool(data.get("verified", False)),
        "source_provider": "api_anything_tiktok",
        "raw": data,
    }


def _live_tiktok_video(params: dict[str, Any]) -> dict[str, Any]:
    url = str(params["video_url"]).strip()
    match = TIKTOK_VIDEO_URL_RE.search(url)
    if not match:
        raise ValueError(
            "video_url must match https://www.tiktok.com/@<username>/video/<videoId>"
        )
    username, video_id = match.group(1), match.group(2)
    raw = run_api_anything_cli("tiktok", "getVideo", {"username": username, "videoId": video_id})
    data = raw.get("data") or {}
    author = str(data.get("author") or username)
    return {
        "video_id": str(data.get("videoId") or video_id),
        "creator_id": author,
        "username": author,
        "display_name": str(data.get("authorName") or author),
        "platform": "tiktok",
        "source_url": f"https://www.tiktok.com/@{author}/video/{data.get('videoId') or video_id}",
        "title": str(data.get("caption") or "")[:140],
        "description": str(data.get("caption") or ""),
        "duration_seconds": float(data.get("durationSec") or 15.0),
        "music_title": data.get("music"),
        "hashtags": list(data.get("hashtags") or []),
        "metrics": {
            "views": _parse_int(data.get("plays")) or 0,
            "likes": _parse_int(data.get("likes")) or 0,
            "comments": _parse_int(data.get("comments")) or 0,
            "shares": _parse_int(data.get("shares")) or 0,
            "saves": _parse_int(data.get("saves")),
        },
        "source_provider": "api_anything_tiktok",
        "raw": data,
    }


def _live_youtube_search(params: dict[str, Any]) -> dict[str, Any]:
    query = str(params["q"]).strip()
    call_params: dict[str, Any] = {"q": query}
    if params.get("filter"):
        call_params["filter"] = params["filter"]
    raw = run_api_anything_cli("youtube", "search", call_params)
    items = raw.get("data") or []
    return {
        "query": query,
        "platform": "youtube",
        "source_provider": "api_anything_youtube",
        "results": items,
    }


def _live_youtube_video(params: dict[str, Any]) -> dict[str, Any]:
    video_id = str(params["videoId"]).strip()
    raw = run_api_anything_cli("youtube", "getVideo", {"videoId": video_id})
    data = raw.get("data") or {}
    return {
        "video_id": video_id,
        "creator_id": str(data.get("channelId") or data.get("channel") or "unknown"),
        "username": str(data.get("channel") or "unknown"),
        "platform": "youtube",
        "source_url": f"https://www.youtube.com/watch?v={video_id}",
        "title": str(data.get("title") or ""),
        "description": str(data.get("description") or ""),
        "duration_seconds": float(data.get("durationSeconds") or 15.0),
        "hashtags": list(data.get("keywords") or [])[:15],
        "published_at": str(data.get("publishDate") or utc_now_iso()),
        "metrics": {
            "views": _parse_int(data.get("views")) or 0,
            "likes": 0,
            "comments": 0,
            "shares": 0,
            "saves": None,
        },
        "source_provider": "api_anything_youtube",
        "raw": data,
    }


class APIAnythingAdapter:
    """Safe wrapper over API Anything with operation registry and rate pacing."""

    def __init__(
        self,
        *,
        min_interval_seconds: float = 0.25,
        profile_transport: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        video_transport: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        youtube_search_transport: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        youtube_video_transport: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.min_interval_seconds = max(0.0, min_interval_seconds)
        self._last_request_ts = 0.0
        self._operations: dict[str, APIOperation] = {}
        self.execution_logs: list[OperationExecutionLog] = []
        self.limitations: list[str] = [
            "Documented TikTok integration supports public profile info and individual video info only.",
            "TikTok viral search, arbitrary video listing, and comment search are not provided by default.",
        ]

        # Register the two documented public TikTok read operations.
        self.register_operation(
            APIOperation(
                name="tiktok.get_public_profile",
                platform="tiktok",
                read_only=True,
                documented=True,
                required_params=("username",),
                expected_fields=("creator_id", "username", "profile_url"),
                description="Retrieve public TikTok creator profile metadata.",
                handler=profile_transport,
            )
        )
        self.register_operation(
            APIOperation(
                name="tiktok.get_video_info",
                platform="tiktok",
                read_only=True,
                documented=True,
                required_params=("video_url",),
                expected_fields=("video_id", "creator_id", "source_url"),
                description="Retrieve individual public TikTok video metadata and statistics.",
                handler=video_transport,
            )
        )
        # Register bundled public YouTube read operations as multi-platform discovery support.
        self.register_operation(
            APIOperation(
                name="youtube.search",
                platform="youtube",
                read_only=True,
                documented=True,
                required_params=("q",),
                expected_fields=("query", "results"),
                description="Search public YouTube videos via bundled api-anything spec.",
                handler=youtube_search_transport,
            )
        )
        self.register_operation(
            APIOperation(
                name="youtube.get_video",
                platform="youtube",
                read_only=True,
                documented=True,
                required_params=("videoId",),
                expected_fields=("video_id", "creator_id", "source_url"),
                description="Retrieve public YouTube video metadata via bundled api-anything spec.",
                handler=youtube_video_transport,
            )
        )

    @classmethod
    def with_live_cli(cls, *, min_interval_seconds: float = 0.5) -> APIAnythingAdapter:
        """Create an adapter wired directly to `npx -y api-anything call ...`."""
        return cls(
            min_interval_seconds=min_interval_seconds,
            profile_transport=_live_tiktok_profile,
            video_transport=_live_tiktok_video,
            youtube_search_transport=_live_youtube_search,
            youtube_video_transport=_live_youtube_video,
        )

    def list_operations(self) -> list[dict[str, Any]]:
        result = []
        for op in self._operations.values():
            entry = asdict(op)
            entry.pop("handler", None)
            entry["configured"] = op.handler is not None
            result.append(entry)
        return result

    def has_operation(self, name: str) -> bool:
        return name in self._operations

    def register_operation(self, operation: APIOperation) -> None:
        """Learn/register only permitted read-only operations."""
        if not operation.read_only:
            self.execution_logs.append(
                OperationExecutionLog(
                    operation_name=operation.name,
                    timestamp=utc_now_iso(),
                    status="rejected",
                    params={},
                    note="Write or mutating operations are prohibited in Edit Intelligence.",
                )
            )
            raise PermissionError(
                f"Operation {operation.name!r} rejected: only read-only operations are permitted."
            )
        lowered = operation.name.lower()
        if any(bad in lowered for bad in ("bypass", "scrape_private", "login", "captcha")):
            raise PermissionError(
                f"Operation {operation.name!r} rejected by anti-circumvention policy."
            )
        self._operations[operation.name] = operation

    def _pace(self) -> None:
        if self.min_interval_seconds <= 0:
            return
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.min_interval_seconds:
            time.sleep(self.min_interval_seconds - elapsed)
        self._last_request_ts = time.monotonic()

    def execute(self, operation_name: str, params: dict[str, Any]) -> dict[str, Any]:
        if operation_name not in self._operations:
            note = f"Operation {operation_name!r} is not registered in API Anything."
            self.execution_logs.append(
                OperationExecutionLog(
                    operation_name=operation_name,
                    timestamp=utc_now_iso(),
                    status="unavailable",
                    params=params,
                    note=note,
                )
            )
            raise KeyError(note)

        op = self._operations[operation_name]
        missing = [p for p in op.required_params if p not in params or not params[p]]
        if missing:
            raise ValueError(f"Missing required parameters for {operation_name}: {missing}")

        if op.handler is None:
            note = (
                f"Operation {operation_name!r} is registered but has no live transport configured. "
                "Use APIAnythingAdapter.with_live_cli() or a manual reference fallback."
            )
            self.execution_logs.append(
                OperationExecutionLog(
                    operation_name=operation_name,
                    timestamp=utc_now_iso(),
                    status="unavailable",
                    params=params,
                    note=note,
                )
            )
            return {"status": "unavailable", "operation": operation_name, "note": note}

        self._pace()
        try:
            payload = op.handler(params)
        except APIAnythingCLIError as exc:
            self.execution_logs.append(
                OperationExecutionLog(
                    operation_name=operation_name,
                    timestamp=utc_now_iso(),
                    status="network_error",
                    params=params,
                    note=str(exc),
                )
            )
            raise

        missing_fields = [f for f in op.expected_fields if f not in payload]
        if missing_fields:
            note = f"Response validation failed; missing expected fields: {missing_fields}"
            self.execution_logs.append(
                OperationExecutionLog(
                    operation_name=operation_name,
                    timestamp=utc_now_iso(),
                    status="validation_failed",
                    params=params,
                    note=note,
                )
            )
            raise ValueError(note)

        self.execution_logs.append(
            OperationExecutionLog(
                operation_name=operation_name,
                timestamp=utc_now_iso(),
                status="ok",
                params=params,
                note="validated",
            )
        )
        return payload

    def get_public_profile(self, username: str) -> dict[str, Any]:
        return self.execute("tiktok.get_public_profile", {"username": username})

    def get_video_info(self, video_url: str) -> dict[str, Any]:
        return self.execute("tiktok.get_video_info", {"video_url": video_url})

    def search_youtube(self, query: str, *, filter_code: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"q": query}
        if filter_code:
            params["filter"] = filter_code
        return self.execute("youtube.search", params)

    def get_youtube_video(self, video_id: str) -> dict[str, Any]:
        return self.execute("youtube.get_video", {"videoId": video_id})

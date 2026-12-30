"""Acquisition permission policy enforcing authorized-only media and metadata access."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse


FORBIDDEN_URL_MARKERS = (
    "drm",
    "widevine",
    "playready",
    "fairplay",
    "paywall",
    "private-token",
    "bypass",
)


@dataclass(frozen=True)
class PermissionDecision:
    url: str
    allowed: bool
    acquisition_mode: str  # authorized_download | supplied_local_file | metadata_only | denied
    permission_status: str  # approved | metadata_only | denied
    reason: str
    license_notes: str = ""


@dataclass
class PermissionPolicy:
    """Policy gate that must approve every external metadata or media acquisition."""

    authorized_domains: set[str] = field(
        default_factory=lambda: {
            "www.tiktok.com",
            "tiktok.com",
            "vm.tiktok.com",
            "www.youtube.com",
            "youtube.com",
            "youtu.be",
        }
    )
    authorized_download_urls: set[str] = field(default_factory=set)
    authorized_download_domains: set[str] = field(default_factory=set)
    allow_local_supplied_files: bool = True
    require_explicit_download_authorization: bool = True
    allowed_local_roots: tuple[Path, ...] = field(default_factory=tuple)

    def authorize_url(self, url: str) -> None:
        self.authorized_download_urls.add(url.strip())

    def authorize_urls(self, urls: Iterable[str]) -> None:
        for url in urls:
            self.authorize_url(url)

    def evaluate(
        self,
        url: str,
        *,
        intent: str = "download",
        explicit_consent: bool = False,
        license_notes: str = "",
    ) -> PermissionDecision:
        raw = url.strip()
        lower = raw.lower()

        if any(marker in lower for marker in FORBIDDEN_URL_MARKERS):
            return PermissionDecision(
                url=raw,
                allowed=False,
                acquisition_mode="denied",
                permission_status="denied",
                reason="URL indicates DRM, paywall, or restricted access; circumvention is prohibited.",
                license_notes=license_notes,
            )

        if lower.startswith("local://") or lower.startswith("file://"):
            if not self.allow_local_supplied_files:
                return PermissionDecision(
                    url=raw,
                    allowed=False,
                    acquisition_mode="denied",
                    permission_status="denied",
                    reason="Local supplied files are disabled by policy.",
                    license_notes=license_notes,
                )
            return PermissionDecision(
                url=raw,
                allowed=True,
                acquisition_mode="supplied_local_file",
                permission_status="approved",
                reason="User-supplied local reference file approved.",
                license_notes=license_notes or "user-supplied-reference",
            )

        parsed = urlparse(raw)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return PermissionDecision(
                url=raw,
                allowed=False,
                acquisition_mode="denied",
                permission_status="denied",
                reason="Invalid URL scheme or host.",
                license_notes=license_notes,
            )

        host = parsed.netloc.lower().split(":")[0]
        if host not in self.authorized_domains and host not in self.authorized_download_domains:
            return PermissionDecision(
                url=raw,
                allowed=False,
                acquisition_mode="denied",
                permission_status="denied",
                reason=f"Host {host!r} is not in the authorized domain list.",
                license_notes=license_notes,
            )

        if intent == "metadata":
            return PermissionDecision(
                url=raw,
                allowed=True,
                acquisition_mode="metadata_only",
                permission_status="metadata_only",
                reason="Public read-only metadata inspection approved.",
                license_notes=license_notes,
            )

        # Download intent requires explicit authorization when strict mode is enabled.
        is_explicitly_authorized = (
            explicit_consent
            or raw in self.authorized_download_urls
            or host in self.authorized_download_domains
        )
        if self.require_explicit_download_authorization and not is_explicitly_authorized:
            return PermissionDecision(
                url=raw,
                allowed=False,
                acquisition_mode="metadata_only",
                permission_status="metadata_only",
                reason=(
                    "Media download requires explicit authorization (license, owner consent, "
                    "or approved research grant); falling back to metadata_only."
                ),
                license_notes=license_notes,
            )

        return PermissionDecision(
            url=raw,
            allowed=True,
            acquisition_mode="authorized_download",
            permission_status="approved",
            reason="Explicit media acquisition authorization verified.",
            license_notes=license_notes or "authorized-research-reference",
        )

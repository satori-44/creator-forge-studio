from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import requests

from . import config


class PostizError(RuntimeError):
    pass


def normalize_base_url(url: str) -> str:
    url = (url or "https://api.postiz.com/public/v1").strip().rstrip("/")
    if url.endswith("/public/v1"):
        return url
    if "api.postiz.com" in url:
        return url.rstrip("/") + "/public/v1"
    # self-hosted: the docs use https://{domain}/api/public/v1
    return url.rstrip("/") + "/api/public/v1"


class PostizClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        cfg = config.load()
        self.base_url = normalize_base_url(base_url or cfg["postiz"]["base_url"])
        self.api_key = api_key if api_key is not None else cfg["postiz"]["api_key"]
        if not self.api_key:
            raise PostizError("No Postiz API key configured. Add it in Setup, then save.")

    def _headers(self) -> dict[str, str]:
        return {"Authorization": self.api_key}

    def request(
        self,
        method: str,
        path: str,
        *,
        payload: dict | None = None,
        files: dict | None = None,
        data: dict | None = None,
        timeout: int = 90,
    ) -> Any:
        url = f"{self.base_url}{path}"
        try:
            response = requests.request(
                method,
                url,
                headers=self._headers(),
                json=payload if files is None else None,
                data=data,
                files=files,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            raise PostizError(f"Cannot reach Postiz at {url}: {exc}") from exc

        if response.status_code >= 400:
            try:
                detail = response.json()
            except ValueError:
                detail = response.text[:400]
            raise PostizError(f"Postiz {response.status_code}: {detail}")

        if not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return response.text

    def integrations(self) -> list[dict]:
        result = self.request("GET", "/integrations")
        if not isinstance(result, list):
            raise PostizError(f"Unexpected integrations response: {str(result)[:300]}")
        return result

    def upload(self, file_path: str | Path, log=None, mime: str | None = None) -> dict:
        path = Path(file_path)
        if not path.exists():
            raise PostizError(f"Upload file not found: {path}")
        content_type = mime or ("image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "video/mp4")
        with path.open("rb") as handle:
            result = self.request(
                "POST",
                "/upload",
                files={"file": (path.name, handle, content_type)},
                data={"adjust": "true"},
                timeout=600,
            )
        if not isinstance(result, dict) or not result.get("id") or not result.get("path"):
            raise PostizError(f"Unexpected upload response: {str(result)[:300]}")
        if log:
            log(f"Uploaded {path.name} -> media {result['id']}")

        if result.get("status") == "processing":
            for attempt in range(30):
                time.sleep(2)
                status = self.request("GET", f"/media/{result['id']}/status")
                if log:
                    log(f"Media status: {status.get('status')}")
                if status.get("status") == "ready":
                    result = {**result, **status}
                    break
        return result

    def create_posts(self, payload: dict) -> Any:
        return self.request("POST", "/posts", payload=payload, timeout=120)

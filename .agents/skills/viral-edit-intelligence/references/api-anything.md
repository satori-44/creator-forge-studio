# Reference: API Anything Integration

- **Repository:** `https://github.com/goodnight000/api-anything`
- **Role in CINEFORGE:** Discovery and public metadata read layer (`cineforge/engine/acquisition/api_anything/`).

## Documented Capabilities & Limits
- Currently documented TikTok integration supports **two public read-only operations**:
  1. `tiktok.get_public_profile` — fetch public creator profile metadata.
  2. `tiktok.get_video_info` — fetch individual public video metadata and statistics.
- **Does NOT provide** out-of-the-box TikTok viral search, arbitrary feed crawling, or comment-search endpoints.

## Safe Usage Rules
1. Inspect the registered operation catalog before executing any request.
2. When learning a new operation, verify read-only status, legitimate public accessibility, schema compatibility, and rate limits before registering it.
3. Respect configured request pacing (`min_interval_seconds`) and exponential backoff on `429` / `5xx` responses.
4. Never bypass login walls, captchas, anti-bot challenges, or undocumented private APIs.
5. Record every failed or unavailable operation as structured metadata so downstream steps can fall back cleanly.

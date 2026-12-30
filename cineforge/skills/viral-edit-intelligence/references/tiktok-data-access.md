# Reference: TikTok Data Access & Provider Abstraction

- **Video Query Spec:** `https://developers.tiktok.com/docs/en/research-api-specs-query-videos`
- **Comment Query Spec:** `https://developers.tiktok.com/docs/en/research-api-specs-query-video-comments`

## Eligibility & Access Constraints
- **TikTok Research API** provides public video search and paginated comment retrieval (`text`, `like_count`, `reply_count`, `parent_comment_id`, `create_time`), but is restricted to qualifying academic and approved non-profit research projects. It is **not** generally available to commercial entities.
- **TikTok Business API** is scoped to authorized owned accounts.

## Provider Abstraction Priority
1. `TikTokResearchAPIProvider` — used only when `TIKTOK_RESEARCH_ACCESS_TOKEN` and approved project credentials are configured.
2. `TikTokBusinessAPIProvider` — used for authorized owned-account research.
3. `APIAnythingAdapter` — used for documented public profile & individual video read operations.
4. `VerifiedPartnerProvider` — pluggable third-party providers with verified terms and provenance.
5. `ManualReferenceProvider` — permanent fallback accepting curated JSON/CSV exports and user-supplied references.

# Reference: yt-dlp Media Acquisition

- **Repository:** `https://github.com/yt-dlp/yt-dlp`
- **Role in CINEFORGE:** Authorized reference media acquisition (`cineforge/engine/acquisition/ytdlp/`).

## Operational Procedure
1. Validate URL syntax and domain against `PermissionPolicy`.
2. Inspect metadata first (`--dump-single-json --no-download`) where permitted.
3. Verify explicit acquisition permission (license, owner consent, approved research grant, or user-supplied local reference). Extractor support does **not** imply authorization.
4. Download into an isolated reference directory with deterministic archive tracking (`download_archive.txt`).
5. Verify file integrity, compute SHA-256 digest, save raw metadata sidecar, and register provenance in `ProvenanceLedger`.
6. On prohibition, DRM, paywall, or extractor breakage, abort download without bypass attempts and fall back to metadata-only or supplied reference files.

# CINEFORGE — Foundational Creator & Comparative Editing Research (v1.0)

- **Research Date:** 2026-12-15
- **Library Root:** `cineforge/intelligence/tiktok_research/`
- **Primary Live Acquisition Layer:** `api-anything 0.7.0` (`tiktok.getProfile`, `tiktok.getVideo`, `youtube.search`, `youtube.getVideo`, `duckduckgo.search`)
- **Research Standard:** Every creator handle, URL, view/like/share/save/comment count, duration, and publication timestamp below is **directly verified from live tool output**. Missing fields and unacquired binary media are explicitly recorded rather than estimated or fabricated.

---

## A. Verified Creator Shortlist (Ranked by Consistency & Leverage, Not Followers)

### 1. Live-Verified TikTok Movie-Edit Creators (`cineforge/intelligence/tiktok_research/creators/`)

| Rank | Creator | Region / Bio Cue | Followers | Videos | Total Likes | Avg Likes / Video | Likes-to-Followers Leverage | Primary Editing Culture |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 1 | `@jemartob` (Marto) | Colombia (CO) · After Effects | 1,339,130 | 180 | 72,406,964 | 402,261 | 54.1x | Dark 4K AE character & cinema edits |
| 2 | `@valefilmscut` (vale) | Italy (IT) · Video Editor / Film Lover | 18,747 | 48 | 9,014,675 | 187,806 | 480.9x | Emotional thematic & musical film storytelling |
| 3 | `@rex.cuts` | Germany (DE) · Video Editor | 102,292 | 238 | 21,172,543 | 88,960 | 207.0x | High-consistency character & tribute editing |
| 4 | `@captainevenn` | Global (formerly `@veen.cc`) | 19,227 | 75 | 2,538,708 | 33,849 | 132.0x | Provocative villain & character impact edits |
| 5 | `@rdylt09` | Global · AE Educator (`120K+` editors helped) | 84,206 | 136 | 3,305,764 | 24,307 | 39.3x | Technical AE motion effects, glitches, time-slices |
| 6 | `@dxntvx` | Global · High-output Hardtekk editor | 54,339 | 342 | 6,620,978 | 19,360 | 121.8x | Short-form Hardtekk & high-tempo kinetic edits |
| 7 | `@bymaximise` | Global · Stylized cinematic cuts | 125,950 | 218 | 3,840,568 | 17,617 | 30.5x | Fast stylized lifestyle/cinematic pacing |
| 8 | `@niklaschristl` | Global · Filmmaking / FPV (350K YT) | 8,683 | 12 | 71,545 | 5,962 | 8.2x | Moody atmospheric cinematography & visual diaries |
| 9 | `@appleuser775372558` | Small breakout account | 1,244 | 64 | 327,637 | 5,119 | 263.4x | Dialogue-hook Hardtekk slowed+reverb superhero edits |

*(Verification note: `@trago` and `@pukatz` were also queried live via `api-anything` and excluded from the active shortlist after live verification showed `0` videos and `9` / `1` followers on TikTok.)*

### 2. Cross-Platform Live-Verified Cinematic Editors (`api-anything` YouTube)

| Creator | Channel URL | Verified Reference Video | Views | Duration | Editing Culture |
|---|---|---|---:|---:|---|
| **Forrain** | `youtube.com/channel/UCOBVdzwjgKRCUgueMbMx3aA` | `2 AM COFFEE - A short film \| Sony FX3 \| 4K` | 4,052,363 | 109s | Slow atmospheric visual minimalism |
| **Andrew Gibson YT** | `youtube.com/channel/UCE1e-5A0DKuPeXWc0JvskyQ` | `Top Gun Maverick \| Goosebumps - Travis Scott \| 4K 120fps` | 3,302,061 | 76s | High-framerate 4K 120fps AE hip-hop action sync |
| **Aplucalypse** | `youtube.com/watch?v=1ZT6yWl3LPM` | `Visuals Of Interstellar \| 4K \| Hans Zimmer` | 2,280,671 | 99s | Orchestral cinematography showcase |
| **Jemartob** | `youtube.com/channel/UCxY0v3OtUS6bgerxsG4DRZA` | `[4K] Oppenheimer「Edit」(Shadows)` | 1,143,967 | 32s | Dark dramatic AE character intensity |
| **The Meaning of Cinema** | `youtube.com/channel/UCzEOy_OYPqH-OiNLpYZ5Ijg` | `Every Living Breathing Moment (of Cinema)` (200+ clips) | 253,552 | 106s | Hyper-montage thematic cinema celebration |
| **VulpezEdits** | `youtube.com/watch?v=0Kim77YDaCY` | `Tengen Vs Gyutaro - Sound Redesign [Demon Slayer]` | 143,925 | 25s | Dedicated SFX & sound-design-first impact editing |

---

## B. Verified Reference Collection (Live-Pulled TikTok Cohort)

All 7 live-pulled TikTok videos are stored in `cineforge/intelligence/tiktok_research/videos/` with immutable raw metadata in `metadata/` and manifest logs in `manifests/acquisition_manifest.jsonl`.

| Ref ID | Creator | Duration | Views | Likes (Rate) | Shares (Rate) | Saves | Comments | Save:Share Ratio | Tier | Source URL |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `ttref_a1084aa51385` | `@valefilmscut` | 33s | 1,800,000 | 304,000 (16.9%) | 59,100 (3.28%) | 18,839 | 263 | 0.32 : 1 (Share-led) | `exceptional` | `tiktok.com/@valefilmscut/video/7609060565100530966` |
| `ttref_05e74e499683` | `@valefilmscut` | 55s | 239,400 | 51,100 (21.3%) | 5,412 (2.26%) | 6,068 | 169 | 1.12 : 1 (Balanced) | `exceptional` | `tiktok.com/@valefilmscut/video/7706582028216585505` |
| `ttref_4500a1e2e2e8` | `@valefilmscut` | 35s | 272,000 | 51,100 (18.8%) | 5,818 (2.14%) | 4,648 | 134 | 0.80 : 1 (Share-led) | `exceptional` | `tiktok.com/@valefilmscut/video/7709166632634993952` |
| `ttref_3798a771912f` | `@captainevenn` | 17s | 4,500,000 | 796,800 (17.7%) | 36,100 (0.80%) | 108,218 | 5,729 | 3.00 : 1 (Save/Debate-led) | `above_average` | `tiktok.com/@captainevenn/video/7700866345151450388` |
| `ttref_36495350c1ce` | `@appleuser775372558` | 17s | 601,000 | 90,500 (15.1%) | 3,269 (0.54%) | 14,060 | 1,114 | 4.30 : 1 (Save-led) | `above_average` | `tiktok.com/@appleuser775372558/video/7679939404240112927` |
| `ttref_2850fcc781b8` | `@dxntvx` | 14s | 1,200,000 | 182,700 (15.2%) | 3,546 (0.30%) | 28,713 | 787 | 8.10 : 1 (Save-led) | `above_average` | `tiktok.com/@dxntvx/video/7696447380673137953` |
| `ttref_cc2712184e93` | `@valefilmscut` | 41s | 4,500,000 | 453,100 (10.1%) | 30,700 (0.68%) | 40,695 | 578 | 1.33 : 1 (Reach-broad) | `average` | `tiktok.com/@valefilmscut/video/7683259448147660064` |

---

## C. Comparative Editing Analysis (Observed Facts vs. Interpretations)

### 1. Three Distinct Audience-Response Architectures (Empirically Observed)

| Architecture | Observed Duration | Observed Representatives | Dominant Behavioral Signal | Evidence |
|---|---:|---|---|---|
| **Kinetic / Impact Architecture** | 14s – 17s | `@dxntvx`, `@appleuser775372558`, `@captainevenn` | **Saves** (3.0x – 8.1x higher than shares) | Viewers bookmark short, punchy beat-driven edits (`14s–17s`) for loop replay, aesthetic admiration, and editing reference (`28.7K`–`108.2K` saves), while sharing at only `0.30%–0.80%`. |
| **Emotional / Thematic Architecture** | 33s – 55s | `@valefilmscut` | **Shares & High Like Rates** (`2.14%–3.28%` share rate; `16.9%–21.3%` likes) | Longer thematic essays/montages (*Female Friendship*, *Christmas in Disney*, *007/Batman duality*) convert viewers into social transmitters — sharing the edit to friends who share the identity or memory (`59.1K` shares on `1.8M` views). |
| **Provocation / Character-Debate Architecture** | 17s – 32s | `@captainevenn`, `@appleuser775372558` | **Comments** (`1,114` – `5,729`) | Opening with an iconic line (`"Stay down, final warning"`) or evaluative thesis (`"greates villain of all time?"`) triggers `5x–22x` more comments than purely appreciative captions (`263` comments on `1.8M` views). |

### 2. Contradictory Approaches Between Successful Editors (No Single Formula)

1. **Runtime Tension (`14s` vs `55s`–`109s`):**
   - `@dxntvx` (`14s`) and `@captainevenn` (`17s`) compress an entire adrenaline surge into one musical drop — zero setup fat.
   - `@valefilmscut` (`55s`), `Aplucalypse` (`99s`), and `Forrain` (`109s`) deliberately hold longer visual phrases so nostalgia, awe, or melancholy can accumulate.
   - **Why both work:** Short duration amplifies kinetic shock and loop completion; extended duration is mandatory when the target emotion is nostalgia, grief, or thematic accumulation.
2. **Effects Complexity vs. Invisible Restraint:**
   - `@rdylt09`, `@jemartob`, and `Andrew Gibson YT` (`4K 120fps`, After Effects CC/Twixtor/glitches) build visual signature through hyper-polished technical rendering and frame interpolation.
   - `@valefilmscut` and `Aplucalypse` rely on shot selection, thematic juxtaposition, and music-to-emotion alignment rather than heavy motion-graphics overlays.
   - **Key finding:** Technical complexity enhances *admiration* and *saves*, while editorial restraint and emotional juxtaposition enhance *shares* and *lasting memory*.
3. **Popular Reach vs. Deep Resonance (Same Creator Controlled Comparison):**
   - On `@valefilmscut`'s own channel, *The Greatest Showman* (`4.5M` views) reached `18.8x` more viewers than *Christmas in Disney* (`239.4K` views), yet achieved **less than half the engagement rate** (`11.7%` vs `26.2%`) and **less than one-third the share rate** (`0.68%` vs `2.26%`).
   - **Interpretation:** Algorithmic broad distribution dilutes engagement ratios; CINEFORGE must never treat raw view count as proof of superior craft.
4. **Music Role — Dominant Beat Grid vs. Sound Redesign vs. Emotional Score:**
   - Hardtekk/hip-hop editors (`@dxntvx`, `@appleuser775372558`, `Andrew Gibson YT`) treat the percussive bass transient as the structural skeleton.
   - `VulpezEdits` treats *diegetic sound redesign* (impacts, blade whooshes, sub-drops) as the primary driver of visceral weight.
   - `@valefilmscut` (`Have Yourself A Merry Little Christmas`) and `Aplucalypse` (`Hans Zimmer`) let melodic phrasing and emotional swell govern cut timing rather than rigid transient snapping.

---

## D. Research Limitations & Data Integrity Accounting (Section 10)

1. **Sample Scale vs. Target Scope:** Live session captured **9 active verified TikTok creators** (plus 2 checked & excluded), **6 cross-platform YouTube editors**, and **14 verified live videos** (`7` TikTok + `7` full-metadata YouTube). Reaching `100–150` TikTok videos requires staggered multi-day sessions because public DuckDuckGo link discovery throttled after ~15 rapid `site:tiktok.com` queries and TikTok returned login walls on 2 individual URLs (`7710293665658326305`, `7698901506052869409`).
2. **Media Downloads & Frame-Accurate Timestamps:** No third-party TikTok `.mp4` files were downloaded without explicit authorization (`acquisition_status=metadata_only`; `yt-dlp` on TikTok also requires `curl-cffi` once authorized). Consequently, shot-level frame timestamps are **not fabricated** — all principles derived from metadata/cross-creator patterns carry explicit validation status (`OBSERVED` / `PROPOSED` / `NEEDS_MORE_RESEARCH`) until authorized media handoff (`PySceneDetect` + `FFmpeg` + `VideoRAG`) verifies exact millisecond cut timings.
3. **Comments Access:** Official TikTok Research API comment endpoints require approved non-profit/academic credentials (`TIKTOK_RESEARCH_ACCESS_TOKEN` unset). Quantitative behavioral signals (`likes`, `shares`, `saves`, `comments` counts) are verified live, while qualitative comment text requires authorized Research/Business API access or user comment exports in future sessions.


---

## E. Frame-Accurate 90-MP4 Empirical Deconstruction (`v2.0` — FFmpeg `scdet` + WAV RMS + VideoRAG)

- **Dataset Analyzed:** `90/90` downloaded Top-10 viral TikTok MP4s across `9` elite creators (`268.29 MB`, `0` analysis errors, `285.7s` runtime; full JSON at `runs/all-90-analysis/master_90_analysis.json`, individual handoffs in `cineforge/intelligence/tiktok_research/metadata/*.analysis_handoff.json`).
- **Global Medians Across 90 Mega-Viral Edits:** Runtime **`18.55s`**, Shots **`17.0`**, Cutting Rate **`50.8 cuts/min`**, Median Shot **`0.70s`**, Opening Shot **`2.69s`**, Ending Shot **`1.79s`**, Pacing StdDev **`1.11s`**, Frame Rate **`59.0 fps`**, Beat Sync **`64.0%`**, Musical Energy Drop Present **`89/90` (`98.9%`)**.

### 1. Real Creator Craft Signatures (Sorted by Cutting Speed)

| Creator | Avg Likes/Vid (Channel) | Med Runtime | Med Cuts/Min | Med Shot | Med Opening | Med Ending | Pacing StdDev | Med FPS | Top Resolution | Mean Beat Sync | Drops (`Antic.`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| `@aditonya` | 116,090 | 14.5s | **94.0** | 0.54s | 1.98s | 0.86s | 0.57s | 60 | `1080x1080` | 61.8% | 10/10 (2) |
| `@gonjutsu` | 101,336 | 12.7s | **87.8** | 0.55s | 1.67s | 0.66s | 0.57s | 60 | `1080x1080` | **75.8%** | 10/10 (2) |
| `@sae.tsh1` | 632,498 | 20.4s | 61.5 | 0.80s | 1.70s | 1.82s | 0.69s | 30 | `1080x1080` | 53.1% | 10/10 (3) |
| `@cooleditboy` | 273,529 | 21.4s | 56.2 | 0.50s | 3.30s | 2.54s | 1.25s | 59 | `1080x1080` | 53.7% | 10/10 (3) |
| `@rafa_martinez0297` | 97,837 | 17.3s | 52.4 | 0.80s | 3.56s | 0.87s | 0.87s | 60 | `1080x1352` | **79.7%** | 10/10 (**4**) |
| `@va1tedits` | 202,135 | 17.7s | 46.2 | 0.75s | 3.97s | 2.90s | 1.18s | 30 | `720x720` | 63.5% | 10/10 (3) |
| `@slaxeditz` | 147,753 | 17.6s | 42.8 | 0.68s | **6.35s** | 0.93s | 1.54s | 30 | `720x720` | 58.6% | 9/10 (1) |
| `@areqaep` | **1,666,303** | **58.4s** | 42.6 | 0.59s | **6.99s** | **4.54s** | **2.23s** | **24** | **`1920x1080`** | 55.8% | 10/10 (2) |
| `@twinko_vfx` | 145,410 | 30.0s | **20.4** | **2.47s** | **4.53s** | **3.48s** | **2.37s** | 60 | `1080x1080` | 55.4% | 10/10 (**4**) |

### 2. Five Major Empirical Discoveries From 90 Real MP4s

1. **Dynamic Pacing Contrast Is the #1 Universal Technique (`70/90` = `77.8%` across all 9 creators):** Paired with high-energy micro-cut clusters (`<= 0.65s` in `69/90` = `76.7%`). Even slow-pacing VFX editors (`@twinko_vfx`, `20.4 cpm`) maintain extreme pacing contrast (`stddev = 2.37s`).
2. **Myth Busted — Long Opening Buildup Beats Frantic 1s Hooks for Peak Cinema:** `58.9%` of the 90 mega-viral edits held their opening shot LONGER than `2.2s` (global median **`2.69s`**). The two highest-viewed individual edits in the dataset opened with patient setups: `@areqaep` #1 (`240.7M` views, `7532971668369657110`) held **`0.000s -> 22.064s`** directly into the **`21.890s`** drop before cutting to `0.417s` + `0.167s`; `@sae.tsh1` #1 (`158.7M` views, `7514668019105139999`) held **`0.000s -> 4.100s`** directly into the **`4.148s`** drop.
3. **Newly Discovered Micro-Technique — Single-Frame (`0.033s`) Impact Flash Pivot:** Measured independently in `@sae.tsh1` (`158.7M` views, `4.100s -> 4.133s`), `@slaxeditz` (`6.3M` views, `9.196s` drop -> `0.034s`), `@twinko_vfx` (`13.9M` views, `2.517s -> 2.533s`), and `@va1tedits` (`5.5M` views, `0.633s -> 0.667s`) — a 1–2 frame high-contrast flash marks the exact pivot into a beat drop or transition.
4. **Two Clear Ending Doctrines (`55.6%` Hold vs. `44.4%` Snap-Loop):** Short loop editors (`@gonjutsu` `0.66s`, `@aditonya` `0.86s`, `@rafa_martinez0297` `0.87s`, `@slaxeditz` `0.93s`) snap back into Frame 1; cinema/emotional/VFX editors (`@areqaep` `4.54s`, `@twinko_vfx` `3.48s`, `@va1tedits` `2.90s`, `@cooleditboy` `2.54s`, `@sae.tsh1` `1.82s`) hold the final image to land emotionally.
5. **Framing & Frame-Rate Law (Zero Full-9:16 Vertical Cropping):** `7/9` elite editors deliver square (`1080x1080` or `720x720`), `@rafa_martinez0297` uses `1080x1352` (`4:5`), and `@areqaep` delivers native **`24fps` `1920x1080` widescreen cinema** — proving elite movie editors refuse to butcher film composition into cramped 9:16 vertical crops.

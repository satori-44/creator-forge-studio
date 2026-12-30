# Reference: VideoRAG Integration

- **Repository:** `https://github.com/HKUDS/VideoRAG`
- **Role in CINEFORGE:** Contextual video understanding, multimodal indexing, and cross-video retrieval (`cineforge/engine/reference_analysis/videorag/`).

## Architecture Notes
- VideoRAG segments long and medium videos into ~30-second contextual chunks with rough and fine frame sampling, generates visual descriptions and speech transcripts, and builds a searchable knowledge graph across reference videos.
- **Critical Correction for CINEFORGE:** 30-second contextual segments are too coarse for editing craft. Always combine VideoRAG segment IDs (`seg_XXXX`) with frame-accurate shot IDs (`shot_XXXX`) produced by PySceneDetect + FFmpeg.

## Commercial Licensing Warning
- Upstream VideoRAG defaults to Meta's **ImageBind** encoder, which carries a **non-commercial license (CC-BY-NC 4.0)**.
- In CINEFORGE commercial mode (`commercial_mode=True`), the `VideoRAGAdapter` **refuses** to initialize with ImageBind and requires a commercially compatible encoder (`siglip-so400m-apache2`, `openclip-vit-h-mit`, or `local-heuristic-commercial`).
- Non-commercial academic/internal research runs must explicitly set `commercial_mode=False` and log the license constraint in provenance metadata.

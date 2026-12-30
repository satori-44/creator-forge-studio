# Reference: Comparative Research Methodology

## 1. Avoiding Selection Bias
Searching a single viral hashtag and downloading the top 100 videos creates a biased, echo-chamber dataset. CINEFORGE uses:
- **18 independent editing niches** with multi-axis query expansion (terminology, music genre, film genre, character role, technique, sound ID).
- **Comparative cohorts** in every batch: exceptional, ordinary, weak, experimental, and emerging-creator edits.

## 2. Dual Ranking Model
- **Creator Ranking** measures *consistency* across an editor's portfolio (median normalized edit score, top-quartile hit rate, cohort breadth, creative/storytelling consistency) rather than raw follower count.
- **Edit Ranking** prioritizes individual edits via configurable weights (default: 20% reach-normalized engagement, 20% share rate, 15% comment rate, 20% creative editing quality, 15% storytelling quality, 10% musical synchronization).
- Weights are research prioritization parameters subject to empirical calibration, never claimed as a viral prediction formula.

## 3. Comparative Lift for Pattern Discovery
A technique observed in 80% of exceptional edits AND 75% of weak edits has low discriminative lift and is flagged as a **baseline convention or false positive**, not a differentiating principle. Patterns require:
- Positive lift (`exceptional_rate - weak_rate`) above threshold.
- Representation across multiple independent creators (`independent_creator_count >= 2`).
- Corroborating audience comment signals where available, with explicit contradiction tracking.

## 4. Benchmark Validation
Every proposed principle is tested on held-out unseen movie-and-music benchmark pairs across storytelling, music sync, shot selection, human preference, cross-genre generalization, and regression safety before reaching `APPROVED` and `VERSIONED_KNOWLEDGE`.

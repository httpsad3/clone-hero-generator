"""
Difficulty-level generation for Clone Hero charts.

Takes the full "Expert" chart (all 5 lanes) produced by mapper.py and
derives two easier difficulty variants:

Easy
────
- Only lanes 0 (Green), 1 (Red), 2 (Yellow) are kept.
- All chords are broken: only the lowest-lane note of a chord is kept.
- Density is reduced to 1 note out of every 3 (keeps note at indices 0, 3, 6 …).
- Sustains shorter than 1 second (in ticks) are converted to taps.

Medium
──────
- Lanes 0–3 (Green, Red, Yellow, Blue) are kept; Orange is remapped to Blue.
- Chords are capped at 2 notes; the two with the lowest lane numbers survive.
- Density is reduced to 2 notes out of every 3 (drops every third note).
- Sustains are kept as-is.

Both outputs are lists of the same chart-note dicts used by mapper.py and
consumed by builder.py.
"""

import logging

logger = logging.getLogger(__name__)

# Lane ranges per difficulty
_EASY_LANES = {0, 1, 2}
_MEDIUM_LANES = {0, 1, 2, 3}

# Minimum sustain duration (ticks) for Easy; shorter sustains become taps.
# At 120 BPM with resolution=192: 1 second = 192*120/60 = 384 ticks
def _min_sustain_ticks(resolution: int, bpm: float) -> int:
    return round(resolution * bpm / 60.0)


def generate_easy(expert_notes: list[dict], bpm: float, resolution: int = 192) -> list[dict]:
    """
    Derive the Easy difficulty chart from the Expert note list.

    Args:
        expert_notes: Full list of chart note dicts (from mapper.py).
        bpm:          Tempo in BPM (used to compute minimum sustain threshold).
        resolution:   Ticks per beat (default 192).

    Returns:
        Filtered and thinned list of chart note dicts for Easy difficulty.
    """
    logger.info("Generating Easy difficulty from %d expert notes…", len(expert_notes))

    min_sustain = _min_sustain_ticks(resolution, bpm)

    # ── Step 1: keep only Easy lanes; remap nothing (out-of-range = drop) ──
    filtered = [n for n in expert_notes if n["lane"] in _EASY_LANES]
    logger.info("After lane filter (0-2): %d notes", len(filtered))

    # ── Step 2: break chords — keep lowest lane at each tick ──────────────
    tick_map: dict[int, dict] = {}
    for note in filtered:
        tick = note["tick"]
        if tick not in tick_map or note["lane"] < tick_map[tick]["lane"]:
            tick_map[tick] = note
    no_chords = sorted(tick_map.values(), key=lambda n: n["tick"])
    logger.info("After chord reduction: %d notes", len(no_chords))

    # ── Step 3: thin to 1-of-3 density ────────────────────────────────────
    thinned = [note for i, note in enumerate(no_chords) if i % 3 == 0]
    logger.info("After 1-of-3 thinning: %d notes", len(thinned))

    # ── Step 4: remove short sustains ─────────────────────────────────────
    easy_notes = []
    for note in thinned:
        n = dict(note)
        if n["duration"] > 0 and n["duration"] < min_sustain:
            n["duration"] = 0  # convert to tap
        easy_notes.append(n)

    logger.info("Easy difficulty: %d final notes (min sustain threshold: %d ticks)", len(easy_notes), min_sustain)
    return easy_notes


def generate_medium(expert_notes: list[dict], bpm: float, resolution: int = 192) -> list[dict]:
    """
    Derive the Medium difficulty chart from the Expert note list.

    Args:
        expert_notes: Full list of chart note dicts (from mapper.py).
        bpm:          Tempo in BPM (not used for sustain here, kept for symmetry).
        resolution:   Ticks per beat (default 192).

    Returns:
        Filtered and thinned list of chart note dicts for Medium difficulty.
    """
    logger.info("Generating Medium difficulty from %d expert notes…", len(expert_notes))

    # ── Step 1: remap lane 4 (Orange) → lane 3 (Blue); drop nothing else ──
    remapped = []
    for note in expert_notes:
        n = dict(note)
        if n["lane"] == 4:
            n["lane"] = 3  # fold Orange into Blue
        remapped.append(n)

    # Keep only medium-range lanes (all should be 0-3 after remapping)
    filtered = [n for n in remapped if n["lane"] in _MEDIUM_LANES]
    logger.info("After lane filter/remap (0-3): %d notes", len(filtered))

    # ── Deduplicate (tick, lane) pairs created by the Orange→Blue remap ───
    # A tick may now have two notes on lane 3: one originally there and one
    # remapped from lane 4. Keep the one with the greater duration.
    dedup: dict[tuple[int, int], dict] = {}
    for note in filtered:
        key = (note["tick"], note["lane"])
        if key not in dedup or note["duration"] > dedup[key]["duration"]:
            dedup[key] = note
    filtered = sorted(dedup.values(), key=lambda n: (n["tick"], n["lane"]))
    logger.info("After (tick, lane) deduplication: %d notes", len(filtered))

    # ── Step 2: cap chords at 2 notes per tick (keep two lowest lanes) ────
    from collections import defaultdict
    tick_groups: dict[int, list[dict]] = defaultdict(list)
    for note in filtered:
        tick_groups[note["tick"]].append(note)

    capped: list[dict] = []
    for tick in sorted(tick_groups.keys()):
        group = sorted(tick_groups[tick], key=lambda n: n["lane"])
        # Keep at most the 2 notes with the smallest lane indices
        capped.extend(group[:2])

    logger.info("After 2-note chord cap: %d notes", len(capped))

    # ── Step 3: thin to 2-of-3 density ────────────────────────────────────
    # Group notes back by tick index (each tick = one "beat event")
    unique_ticks = sorted(set(n["tick"] for n in capped))
    kept_ticks = {tick for i, tick in enumerate(unique_ticks) if (i % 3) != 2}

    medium_notes = [n for n in capped if n["tick"] in kept_ticks]
    logger.info("Medium difficulty: %d final notes (2-of-3 thinning applied)", len(medium_notes))

    return medium_notes

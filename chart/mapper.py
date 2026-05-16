"""
MIDI-to-Clone-Hero lane mapper.

Converts a list of raw note events (pitch + timing in seconds) into a list of
Clone Hero chart notes with 5 lanes (Green=0, Red=1, Yellow=2, Blue=3, Orange=4)
and tick-based timing.

Lane assignment strategy
────────────────────────
1.  Find the min and max MIDI pitch across all detected notes.
2.  Divide that range evenly into 5 bands; each band maps to one lane.
    The lowest band → Green (0), the highest → Orange (4).
3.  When two or more notes overlap in time they form a chord.  Chord notes are
    mapped to adjacent lanes (sorted by pitch) to keep them playable.
4.  Notes whose duration exceeds SUSTAIN_THRESHOLD_S are stored as sustain
    notes (duration > 0 ticks); shorter ones are stored as taps (duration = 0).

Tick conversion
───────────────
    tick = round(time_in_seconds × bpm / 60 × resolution)

The resolution (ticks per beat) is 192 as required by Clone Hero.
"""

import logging

import numpy as np

logger = logging.getLogger(__name__)

RESOLUTION = 192          # ticks per beat — Clone Hero standard
SUSTAIN_THRESHOLD_S = 0.5 # notes longer than this become sustain notes
CHORD_GAP_S = 0.05        # notes starting within this window are treated as simultaneous

# Lane index → colour name (for logging)
LANE_NAMES = {0: "Green", 1: "Red", 2: "Yellow", 3: "Blue", 4: "Orange"}


def map_notes_to_lanes(notes: list[dict], bpm: float) -> list[dict]:
    """
    Convert Basic Pitch note events to Clone Hero chart notes.

    Args:
        notes: List of note dicts from analyzer.py, each with:
               pitch (int), start_time (float), end_time (float), amplitude (float).
        bpm:   Tempo in beats per minute used for tick conversion.

    Returns:
        Sorted list of chart note dicts:
            - "tick"     (int):   note position in ticks
            - "lane"     (int):   0–4 (Green … Orange)
            - "duration" (int):   sustain length in ticks (0 = tap)
            - "start_time" (float): original onset in seconds (kept for debugging)
    """
    if not notes:
        logger.warning("No notes provided to mapper; returning empty chart.")
        return []

    # ── Vectorised extraction ──────────────────────────────────────────────
    pitches     = np.array([n["pitch"]      for n in notes], dtype=np.int32)
    start_times = np.array([n["start_time"] for n in notes], dtype=np.float64)
    end_times   = np.array([n["end_time"]   for n in notes], dtype=np.float64)

    pitch_min = int(pitches.min())
    pitch_max = int(pitches.max())

    logger.info(
        "Mapping %d notes | pitch range: %d–%d | BPM: %.2f | resolution: %d",
        len(notes), pitch_min, pitch_max, bpm, RESOLUTION,
    )

    band_size   = max((pitch_max - pitch_min + 1) / 5.0, 1.0)
    tick_factor = bpm / 60.0 * RESOLUTION  # precomputed scalar reused everywhere

    # ── Vectorised pitch → lane (all notes at once) ───────────────────────
    base_lanes = np.minimum(
        ((pitches - pitch_min) / band_size).astype(np.int32), 4
    )

    # ── Vectorised tick and duration computation ───────────────────────────
    start_ticks    = np.round(start_times * tick_factor).astype(np.int64)
    duration_s     = end_times - start_times
    duration_ticks = np.where(
        duration_s >= SUSTAIN_THRESHOLD_S,
        np.round(duration_s * tick_factor).astype(np.int64),
        0,
    )

    # ── Chord grouping via numpy boundary detection ───────────────────────
    sort_idx     = np.argsort(start_times, kind="stable")
    sorted_start = start_times[sort_idx]

    # Group boundaries: wherever the gap between consecutive notes exceeds CHORD_GAP_S
    gaps              = np.diff(sorted_start)
    boundary_positions = np.flatnonzero(gaps > CHORD_GAP_S) + 1
    group_starts      = np.concatenate([[0], boundary_positions])
    group_ends        = np.concatenate([boundary_positions, [len(notes)]])

    n_groups = len(group_starts)
    n_single = int(np.sum(group_ends - group_starts == 1))
    logger.info(
        "Grouped into %d events (%d single, %d chords)",
        n_groups, n_single, n_groups - n_single,
    )

    # ── Build chart notes ─────────────────────────────────────────────────
    chart_notes: list[dict] = []
    lane_counts = np.zeros(5, dtype=np.int64)

    for gs, ge in zip(group_starts, group_ends):
        indices         = sort_idx[gs:ge]
        tick            = int(start_ticks[indices[0]])
        group_start_time = float(start_times[indices[0]])

        if ge - gs == 1:
            # Single note — no collision possible
            idx  = indices[0]
            lane = int(base_lanes[idx])
            chart_notes.append({
                "tick":       tick,
                "lane":       lane,
                "duration":   int(duration_ticks[idx]),
                "start_time": group_start_time,
            })
            lane_counts[lane] += 1

        else:
            # Chord: sort members by pitch so adjacent lanes remain tonal
            chord_pitches = pitches[indices]
            pitch_order   = np.argsort(chord_pitches, kind="stable")
            chord_indices = indices[pitch_order]

            assigned_lanes: set[int] = set()
            for idx in chord_indices:
                lane = int(base_lanes[idx])
                # Shift up until free or capped at 4; terminates because lane < 4 is the bound
                while lane in assigned_lanes and lane < 4:
                    lane += 1
                assigned_lanes.add(lane)
                chart_notes.append({
                    "tick":       tick,
                    "lane":       lane,
                    "duration":   int(duration_ticks[idx]),
                    "start_time": group_start_time,
                })
                lane_counts[lane] += 1

    chart_notes.sort(key=lambda n: (n["tick"], n["lane"]))

    for lane_idx, count in enumerate(lane_counts):
        logger.info("  Lane %d (%s): %d notes", lane_idx, LANE_NAMES[lane_idx], int(count))
    logger.info("Total chart notes after mapping: %d", len(chart_notes))

    return chart_notes

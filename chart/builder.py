"""
Clone Hero .chart file builder.

Writes a standards-compliant notes.chart file from metadata, BPM data, and
difficulty note lists.

File structure
──────────────
    [Song]         – song metadata header
    [SyncTrack]    – BPM and time-signature events
    [EasySingle]   – note events for Easy difficulty
    [MediumSingle] – note events for Medium difficulty

Ticks per beat: 192 (Clone Hero standard resolution).
BPM values in the file are stored as integers × 1000
(e.g., 120.00 BPM → 120000).
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

RESOLUTION = 192


def build_chart(
    output_path: Path,
    metadata: dict,
    bpm: float,
    beats: list[float],
    easy_notes: list[dict],
    medium_notes: list[dict],
) -> None:
    """
    Write a notes.chart file to *output_path*.

    Args:
        output_path:    Destination file (e.g., output_dir/notes.chart).
        metadata:       Dict with title, artist, album, genre, year.
        bpm:            Detected tempo in BPM.
        beats:          List of beat timestamps in seconds (from bpm.py).
                        Used to insert BPM-change events in the SyncTrack.
        easy_notes:     Note list for EasySingle section.
        medium_notes:   Note list for MediumSingle section.
    """
    logger.info(
        "Building notes.chart: Easy=%d notes, Medium=%d notes, BPM=%.2f",
        len(easy_notes),
        len(medium_notes),
        bpm,
    )

    lines: list[str] = []

    lines += _build_song_section(metadata)
    lines += _build_sync_track(bpm, beats)
    lines += _build_note_section("EasySingle", easy_notes)
    lines += _build_note_section("MediumSingle", medium_notes)

    chart_text = "\n".join(lines) + "\n"

    try:
        output_path.write_text(chart_text, encoding="utf-8")
        logger.info("notes.chart written to: %s (%d lines)", output_path, len(lines))
    except OSError as exc:
        logger.error("Failed to write notes.chart: %s", exc, exc_info=True)
        raise


def _build_song_section(metadata: dict) -> list[str]:
    """Return the [Song] header lines."""
    title = _escape(metadata.get("title", "Unknown"))
    artist = _escape(metadata.get("artist", "Unknown Artist"))
    album = _escape(metadata.get("album", "Unknown Album"))
    genre = _escape(metadata.get("genre", "Unknown"))
    year = metadata.get("year", "0000")

    return [
        "[Song]",
        "{",
        f'  Name = "{title}"',
        f'  Artist = "{artist}"',
        f'  Album = "{album}"',
        f'  Genre = "{genre}"',
        f'  Year = ", {year}"',
        f"  Offset = 0",
        f"  Resolution = {RESOLUTION}",
        '  Player2 = bass',
        '  Difficulty = 0',
        '  PreviewStart = 0',
        '  PreviewEnd = 0',
        '  Charter = "auto-generated"',
        '  MusicStream = "song.ogg"',
        "}",
        "",
    ]


def _build_sync_track(bpm: float, beats: list[float]) -> list[str]:
    """
    Return [SyncTrack] lines with BPM and time-signature events.

    A TS (time-signature) 4 event is placed at tick 0.
    If a non-empty beats list is provided, we compute the inter-beat tempo
    for each pair of consecutive beats and insert BPM change events.
    Otherwise a single constant BPM event at tick 0 is emitted.
    """
    lines = ["[SyncTrack]", "{"]

    # Time signature at the start
    lines.append("  0 = TS 4")

    if beats and len(beats) >= 2:
        # Insert a BPM change event at each beat where the tempo differs
        # from the previous event by more than 0.5 BPM (avoids noise).
        prev_bpm_int = -1

        for i in range(len(beats) - 1):
            dt = beats[i + 1] - beats[i]
            if dt <= 0:
                continue
            local_bpm = 60.0 / dt
            local_bpm_int = round(round(local_bpm, 2) * 1000)

            tick = _seconds_to_ticks(beats[i], bpm)

            if local_bpm_int != prev_bpm_int:
                lines.append(f"  {tick} = B {local_bpm_int}")
                prev_bpm_int = local_bpm_int

        # Ensure there is always a BPM event at tick 0
        if not any("0 = B " in l for l in lines):
            bpm_int = round(round(bpm, 2) * 1000)
            lines.insert(2, f"  0 = B {bpm_int}")
    else:
        # No beat data: just emit the global BPM at tick 0
        bpm_int = round(round(bpm, 2) * 1000)
        lines.append(f"  0 = B {bpm_int}")

    lines += ["}", ""]
    return lines


def _deduplicate_notes(section_name: str, notes: list[dict]) -> list[dict]:
    """
    Remove notes that share the same (tick, lane), keeping the longest duration.

    Clone Hero rejects charts with duplicate frets at the same tick.
    """
    best: dict[tuple[int, int], dict] = {}
    for note in notes:
        key = (note["tick"], note["lane"])
        if key not in best or note.get("duration", 0) > best[key].get("duration", 0):
            best[key] = note

    dropped = len(notes) - len(best)
    if dropped:
        logger.warning(
            "[%s] Removed %d duplicate (tick, lane) note(s) before serialisation.",
            section_name, dropped,
        )
    return sorted(best.values(), key=lambda n: (n["tick"], n["lane"]))


def _build_note_section(section_name: str, notes: list[dict]) -> list[str]:
    """
    Return the lines for a single difficulty section (e.g., [EasySingle]).

    Each note becomes: ``tick = N lane duration``
    """
    notes = _deduplicate_notes(section_name, notes)
    lines = [f"[{section_name}]", "{"]

    if not notes:
        logger.warning("Section [%s] has no notes.", section_name)
        lines.append("}")
        lines.append("")
        return lines

    for note in notes:
        tick = note["tick"]
        lane = note["lane"]
        duration = note.get("duration", 0)
        lines.append(f"  {tick} = N {lane} {duration}")

    lines += ["}", ""]
    return lines


def _seconds_to_ticks(seconds: float, bpm: float) -> int:
    """Convert a timestamp in seconds to an integer tick value."""
    return round(seconds * bpm / 60.0 * RESOLUTION)


def _escape(text: str) -> str:
    """Escape double-quotes and backslashes in a string for the .chart format."""
    return text.replace("\\", "\\\\").replace('"', '\\"')

"""
Note detection using Spotify's Basic Pitch model.

Analyzes a guitar (or full-mix) audio file and returns a list of detected
notes, each described by its pitch (MIDI number), start time, end time, and
amplitude.  This data is later mapped to Clone Hero lanes by mapper.py.
"""

import logging
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def analyze_notes(audio_path: Path) -> list[dict]:
    """
    Run Basic Pitch on *audio_path* and return a list of detected note events.

    Each note is represented as a dict:
        - "pitch"      (int):   MIDI pitch number (0–127)
        - "start_time" (float): note onset in seconds
        - "end_time"   (float): note offset in seconds
        - "amplitude"  (float): note confidence/velocity (0.0–1.0)

    Args:
        audio_path: Path to the WAV file to analyze (guitar stem or full mix).

    Returns:
        List of note dicts sorted by start_time.  Empty list on failure.
    """
    logger.info("Analyzing notes with Basic Pitch from: %s", audio_path)

    try:
        # basic_pitch.inference is the main entry point for the library
        from basic_pitch.inference import predict
        from basic_pitch import ICASSP_2022_MODEL_PATH

        logger.info("Running Basic Pitch inference (this may take a moment)…")

        # predict() returns (model_output_dict, midi_data, note_events)
        # note_events is a list of (start_s, end_s, pitch_midi, amplitude, pitch_bend_array)
        _model_output, _midi_data, note_events = predict(
            str(audio_path),
            # Use the bundled ICASSP 2022 model
        )

        notes = []
        for event in note_events:
            start_time, end_time, pitch, amplitude, _pitch_bend = event
            notes.append(
                {
                    "pitch": int(pitch),
                    "start_time": float(start_time),
                    "end_time": float(end_time),
                    "amplitude": float(amplitude),
                }
            )

        # Sort by onset time so downstream code can process in order
        notes.sort(key=lambda n: n["start_time"])

        logger.info(
            "Basic Pitch detected %d notes (pitch range %d–%d)",
            len(notes),
            min(n["pitch"] for n in notes) if notes else 0,
            max(n["pitch"] for n in notes) if notes else 0,
        )
        return notes

    except ImportError:
        logger.error(
            "basic-pitch is not installed. Run: pip install basic-pitch",
            exc_info=True,
        )
        return []

    except Exception as exc:
        logger.error("Note analysis failed for %s: %s", audio_path, exc, exc_info=True)
        return []

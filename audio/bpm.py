"""
BPM and beat detection using librosa.

Analyzes an audio file to extract the tempo (BPM) and the positions of each
beat, which are used to convert note timestamps (seconds) into chart ticks.
"""

import logging
from pathlib import Path
from typing import Optional

import librosa
import numpy as np

logger = logging.getLogger(__name__)


def detect_bpm_and_beats(
    audio_path: Path,
    reference_bpm: Optional[float] = None,
) -> dict:
    """
    Detect tempo and beat positions from an audio file using librosa.

    Uses librosa's beat tracking algorithm to find the global BPM and the
    timestamp of each beat. If a reference BPM from MusicBrainz is provided,
    it is logged for comparison but the detected value is authoritative.

    Args:
        audio_path: Path to the WAV (or any audio) file to analyze.
        reference_bpm: Optional BPM value from MusicBrainz to compare against.

    Returns:
        A dict with:
            - "bpm" (float): detected tempo in beats per minute
            - "beats" (list[float]): timestamps in seconds of each beat
            - "beat_frames" (list[int]): beat positions in audio frames
    """
    logger.info("Detecting BPM and beats from: %s", audio_path)

    try:
        # Load the audio at its native sample rate; mono is sufficient for BPM
        y, sr = librosa.load(str(audio_path), sr=None, mono=True)
        logger.info("Audio loaded — sample rate: %d Hz, duration: %.2f s", sr, len(y) / sr)

        # tempo is a scalar (or 1-element array depending on librosa version)
        tempo_raw, beat_frames = librosa.beat.beat_track(y=y, sr=sr, units="frames")

        # librosa >= 0.10 returns a 1-element ndarray; flatten to scalar
        bpm = float(np.atleast_1d(tempo_raw)[0])

        # Convert frame indices to timestamps (seconds)
        beat_times = librosa.frames_to_time(beat_frames, sr=sr).tolist()

        logger.info("Detected BPM: %.2f | Beats found: %d", bpm, len(beat_times))

        if reference_bpm is not None:
            diff = abs(bpm - reference_bpm)
            logger.info(
                "MusicBrainz reference BPM: %.2f | Difference from detected: %.2f",
                reference_bpm,
                diff,
            )
            if diff > 10:
                logger.warning(
                    "Large BPM discrepancy (%.2f). Using librosa value (%.2f).",
                    diff,
                    bpm,
                )

        return {
            "bpm": bpm,
            "beats": beat_times,
            "beat_frames": beat_frames.tolist(),
        }

    except Exception as exc:
        logger.error("BPM detection failed for %s: %s", audio_path, exc, exc_info=True)
        # Fallback: return a safe default so the pipeline can continue
        logger.warning("Falling back to default BPM=120 with no beat data.")
        return {"bpm": 120.0, "beats": [], "beat_frames": []}

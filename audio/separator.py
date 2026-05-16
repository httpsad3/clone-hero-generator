"""
Stem separation using Demucs (htdemucs model).

Splits a WAV file into individual stems (drums, bass, vocals, other) and
returns the path to the "other" stem, which contains the guitar signal.
Falls back to the original audio if demucs fails or is not installed.
"""

import logging
import shutil
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

# The htdemucs model produces 4 stems; "other" carries guitar + keys
_MODEL = "htdemucs"
_GUITAR_STEM = "other"


def separate_stems(audio_path: Path, work_dir: Path) -> Path:
    """
    Run demucs on *audio_path* and return the path to the guitar (other) stem.

    Demucs is called as a subprocess so that it uses its own process and GPU
    memory independently from the rest of the pipeline.  Output is written
    under *work_dir*/separated/.

    Args:
        audio_path: Path to the input WAV file.
        work_dir:   Temporary working directory for intermediate files.

    Returns:
        Path to the extracted guitar stem WAV, or *audio_path* on failure.
    """
    sep_dir = work_dir / "separated"
    sep_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Starting stem separation with demucs model '%s' on: %s", _MODEL, audio_path)

    # Check that demucs is available before trying to invoke it
    if shutil.which("demucs") is None and not _demucs_module_available():
        logger.warning("demucs not found in PATH or as a Python module. Skipping separation.")
        return _fallback(audio_path)

    cmd = [
        "python", "-m", "demucs",
        "--two-stems", _GUITAR_STEM,   # produces <stem>.wav + no_<stem>.wav
        "-n", _MODEL,
        "--out", str(sep_dir),
        str(audio_path),
    ]

    logger.info("Running: %s", " ".join(cmd))

    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
            timeout=600,  # 10-minute limit for long tracks
        )
        logger.info("demucs stdout: %s", result.stdout[-500:] if result.stdout else "(empty)")

        # demucs writes to: sep_dir/<model>/<song_stem_name>/<stem>.wav
        song_name = audio_path.stem
        guitar_path = sep_dir / _MODEL / song_name / f"{_GUITAR_STEM}.wav"

        if not guitar_path.exists():
            logger.warning(
                "Expected stem file not found at %s. Listing separated dir:", guitar_path
            )
            for p in sep_dir.rglob("*.wav"):
                logger.warning("  Found: %s", p)
            return _fallback(audio_path)

        logger.info("Stem separation complete. Guitar stem at: %s", guitar_path)
        return guitar_path

    except subprocess.CalledProcessError as exc:
        logger.error(
            "demucs failed (exit %d):\nstdout: %s\nstderr: %s",
            exc.returncode,
            exc.stdout,
            exc.stderr,
            exc_info=True,
        )
        return _fallback(audio_path)

    except subprocess.TimeoutExpired:
        logger.error("demucs timed out after 600 s on %s.", audio_path)
        return _fallback(audio_path)

    except Exception as exc:
        logger.error("Unexpected error during stem separation: %s", exc, exc_info=True)
        return _fallback(audio_path)


def _fallback(audio_path: Path) -> Path:
    """Log a warning and return the original audio as the guitar source."""
    logger.warning(
        "Stem separation skipped. Using full mix as guitar track: %s", audio_path
    )
    return audio_path


def _demucs_module_available() -> bool:
    """Return True if demucs can be imported as a Python module."""
    try:
        import importlib
        return importlib.util.find_spec("demucs") is not None
    except Exception:
        return False

"""
Clone Hero Generator — entry point.

Scans input/ for WAV and MP3 files and runs the full pipeline for each one:
MP3 files are converted to a temporary WAV before processing; the temp file
is deleted when the pipeline finishes (success or failure).

    1. Identify the song via AcoustID fingerprinting
    2. Fetch metadata + cover art from MusicBrainz / Cover Art Archive
    3. Separate stems with demucs (guitar "other" stem)
    4. Detect notes with Basic Pitch
    5. Detect BPM + beats with librosa
    6. Map MIDI notes → 5-lane Clone Hero lanes
    7. Generate Easy and Medium difficulty variants
    8. Write notes.chart
    9. Package folder + ZIP into output/

Usage:
    python main.py

Environment variables:
    ACOUSTID_API_KEY  — required for automatic song identification
                        (get one at https://acoustid.org/login)

    Copy .env.example → .env and fill in your key before running.
"""

import logging
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# Load .env before anything else so ACOUSTID_API_KEY is available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv is optional; the env var can also be set manually

# ── Logging setup ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG,  # TODO: revert to INFO once AcoustID raw response verified
    format="%(asctime)s [%(levelname)-8s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("main")

# ── Project imports ────────────────────────────────────────────────────────────
from audio.separator import separate_stems
from audio.analyzer import analyze_notes
from audio.bpm import detect_bpm_and_beats
from metadata.identifier import identify_song
from metadata.fetcher import fetch_metadata, fetch_cover_art
from chart.mapper import map_notes_to_lanes
from chart.difficulty import generate_easy, generate_medium
from chart.builder import build_chart
from output_builder.packager import package_song

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = BASE_DIR / "output"


def process_wav(wav_path: Path) -> None:
    """
    Run the full Clone Hero generation pipeline for a single WAV file.

    Creates a temporary work directory for intermediate files that is cleaned
    up on completion (or left in place on unhandled failure for debugging).

    Args:
        wav_path: Absolute path to the input WAV file.
    """
    logger.info("=" * 70)
    logger.info("Processing: %s", wav_path.name)
    logger.info("=" * 70)

    start_time = time.monotonic()
    work_dir = Path(tempfile.mkdtemp(prefix=f"chgen_{wav_path.stem}_"))
    logger.info("Temporary work directory: %s", work_dir)

    try:
        # ── Step 1: Song identification ───────────────────────────────────
        logger.info("── Step 1/9: Song identification ──")
        identity = identify_song(wav_path)
        logger.info("Identity: '%s' by '%s' (score=%.2f)", identity["title"], identity["artist"], identity["score"])

        # ── Step 2: Fetch metadata + cover art ────────────────────────────
        logger.info("── Step 2/9: Fetching metadata ──")
        metadata = fetch_metadata(
            recording_id=identity.get("recording_id"),
            fallback_title=identity["title"],
            fallback_artist=identity["artist"],
        )

        cover_path = work_dir / "album.png"
        logger.info("── Step 2b/9: Fetching cover art ──")
        fetch_cover_art(metadata, cover_path, cover_url=identity.get("cover_url"))

        # ── Step 3: Stem separation ───────────────────────────────────────
        logger.info("── Step 3/9: Stem separation (demucs) ──")
        guitar_path = separate_stems(wav_path, work_dir)

        # ── Step 4: Note detection ────────────────────────────────────────
        logger.info("── Step 4/9: Note detection (Basic Pitch) ──")
        notes = analyze_notes(guitar_path)
        if not notes:
            logger.warning("No notes detected. Chart will be empty — skipping file.")
            return

        # ── Step 5: BPM + beat detection ──────────────────────────────────
        logger.info("── Step 5/9: BPM detection (librosa) ──")
        bpm_data = detect_bpm_and_beats(
            wav_path,
            reference_bpm=metadata.get("bpm"),
        )
        bpm = bpm_data["bpm"]
        beats = bpm_data["beats"]

        # ── Step 6: Map notes to lanes ─────────────────────────────────────
        logger.info("── Step 6/9: Mapping notes to Clone Hero lanes ──")
        expert_notes = map_notes_to_lanes(notes, bpm)
        if not expert_notes:
            logger.warning("Lane mapping produced 0 notes — skipping file.")
            return

        # ── Step 7: Generate Easy and Medium ──────────────────────────────
        logger.info("── Step 7/9: Generating difficulties ──")
        easy_notes = generate_easy(expert_notes, bpm)
        medium_notes = generate_medium(expert_notes, bpm)

        # ── Step 8: Write notes.chart ─────────────────────────────────────
        logger.info("── Step 8/9: Writing notes.chart ──")
        chart_path = work_dir / "notes.chart"
        build_chart(
            output_path=chart_path,
            metadata=metadata,
            bpm=bpm,
            beats=beats,
            easy_notes=easy_notes,
            medium_notes=medium_notes,
        )

        # ── Step 9: Package output ────────────────────────────────────────
        logger.info("── Step 9/9: Packaging output folder ──")

        # Compute song duration from the WAV file
        song_length_s = _get_audio_duration(wav_path)

        # Folder name follows the Clone Hero convention: "Artist - Title"
        folder_name = _safe_folder_name(metadata["artist"], metadata["title"])
        song_folder = OUTPUT_DIR / folder_name

        # Remove an existing folder to avoid stale files from a previous run
        if song_folder.exists():
            logger.info("Removing existing output folder: %s", song_folder)
            shutil.rmtree(song_folder)

        zip_path = package_song(
            song_folder=song_folder,
            wav_path=wav_path,
            cover_path=cover_path,
            chart_path=chart_path,
            metadata=metadata,
            song_length_s=song_length_s,
        )

        elapsed = time.monotonic() - start_time
        logger.info(
            "Done! Output folder: %s | ZIP: %s | Elapsed: %.1f s",
            song_folder,
            zip_path,
            elapsed,
        )

    except Exception as exc:
        logger.error(
            "Unhandled error while processing %s: %s",
            wav_path.name,
            exc,
            exc_info=True,
        )
        logger.error("Work directory preserved for debugging: %s", work_dir)
        return  # continue with other files

    else:
        # Clean up temp files only on success
        try:
            shutil.rmtree(work_dir)
        except Exception as exc:
            logger.warning("Could not clean up work dir %s: %s", work_dir, exc)


def _get_audio_duration(wav_path: Path) -> float:
    """Return the duration of a WAV/audio file in seconds using librosa."""
    try:
        import librosa
        duration = librosa.get_duration(path=str(wav_path))
        logger.info("Song duration: %.2f s", duration)
        return duration
    except Exception as exc:
        logger.warning("Could not determine song duration: %s", exc)
        return 0.0


def _convert_mp3_to_wav(mp3_path: Path) -> Path:
    """Convert an MP3 file to a temporary WAV using ffmpeg.

    Returns the path to the temp WAV. The caller is responsible for deleting it.

    Raises:
        RuntimeError: if ffmpeg is not found or the conversion fails.
    """
    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "ffmpeg not found in PATH. Install it to process MP3 files."
        )

    tmp_wav = Path(tempfile.mktemp(suffix=".wav", prefix=f"chgen_{mp3_path.stem}_"))
    logger.info("Converting MP3 → temp WAV: %s", tmp_wav)

    result = subprocess.run(
        ["ffmpeg", "-y", "-i", str(mp3_path), "-ar", "44100", "-ac", "2", str(tmp_wav)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg conversion failed for {mp3_path.name}:\n{result.stderr}"
        )

    return tmp_wav


def process_audio_file(audio_path: Path) -> None:
    """Process a WAV or MP3 file through the Clone Hero pipeline.

    MP3 files are converted to a temporary WAV first; the temp file is always
    deleted when processing finishes, regardless of success or failure.
    """
    suffix = audio_path.suffix.lower()

    if suffix == ".mp3":
        tmp_wav = None
        try:
            tmp_wav = _convert_mp3_to_wav(audio_path)
            process_wav(tmp_wav)
        finally:
            if tmp_wav and tmp_wav.exists():
                try:
                    tmp_wav.unlink()
                    logger.info("Deleted temp WAV: %s", tmp_wav)
                except Exception as exc:
                    logger.warning("Could not delete temp WAV %s: %s", tmp_wav, exc)
    else:
        process_wav(audio_path)


def _safe_folder_name(artist: str, title: str) -> str:
    """
    Build a filesystem-safe "Artist - Title" folder name.

    Replaces characters that are illegal on Windows/Linux/macOS with underscores
    and trims leading/trailing whitespace.
    """
    raw = f"{artist} - {title}"
    illegal = r'\/:*?"<>|'
    for ch in illegal:
        raw = raw.replace(ch, "_")
    return raw.strip()


def main() -> None:
    """Scan input/ for WAV and MP3 files and process each one."""
    INPUT_DIR.mkdir(exist_ok=True)
    OUTPUT_DIR.mkdir(exist_ok=True)

    audio_files = (
        sorted(INPUT_DIR.glob("*.wav"))
        + sorted(INPUT_DIR.glob("*.WAV"))
        + sorted(INPUT_DIR.glob("*.mp3"))
        + sorted(INPUT_DIR.glob("*.MP3"))
    )

    if not audio_files:
        logger.warning(
            "No WAV or MP3 files found in %s. Drop your audio files there and re-run.",
            INPUT_DIR,
        )
        return

    logger.info("Found %d audio file(s) to process.", len(audio_files))

    for audio_path in audio_files:
        process_audio_file(audio_path)

    logger.info("All files processed. Check the output/ directory.")


if __name__ == "__main__":
    main()

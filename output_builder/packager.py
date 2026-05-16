"""
Output packager: assembles the final Clone Hero song folder and ZIP archive.

Creates a directory named "<Artist> - <Title>" inside output/ containing:
    notes.chart   – generated chart file
    song.ogg      – audio converted from WAV via ffmpeg
    album.png     – cover art (downloaded or placeholder)
    song.ini      – metadata config read by Clone Hero

Then creates a ZIP of that folder alongside it in output/.

Requires ffmpeg to be installed and available in PATH for OGG conversion.
"""

import logging
import shutil
import subprocess
import zipfile
from pathlib import Path

logger = logging.getLogger(__name__)


def package_song(
    song_folder: Path,
    wav_path: Path,
    cover_path: Path,
    chart_path: Path,
    metadata: dict,
    song_length_s: float,
) -> Path:
    """
    Copy/convert all assets into *song_folder* and produce a ZIP archive.

    Args:
        song_folder:   Destination directory (created if not present).
        wav_path:      Original WAV file to convert to OGG.
        cover_path:    Cover art PNG to include as album.png.
        chart_path:    Generated notes.chart file.
        metadata:      Dict with title, artist, album, genre, year, bpm.
        song_length_s: Duration of the song in seconds.

    Returns:
        Path to the created ZIP archive.
    """
    song_folder.mkdir(parents=True, exist_ok=True)
    logger.info("Assembling song folder: %s", song_folder)

    # ── Convert WAV → OGG ─────────────────────────────────────────────────
    ogg_path = song_folder / "song.ogg"
    _convert_to_ogg(wav_path, ogg_path)

    # ── Copy chart ────────────────────────────────────────────────────────
    dest_chart = song_folder / "notes.chart"
    shutil.copy2(str(chart_path), str(dest_chart))
    logger.info("Copied notes.chart → %s", dest_chart)

    # ── Copy cover art ────────────────────────────────────────────────────
    dest_cover = song_folder / "album.png"
    shutil.copy2(str(cover_path), str(dest_cover))
    logger.info("Copied album art → %s", dest_cover)

    # ── Write song.ini ────────────────────────────────────────────────────
    ini_path = song_folder / "song.ini"
    _write_song_ini(ini_path, metadata, song_length_s)

    # ── Create ZIP ────────────────────────────────────────────────────────
    zip_path = song_folder.parent / f"{song_folder.name}.zip"
    _create_zip(song_folder, zip_path)

    logger.info("Packaging complete. ZIP at: %s", zip_path)
    return zip_path


def _convert_to_ogg(wav_path: Path, ogg_path: Path) -> None:
    """
    Use ffmpeg to convert *wav_path* to OGG Vorbis at *ogg_path*.

    ffmpeg is called as a subprocess.  If it fails or is not installed, the
    pipeline logs an error and leaves no OGG file (Clone Hero will still load
    the chart, just without audio).
    """
    if shutil.which("ffmpeg") is None:
        logger.error(
            "ffmpeg not found in PATH. Cannot convert to OGG. "
            "Install ffmpeg: sudo apt install ffmpeg"
        )
        return

    cmd = [
        "ffmpeg",
        "-y",                    # overwrite without prompting
        "-i", str(wav_path),
        "-c:a", "libvorbis",
        "-q:a", "6",             # quality 6 ≈ 192 kbps — good balance for games
        str(ogg_path),
    ]

    logger.info("Converting audio: %s → %s", wav_path.name, ogg_path.name)

    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
        logger.info("ffmpeg conversion succeeded. OGG size: %d bytes", ogg_path.stat().st_size)
    except subprocess.CalledProcessError as exc:
        logger.error(
            "ffmpeg failed (exit %d):\nstderr: %s", exc.returncode, exc.stderr, exc_info=True
        )
    except subprocess.TimeoutExpired:
        logger.error("ffmpeg timed out after 120 s.")
    except Exception as exc:
        logger.error("Unexpected error during OGG conversion: %s", exc, exc_info=True)


def _write_song_ini(ini_path: Path, metadata: dict, song_length_s: float) -> None:
    """
    Write a song.ini file in the format expected by Clone Hero / Moonscraper.

    Args:
        ini_path:      Destination file path.
        metadata:      Dict with title, artist, album, genre, year.
        song_length_s: Song duration in seconds (written as milliseconds).
    """
    title = metadata.get("title", "Unknown")
    artist = metadata.get("artist", "Unknown Artist")
    album = metadata.get("album", "Unknown Album")
    genre = metadata.get("genre", "Unknown")
    year = metadata.get("year", "0000")
    song_length_ms = int(song_length_s * 1000)

    # diff_easy / diff_medium are rough difficulty ratings Clone Hero uses
    # for the song browser filter; 1 = easiest tier.
    lines = [
        "[song]",
        f"name = {title}",
        f"artist = {artist}",
        f"album = {album}",
        f"genre = {genre}",
        f"year = {year}",
        f"song_length = {song_length_ms}",
        "diff_easy = 1",
        "diff_medium = 2",
        "diff_hard = -1",
        "diff_expert = -1",
        "charter = auto-generated",
        "icon = ",
        "preview_start_time = -1",
    ]

    try:
        ini_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        logger.info("song.ini written to: %s", ini_path)
    except OSError as exc:
        logger.error("Failed to write song.ini: %s", exc, exc_info=True)


def _create_zip(source_dir: Path, zip_path: Path) -> None:
    """
    Create a ZIP archive of *source_dir* at *zip_path*.

    All files inside *source_dir* are stored with the folder name as the
    top-level directory inside the ZIP, so unzipping produces:
        <SongName>/notes.chart
        <SongName>/song.ogg
        …

    Args:
        source_dir: Directory to compress.
        zip_path:   Output ZIP file path.
    """
    logger.info("Creating ZIP archive: %s", zip_path)
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for file_path in sorted(source_dir.rglob("*")):
                if file_path.is_file():
                    # Archive name preserves the folder name at the root
                    arcname = source_dir.name / file_path.relative_to(source_dir)
                    zf.write(file_path, arcname)
                    logger.info("  Added to ZIP: %s", arcname)

        logger.info("ZIP created: %s (%d bytes)", zip_path, zip_path.stat().st_size)
    except Exception as exc:
        logger.error("Failed to create ZIP: %s", exc, exc_info=True)

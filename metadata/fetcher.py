"""
Metadata and cover art retrieval via MusicBrainz and Cover Art Archive.

Given a MusicBrainz recording ID (from identifier.py), this module fetches
artist, title, album, genre, year, and BPM.  It then downloads the cover art
from the Cover Art Archive.  On any failure it falls back gracefully.
"""

import io
import logging
from pathlib import Path
from typing import Optional

import requests
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

_MB_USERAGENT = ("CloneHeroGenerator", "1.0", "https://github.com/user/clone-hero-generator")
_CAA_BASE = "https://coverartarchive.org/release"
_REQUEST_TIMEOUT = 15  # seconds


def fetch_metadata(recording_id: Optional[str], fallback_title: str, fallback_artist: str) -> dict:
    """
    Fetch rich metadata for a MusicBrainz recording.

    Queries the MusicBrainz API for artist, album, genre, year, and BPM.
    If *recording_id* is None or the lookup fails, returns metadata built
    from the fallback strings.

    Args:
        recording_id:    MusicBrainz recording UUID (may be None).
        fallback_title:  Title to use when MB lookup is unavailable.
        fallback_artist: Artist to use when MB lookup is unavailable.

    Returns:
        Dict with keys: title, artist, album, genre, year, bpm (float|None).
    """
    base = {
        "title": fallback_title,
        "artist": fallback_artist,
        "album": "Unknown Album",
        "genre": "Unknown",
        "year": "0000",
        "bpm": None,
    }

    if not recording_id:
        logger.warning("No recording_id provided; using fallback metadata.")
        return base

    try:
        import musicbrainzngs

        musicbrainzngs.set_useragent(*_MB_USERAGENT)
        logger.info("Fetching MusicBrainz data for recording: %s", recording_id)

        result = musicbrainzngs.get_recording_by_id(
            recording_id,
            includes=["artists", "releases", "tags", "artist-credits"],
        )
        recording = result.get("recording", {})

        # ── Title ──────────────────────────────────────────────────────────
        base["title"] = recording.get("title", fallback_title)

        # ── Artist ────────────────────────────────────────────────────────
        credits = recording.get("artist-credit", [])
        if credits:
            # artist-credit can be a list mixing dicts and strings (join phrases)
            name_parts = []
            for credit in credits:
                if isinstance(credit, dict):
                    artist_obj = credit.get("artist", {})
                    name_parts.append(artist_obj.get("name", ""))
                elif isinstance(credit, str):
                    name_parts.append(credit)
            artist_name = "".join(name_parts).strip()
            base["artist"] = artist_name or fallback_artist

        # ── Album, Year, Genre from the first release ──────────────────────
        releases = recording.get("release-list", [])
        if releases:
            release = releases[0]
            base["album"] = release.get("title", "Unknown Album")

            # Release date can be "YYYY", "YYYY-MM", or "YYYY-MM-DD"
            date_str = release.get("date", "")
            if date_str:
                base["year"] = date_str[:4]

            # Try to grab the release MBID for cover art later
            base["release_id"] = release.get("id")

        # ── Genre from tags ───────────────────────────────────────────────
        tags = recording.get("tag-list", [])
        if tags:
            # Tags are sorted by count descending; take the most common one
            tags_sorted = sorted(tags, key=lambda t: int(t.get("count", 0)), reverse=True)
            base["genre"] = tags_sorted[0].get("name", "Unknown").title()

        # ── BPM ──────────────────────────────────────────────────────────
        bpm_raw = recording.get("attributes", {})
        # Some MusicBrainz recordings store BPM in "bpm" field
        if recording.get("bpm"):
            try:
                base["bpm"] = float(recording["bpm"])
                logger.info("MusicBrainz BPM: %.1f", base["bpm"])
            except (ValueError, TypeError):
                pass

        logger.info(
            "MusicBrainz metadata: '%s' by '%s' | album: '%s' | year: %s | genre: %s",
            base["title"],
            base["artist"],
            base["album"],
            base["year"],
            base["genre"],
        )

    except ImportError:
        logger.error("musicbrainzngs not installed. Run: pip install musicbrainzngs")
    except Exception as exc:
        logger.error("MusicBrainz lookup failed: %s", exc, exc_info=True)

    return base


def fetch_cover_art(metadata: dict, output_path: Path, cover_url: Optional[str] = None) -> Path:
    """
    Download the album cover and save it to *output_path*.

    Priority:
        1. *cover_url* — downloaded directly (e.g. from Shazam).
        2. Cover Art Archive — used when *cover_url* is None and *metadata*
           contains a "release_id" from MusicBrainz.
        3. Generated placeholder — used when both sources are unavailable or fail.

    Args:
        metadata:    Dict with at least "title" and "artist" keys.
        output_path: Where to write the cover image (e.g., work_dir/album.png).
        cover_url:   Direct image URL to download (skips Cover Art Archive).

    Returns:
        Path to the saved cover image (always exists after this call).
    """
    if cover_url:
        logger.info("Downloading cover art from Shazam URL: %s", cover_url)
        try:
            resp = requests.get(cover_url, timeout=_REQUEST_TIMEOUT, allow_redirects=True)
            resp.raise_for_status()

            img = Image.open(io.BytesIO(resp.content)).convert("RGB")
            img = img.resize((500, 500), Image.LANCZOS)
            img.save(str(output_path), "PNG")

            logger.info("Cover art saved (%d bytes) to: %s", output_path.stat().st_size, output_path)
            return output_path

        except requests.RequestException as exc:
            logger.warning("Shazam cover art download failed (%s). Falling back.", exc)
        except Exception as exc:
            logger.warning("Failed to process Shazam cover art: %s", exc, exc_info=True)

    release_id = metadata.get("release_id")
    if release_id:
        url = f"{_CAA_BASE}/{release_id}/front-500"
        logger.info("Downloading cover art from Cover Art Archive: %s", url)

        try:
            resp = requests.get(url, timeout=_REQUEST_TIMEOUT, allow_redirects=True)
            resp.raise_for_status()

            img = Image.open(io.BytesIO(resp.content)).convert("RGB")
            img = img.resize((500, 500), Image.LANCZOS)
            img.save(str(output_path), "PNG")

            logger.info("Cover art saved (%d bytes) to: %s", output_path.stat().st_size, output_path)
            return output_path

        except requests.RequestException as exc:
            logger.warning("Cover Art Archive download failed (%s). Generating placeholder.", exc)
        except Exception as exc:
            logger.warning("Failed to process Cover Art Archive image: %s", exc, exc_info=True)
    else:
        logger.warning("No cover_url or release_id available; generating placeholder cover.")

    return _generate_placeholder(metadata, output_path)


def _generate_placeholder(metadata: dict, output_path: Path) -> Path:
    """
    Create a 500×500 black image with the song title centred in white text.

    Args:
        metadata:    Dict with at least "title" and "artist" keys.
        output_path: Destination file path.

    Returns:
        Path to the created placeholder PNG.
    """
    img = Image.new("RGB", (500, 500), color=(0, 0, 0))
    draw = ImageDraw.Draw(img)

    title = metadata.get("title", "Unknown")
    artist = metadata.get("artist", "Unknown Artist")
    text = f"{artist}\n{title}"

    # Try to use a reasonable font size; fall back to the default bitmap font
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 32)
    except (IOError, OSError):
        font = ImageFont.load_default()

    # Calculate text bounding box to centre it on the image
    bbox = draw.multiline_textbbox((0, 0), text, font=font, align="center")
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    x = (500 - text_w) // 2
    y = (500 - text_h) // 2

    draw.multiline_text((x, y), text, fill=(255, 255, 255), font=font, align="center")

    img.save(str(output_path), "PNG")
    logger.info("Generated placeholder cover at: %s", output_path)
    return output_path

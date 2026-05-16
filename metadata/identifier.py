"""
Song identification via ShazamIO.

Sends a snippet of the audio to the Shazam API and returns title, artist,
genre, and cover art URL for the best match.
"""

import asyncio
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def identify_song(audio_path: Path) -> dict:
    """
    Identify *audio_path* using ShazamIO.

    Args:
        audio_path: Path to the audio file to identify.

    Returns:
        A dict with:
            - "title"     (str):        song title (or filename stem on fallback)
            - "artist"    (str):        artist name (or "Unknown Artist" on fallback)
            - "genre"     (str):        primary genre (or "Unknown" on fallback)
            - "cover_url" (str | None): cover art URL from Shazam, or None
            - "score"     (float):      1.0 if identified, 0.0 on fallback
    """
    fallback = _build_fallback(audio_path)

    try:
        from shazamio import Shazam

        logger.info("Querying Shazam for: %s", audio_path)

        async def _recognize():
            shazam = Shazam()
            return await shazam.recognize(str(audio_path))

        raw = asyncio.run(_recognize())
        logger.debug("ShazamIO raw response: %s", raw)

        track = raw.get("track")
        if not track:
            logger.warning("Shazam returned no match for %s. Using fallback.", audio_path)
            return fallback

        title     = track.get("title")    or fallback["title"]
        artist    = track.get("subtitle") or "Unknown Artist"
        genre     = track.get("genres", {}).get("primary") or "Unknown"
        cover_url = track.get("images",  {}).get("coverart")

        logger.info(
            "Shazam match — title: %s | artist: %s | genre: %s",
            title, artist, genre,
        )

        return {
            "title":     title,
            "artist":    artist,
            "genre":     genre,
            "cover_url": cover_url,
            "score":     1.0,
        }

    except ImportError:
        logger.error("shazamio is not installed. Run: pip install shazamio", exc_info=True)
        return fallback

    except Exception as exc:
        logger.error("ShazamIO identification failed: %s", exc, exc_info=True)
        return fallback


def _build_fallback(audio_path: Path) -> dict:
    return {
        "title":     audio_path.stem.replace("_", " ").replace("-", " ").strip(),
        "artist":    "Unknown Artist",
        "genre":     "Unknown",
        "cover_url": None,
        "score":     0.0,
    }

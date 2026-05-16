# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [0.1.0] — 2025-05-16

Initial release. The full pipeline was built and stabilised across several
iterations; this entry documents everything that was implemented and fixed
during development.

### Added

**Core pipeline (`main.py`)**
- Nine-step orchestration loop: identify → fetch metadata → cover art →
  separate stems → detect notes → detect BPM → map lanes → generate
  difficulties → package output.
- Support for both WAV and MP3 input files. MP3 files are converted to a
  temporary WAV via ffmpeg before processing; the temp file is deleted on
  completion.
- Graceful fallbacks at every step so that a failure in one stage does not
  abort processing of other files.
- Structured logging with timestamps and module names throughout the pipeline.

**Song identification (`metadata/identifier.py`)**
- Integration with **ShazamIO** (`shazamio>=0.8.1`) for automatic song
  identification. The audio is fingerprinted and matched against the Shazam
  database asynchronously (`asyncio.run`).
- Returns title, artist, primary genre, and a direct cover art URL.
- Filename-based fallback when Shazam returns no match.
- `DEBUG`-level logging of the raw Shazam API response for troubleshooting.

**Metadata enrichment (`metadata/fetcher.py`)**
- **MusicBrainz** lookup via `musicbrainzngs` to enrich Shazam results with
  album, year, and genre.
- Cover art download with a three-tier priority: Shazam URL → Cover Art
  Archive → generated PIL placeholder (500×500, black with centred text).
- `fetch_cover_art` accepts an optional `cover_url` parameter; when provided
  it downloads directly without querying Cover Art Archive.

**Stem separation (`audio/separator.py`)**
- Runs **Demucs** (`htdemucs` model) as a subprocess with `--two-stems other`
  to isolate the guitar/instrument track.
- Falls back to the full audio mix if Demucs is not installed or the subprocess
  fails.
- 10-minute subprocess timeout for long tracks.

**Note detection (`audio/analyzer.py`)**
- Uses **Basic Pitch** (Spotify) to detect MIDI note events (pitch, start time,
  end time, amplitude) from the audio stem.

**BPM detection (`audio/bpm.py`)**
- Uses **librosa** `beat_track` to detect the dominant BPM and beat grid.

**Lane mapping (`chart/mapper.py`)**
- Maps MIDI pitches to five Clone Hero lanes (Green → Orange) by dividing the
  detected pitch range into five equal bands.
- Groups notes starting within 50 ms of each other as chords and assigns unique
  lanes using a collision-resolution loop.
- Notes ≥ 0.5 s are stored as sustain notes; shorter notes are taps.
- All pitch-to-lane conversion, seconds-to-ticks conversion, and duration
  calculation are vectorised with **NumPy** for performance.

**Difficulty generation (`chart/difficulty.py`)**
- Derives Easy (3 lanes, reduced density) and Medium (4 lanes, moderate density)
  charts from the expert note list.

**Chart serialisation (`chart/builder.py`)**
- Writes `notes.chart` in Clone Hero's standard text format with `[Song]`,
  `[SyncTrack]`, and per-difficulty `[*Single]` sections at 192 ticks/beat.

**Output packaging (`output_builder/packager.py`)**
- Assembles `notes.chart`, `song.wav`, and `album.png` into a named folder
  under `output/Artist - Title/`.
- Creates a ZIP archive of the folder alongside it.

### Fixed

**Infinite loop in `chart/mapper.py`** (chord lane collision resolver)
- The `while lane in assigned_lanes` loop used `min(lane + 1, 4)` as the
  increment, which caused the lane counter to get stuck at 4 permanently when
  both the computed lane and lane 4 were already assigned.
- Fixed by replacing the increment + manual break with a bounded condition:
  `while lane in assigned_lanes and lane < 4: lane += 1`. This guarantees
  termination because `lane < 4` is a strict decreasing bound.

**Demucs writing MP3 instead of WAV (torchcodec incompatibility)**
- On some installations, torchaudio selected `torchcodec` as the audio backend,
  causing Demucs to fail or produce unexpected output formats.
- Fixed by passing `TORCHAUDIO_USE_BACKEND_DISPATCHER=0` and
  `TORCHAUDIO_BACKEND=soundfile` in the subprocess environment to force the
  soundfile backend.
- Subsequently resolved at the dependency level by pinning `torchaudio==2.1.0`
  and removing `torchcodec` from `requirements.txt`. The environment variable
  workaround was removed once the pin was in place.

**Song identifier migration from AcoustID to ShazamIO**
- The original implementation used `pyacoustid` + Chromaprint fingerprinting
  against the AcoustID database. API responses returned `status: error` because
  the `client` application name was not being sent correctly — a limitation of
  the installed version of pyacoustid where `acoustid.match()` does not expose
  a `client` parameter.
- Replaced entirely with ShazamIO, which requires no API key and returns richer
  metadata (genre, cover art URL) in a single call.

**NumPy version conflict**
- `requirements.txt` pinned `numpy==1.26.4`, but `shazamio>=0.8.1` requires
  `numpy>=2.2.2`. The pin was updated to `numpy>=2.2.2` to resolve the
  dependency conflict during installation.

### Dependencies

```
demucs>=4.0.0
basic-pitch>=0.3.0
librosa>=0.10.0
soundfile>=0.12.0
numpy>=2.2.2
torchaudio==2.1.0
shazamio
musicbrainzngs>=0.7.0
requests>=2.31.0
Pillow>=10.0.0
python-dotenv>=1.0.0
```

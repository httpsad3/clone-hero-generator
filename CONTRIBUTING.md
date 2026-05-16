# Contributing to clone-hero-generator

Thanks for your interest in contributing. This document covers how to set up
a development environment, how the codebase is structured, and how to submit
changes.

---

## Setting up the development environment

```bash
# 1. Fork the repository on GitHub, then clone your fork
git clone https://github.com/your-username/clone-hero-generator.git
cd clone-hero-generator

# 2. Create a virtual environment with Python 3.10
python3.10 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Copy the example env file
cp .env.example .env
# Fill in ACOUSTID_API_KEY if you want to test AcoustID fallback behaviour
```

**System dependencies** (required for the full pipeline to run locally):

```bash
# Debian / Ubuntu
sudo apt install ffmpeg libchromaprint-tools

# macOS
brew install ffmpeg chromaprint
```

---

## Project structure

```
clone-hero-generator/
├── input/                     ← place test audio files here (gitignored)
├── output/                    ← generated song folders (gitignored)
├── main.py                    ← entry point; orchestrates the 9-step pipeline
│
├── audio/
│   ├── separator.py           ← runs Demucs as a subprocess to isolate the guitar stem
│   ├── analyzer.py            ← calls Basic Pitch (Spotify) for MIDI note detection
│   └── bpm.py                 ← uses librosa to detect BPM and beat grid
│
├── metadata/
│   ├── identifier.py          ← queries Shazam via ShazamIO (async, called with asyncio.run)
│   └── fetcher.py             ← enriches with MusicBrainz data and downloads cover art
│
├── chart/
│   ├── mapper.py              ← maps MIDI pitches to 5 Clone Hero lanes; handles chords/sustains
│   ├── difficulty.py          ← derives Easy and Medium from the expert note list
│   └── builder.py             ← serialises chart data to the notes.chart text format
│
├── output_builder/
│   └── packager.py            ← assembles the song folder and writes a ZIP archive
│
├── requirements.txt
├── .env.example
├── README.md
├── CONTRIBUTING.md
└── CHANGELOG.md
```

### Module responsibilities in detail

**`audio/separator.py`**
Invokes `python -m demucs` as a subprocess with `--two-stems other` to produce
`other.wav` (guitar/keys/misc) alongside `no_other.wav`. Returns the path to
`other.wav`, or the original file if Demucs is unavailable or fails.

**`audio/analyzer.py`**
Runs Basic Pitch on the stem WAV and converts its output (a list of MIDI note
events with pitch, start time, end time, and amplitude) into a plain list of
dicts used by the mapper.

**`audio/bpm.py`**
Uses `librosa.beat.beat_track()` to detect the dominant BPM and the positions
of each beat in seconds. The BPM is passed to the mapper for tick conversion.

**`metadata/identifier.py`**
Uses ShazamIO's async `Shazam.recognize()` method to fingerprint the audio
against the Shazam database. Returns title, artist, primary genre, and a
cover art URL. Falls back to the filename if no match is found.

**`metadata/fetcher.py`**
Looks up additional metadata (album, year, genre, BPM) from MusicBrainz using
the recording ID. Downloads the cover art from the Shazam URL first; falls back
to Cover Art Archive, then to a generated PIL placeholder.

**`chart/mapper.py`**
Converts raw note events into Clone Hero ticks using vectorised NumPy operations.
Groups notes within 50 ms of each other as chords and assigns unique lanes by
shifting collisions upward. Notes ≥ 0.5 s become sustains.

**`chart/difficulty.py`**
Derives Easy (restricted to 3 lanes, thinned density) and Medium (4 lanes,
moderate density) variants from the expert note list by filtering and remapping
lanes.

**`chart/builder.py`**
Writes the `notes.chart` file in Clone Hero's text-based format, including the
`[Song]`, `[SyncTrack]`, and per-difficulty `[*Single]` sections.

**`output_builder/packager.py`**
Copies `notes.chart`, `song.wav`, and `album.png` into a named folder under
`output/` and writes a ZIP archive of that folder.

---

## Reporting bugs

Open an issue on GitHub with the following information:

```
**Describe the bug**
A clear description of what went wrong.

**Input file**
File format (WAV / MP3), approximate duration, whether the song is mainstream
or obscure.

**Command run**
python main.py

**Full log output**
Paste the complete terminal output here.
If the issue is with a specific step, set logging to DEBUG in main.py (line 45)
and include that output too.

**Environment**
- OS and version:
- Python version (`python --version`):
- Output of `pip freeze | grep -E "shazamio|demucs|basic-pitch|librosa|numpy|torchaudio"`:
```

---

## Proposing improvements

Before opening a PR for a significant change, open an issue first to discuss
the approach. Small fixes (typos, error message clarity, minor refactors) can
go straight to a PR.

For a PR to be accepted:

- The pipeline must still run end-to-end on a test WAV file without errors.
- New modules must follow the existing logging style (`logger.info` / `logger.warning`
  / `logger.error` with `%s` formatting, never f-strings in log calls).
- Functions should have docstrings that describe args and return values.
- No new dependencies should be added without discussion.

---

## Ideas for future improvements

These are known gaps or community requests that have not been implemented yet.
Contributions in any of these areas are particularly welcome.

**Additional difficulty levels**
Hard and Expert charts require finer rhythm quantisation and a more nuanced
approach to note density. The current mapper produces a raw Expert track that
could serve as the starting point.

**Improved lane-mapping algorithm**
The current algorithm maps MIDI pitches to lanes linearly across the pitch range.
A better approach might use onset patterns, note intervals, or genre-specific
heuristics to produce charts that feel more natural to play.

**Web interface**
A simple Flask or FastAPI frontend where a user uploads an audio file, watches
the pipeline progress in real time (via Server-Sent Events), and downloads the
resulting ZIP.

**Batch processing with parallelism**
The current pipeline processes files sequentially. Steps like Shazam identification
and MusicBrainz lookup are I/O-bound and could run concurrently across multiple
files using `asyncio` or `concurrent.futures`.

**OGG Vorbis audio output**
Clone Hero plays `song.ogg` (OGG Vorbis) natively and does not require WAV.
Adding an ffmpeg conversion step to produce `song.ogg` would halve the output
file size.

**Support for guitar hero / Rock Band MIDI charts**
The output format (`notes.chart`) is shared with Guitar Hero and Rock Band song
editing. Extending the builder to emit 6-fret (GH Live) note sections would
broaden compatibility.

**Stem-level volume mixing**
Demucs produces separate stems. Writing `guitar.ogg`, `bass.ogg`, etc. to the
output folder would allow Clone Hero to mix stems dynamically (as some hand-made
charts do).

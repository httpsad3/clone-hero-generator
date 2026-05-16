# clone-hero-generator

![Python](https://img.shields.io/badge/python-3.10-blue)
![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey)
![License](https://img.shields.io/badge/license-MIT-green)
![Tested with](https://img.shields.io/badge/Clone%20Hero-v1.1.0.6085-brightgreen)

A CLI tool that takes a WAV or MP3 file and automatically generates a playable
[Clone Hero](https://clonehero.net/) chart — complete with cover art, song
metadata, and Easy/Medium difficulty tracks — with no API keys required.

Drop an audio file in `input/`, run `python3 main.py`, and get a ready-to-play
song folder in `output/`.

---

## What it does

The tool runs a nine-step pipeline for each audio file:

| Step | Tool | Description |
|---|---|---|
| 1 | ShazamIO | Fingerprints the audio and queries Shazam to identify title, artist, and genre |
| 2 | MusicBrainz | Enriches the match with album, year, and BPM |
| 3 | Shazam / Cover Art Archive | Downloads the album cover; falls back to a generated placeholder |
| 4 | Demucs (`htdemucs`) | Separates the mix into stems and extracts the guitar/instrument track |
| 5 | Basic Pitch (Spotify) | Detects MIDI notes from the isolated stem |
| 6 | librosa | Detects BPM and beat grid |
| 7 | mapper.py | Maps MIDI pitches to five Clone Hero lanes (Green → Orange); handles chords and sustains |
| 8 | difficulty.py | Derives Easy (3 lanes, thinned) and Medium (4 lanes, moderate) from the expert chart |
| 9 | packager.py | Assembles `notes.chart`, `song.ogg`, and `album.png` into a song folder and ZIP |

No API key is needed for any step. Shazam, MusicBrainz, and Cover Art Archive
are all free and require no account.

---

## Requirements

| Dependency | Version | Notes |
|---|---|---|
| **Python** | **3.10 exactly** | Python 3.11+ is not supported — dependency conflicts with basic-pitch and demucs |
| ffmpeg | any recent | Required for MP3 → WAV conversion and audio packaging |
| libchromaprint-tools | any | Provides `fpcalc` for audio fingerprinting |

Install system dependencies on **Debian / Ubuntu**:

```bash
sudo apt update && sudo apt install python3.10 python3.10-venv ffmpeg libchromaprint-tools
```

On **macOS** (Homebrew):

```bash
brew install python@3.10 ffmpeg chromaprint
```

---

## Installation

```bash
# 1. Clone the repository
git clone https://github.com/your-username/clone-hero-generator.git
cd clone-hero-generator

# 2. Create a virtual environment — must be Python 3.10
python3.10 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install Python dependencies
pip install -r requirements.txt

# 4. Fix numpy version (shazamio pulls numpy 2.x but basic-pitch requires <2)
pip install 'numpy<2'
```

> **Note on Python version:** The project requires Python **3.10** specifically.
> Using `python3`, `python3.11`, or `python3.12` instead of `python3.10` will
> likely cause dependency installation failures with `basic-pitch` or `demucs`.

---

## First run

On the first execution, Demucs will automatically download the `htdemucs` model
(~80 MB). This is normal — it only happens once and the model is cached at
`~/.cache/torch/hub/`. The download can take a minute or two depending on your
connection. Subsequent runs use the cached model and start immediately.

---

## Usage

1. Copy your audio file into `input/`:

   ```
   input/
   └── my_song.wav       # WAV or MP3 accepted
   ```

2. Run the pipeline:

   ```bash
   python3 main.py
   ```

3. Find your chart in `output/`:

   ```
   output/
   └── Queen - Bohemian Rhapsody/
       ├── notes.chart
       ├── song.ogg
       └── album.png
   ```

   A ZIP archive (`Queen - Bohemian Rhapsody.zip`) is created alongside the folder.

Multiple files in `input/` are processed in sequence. A failure on one file
does not stop the pipeline for the others.

---

## Installing the chart in Clone Hero

Tested with **Clone Hero v1.1.0.6085 on Linux**.

1. Copy the generated song folder into your Clone Hero songs directory:

   ```bash
   cp -r "output/Queen - Bohemian Rhapsody" ~/.clonehero/Songs/
   ```

2. Open Clone Hero and select **Scan songs** from the main menu.

3. The song will appear in the song browser under its artist and title with
   Easy and Medium difficulties available.

---

## Known limitations

**Chart quality depends on audio quality.** The pipeline works best with clean
studio recordings where the guitar or lead instrument is prominent in the mix.
Live recordings, heavily compressed files, or tracks dominated by synths and
pads will produce noisier charts with more false positives.

**Demucs takes 2–3 minutes per song.** Stem separation runs on CPU by default
and is the slowest step in the pipeline. A GPU-enabled PyTorch installation will
reduce this significantly, but is not required.

**Obscure songs may not be identified by Shazam.** If Shazam returns no match,
the tool falls back to using the filename as the song title and "Unknown Artist"
as the artist. To get a better-named chart for an unrecognised track, rename
the input file to `Artist - Title.wav` before running.

**numpy must be held below version 2.** The `shazamio` package pulls in
`numpy>=2.2`, but `basic-pitch` requires `numpy<2`. After installing
`requirements.txt`, run:

```bash
pip install 'numpy<2'
```

This only needs to be done once after the initial install.

---

## No API keys required

Every service used by this tool is free and requires no account or key:

- **Shazam** — via ShazamIO (unofficial async client)
- **MusicBrainz** — open music encyclopedia, no key needed
- **Cover Art Archive** — open cover art database, no key needed
- **Basic Pitch** — runs locally, no network call
- **Demucs** — runs locally, no network call

---

## License

[MIT](LICENSE) — © 2025 contributors.

Shazam is a trademark of Apple Inc. This project uses the Shazam API indirectly
through the open-source [ShazamIO](https://github.com/dotX12/ShazamIO) library
and is not affiliated with or endorsed by Apple or Shazam Entertainment Ltd.

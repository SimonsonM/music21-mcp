# music21-mcp

A Model Context Protocol server that gives MCP-compatible LLM clients
(Claude Desktop, Claude Code, etc.) real music theory and composition
capabilities via [music21](https://web.mit.edu/music21/).

Ask your LLM to detect a key, analyze a chord progression, generate a
cadence, harmonize a melody, write first-species counterpoint, parse
a MIDI/MusicXML file, pull a Bach chorale from the built-in library, or
engrave sheet music as SVG — and get back structured, theory-accurate answers.

Runs on **Linux, macOS, and Windows**.

## Tools

| Tool | What it does |
|---|---|
| `detect_key`, `analyze_chord_progression`, `generate_cadence` | Key, harmony, and cadence analysis |
| `harmonize_melody`, `generate_counterpoint` | Basic harmonization and first-species counterpoint |
| `transpose`, `interval_between`, `scale_notes` | Note and scale transformations |
| `identify_chord`, `build_chord`, `roman_to_chords` | Chord spelling and Roman numerals |
| `check_voice_leading` | Parallel/hidden fifths, octaves, crossing, and spacing |
| `build_score`, `check_ranges`, `orchestrate` | Multi-instrument scores and playable ranges |
| `analyze_score_file`, `score_to_midi`, `export_notes` | Local MIDI, MusicXML, and ABC files |
| `search_corpus`, `analyze_corpus_work` | Built-in music21 scores |
| `render_notation` | SVG sheet music and inline PNG preview |
| `render_audio`, `audio_to_midi`, `analyze_audio` | Optional SoundFont rendering, transcription, and audio analysis |

## Install (one line)

**macOS / Linux** (Terminal):
```bash
curl -LsSf https://raw.githubusercontent.com/SimonsonM/music21-mcp/main/install.sh | sh
```

**Windows** (PowerShell):
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/SimonsonM/music21-mcp/main/install.ps1 | iex"
```

That installs everything (Python included, via [uv](https://docs.astral.sh/uv/)), adds a `music21-mcp` command,
and connects it to Claude Desktop (and Claude Code, if you have it). Your existing Claude settings are backed up first.
Quit and reopen Claude Desktop afterwards and the music tools appear.

### Already have uv or pip?

```bash
uvx music21-mcp  # run without installing
# or: pip install music21-mcp
# music21-mcp setup
```

`music21-mcp setup --print` shows the config snippet instead of writing it; `--music-folder PATH` picks the folder the file tools use.

### Manual config

If you'd rather edit the config yourself, add this to `claude_desktop_config.json`
(macOS: `~/Library/Application Support/Claude/`, Windows: `%APPDATA%\Claude\`):

```json
{ "mcpServers": { "music21": { "command": "uvx", "args": ["music21-mcp"] } } }
```

Claude Code: `claude mcp add music21 -- uvx music21-mcp`

## Example prompts

- "Find Bach's chorale BWV 66.6, tell me its key, and render the first four measures as sheet music."
- "Analyze Dm7 - G7 - Cmaj7 - Am7 in C major and name the cadence."
- "Write a first-species counterpoint over D F E D G F A G F E D in D minor and show both lines as sheet music."

## Development

```bash
git clone https://github.com/SimonsonM/music21-mcp.git && cd music21-mcp
uv venv && uv pip install -e ".[dev]" && uv run pytest
```

## File access

File, score, notation, and audio tools only read and write inside one folder,
so an assistant can't be talked into touching anything else on your machine.
It defaults to `~/Music/music21-mcp` (created on first use); relative paths resolve there.
Set `MUSIC21_MCP_ROOT` to use a different folder.

### Audio (optional)

`uv tool install "music21-mcp[audio] @ git+https://github.com/SimonsonM/music21-mcp"` adds playback (`render_audio`) and tempo/key analysis of recordings (`analyze_audio`). Playback needs the FluidSynth library (macOS: `brew install fluid-synth`; Ubuntu/Debian: the `libfluidsynth3` package; Windows: the FluidSynth release zip).

`audio_to_midi` (turning a recording into notes) uses Spotify's basic-pitch, which currently installs only on Python 3.10 or macOS: add the `transcribe` extra there. The first audio render downloads the free [GeneralUser GS SoundFont](https://github.com/mrbumpy409/GeneralUser-GS) into that folder.


## Example output

```
detect_key(["C4","E4","G4","B4","D5"])
→ {"key": "C major", "confidence": 0.781,
   "alternatives": [{"key": "a minor", "confidence": 0.640}, ...]}

analyze_chord_progression(["C","Am","F","G"], "C major")
→ {"roman_numerals": ["I","vi","IV","V"],
   "ends_with_cadence": "half"}
```

## License

MIT. music21 itself is BSD-licensed by MIT.

## Credit

SimonsonM.

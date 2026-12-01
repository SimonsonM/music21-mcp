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
| `detect_key` | Determine the most likely key of a note sequence, with confidence and alternatives |
| `analyze_chord_progression` | Convert chord symbols to Roman numerals in a key, detect cadences |
| `generate_cadence` | Produce the chord pitches of authentic, plagal, deceptive, or half cadences |
| `harmonize_melody` | Suggest SATB-style chord harmonizations for a melody |
| `generate_counterpoint` | First-species counterpoint against a cantus firmus, Fux rules |
| `analyze_score_file` | Parse a MIDI or MusicXML file and extract key, tempo, time signature, parts |
| `score_to_midi` | Render a note sequence to a playable MIDI file |
| `search_corpus` | Search music21's built-in score library (Bach chorales, Palestrina, Beethoven, Mozart, folk songs) |
| `analyze_corpus_work` | Load a built-in score and analyze key, meter, tempo, parts and length |
| `render_notation` | Engrave notes, a file, or a built-in score as SVG sheet music (verovio), optionally a measure range |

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
uv tool install git+https://github.com/SimonsonM/music21-mcp   # or: pip install git+https://github.com/SimonsonM/music21-mcp
music21-mcp setup
```

`music21-mcp setup --print` shows the config snippet instead of writing it; `--music-folder PATH` picks the folder the file tools use.

### Manual config

If you'd rather edit the config yourself, add this to `claude_desktop_config.json`
(macOS: `~/Library/Application Support/Claude/`, Windows: `%APPDATA%\Claude\`):

```json
{ "mcpServers": { "music21": { "command": "music21-mcp" } } }
```

Claude Code: `claude mcp add music21 -- music21-mcp`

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

`analyze_score_file`, `score_to_midi` and `render_notation` only read and write inside one folder,
so an assistant can't be talked into touching anything else on your machine.
It defaults to `~/Music/music21-mcp` (created on first use); relative paths resolve there.
Set `MUSIC21_MCP_ROOT` to use a different folder.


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

## Author

[SimonsonM](https://github.com/SimonsonM) — built as part of
a larger agentic infrastructure stack exploring what happens when you
give an LLM real access to domain-specific tools instead of asking it
to fake domain expertise from pretraining.

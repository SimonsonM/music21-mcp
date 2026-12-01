# music21-mcp

A Model Context Protocol server that gives MCP-compatible LLM clients
(Claude Desktop, Claude Code, etc.) real music theory and composition
capabilities via [music21](https://web.mit.edu/music21/).

Ask your LLM to detect a key, analyze a chord progression, generate a
cadence, harmonize a melody, write first-species counterpoint, parse
a MIDI/MusicXML file, pull a Bach chorale from the built-in library, or
engrave sheet music as SVG — and get back structured, theory-accurate answers.

Runs on **Linux, macOS, and Windows**. Requires Python 3.10+.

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

## Install

Clone the repo, then set up a virtual environment:

### Linux / macOS
```bash
git clone https://github.com/SimonsonM/music21-mcp.git
cd music21-mcp
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Windows (PowerShell)
```powershell
git clone https://github.com/SimonsonM/music21-mcp.git
cd music21-mcp
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run

```bash
python server.py
```

The server communicates over stdio — it waits for an MCP client to
connect. Normal usage is via the Claude Desktop config below, not
running it by hand.

## Example prompts

- "Find Bach's chorale BWV 66.6, tell me its key, and render the first four measures as sheet music."
- "Analyze Dm7 - G7 - Cmaj7 - Am7 in C major and name the cadence."
- "Write a first-species counterpoint over D F E D G F A G F E D in D minor and engrave both lines."

## File access

`analyze_score_file`, `score_to_midi` and `render_notation` only read and write inside one folder,
so an assistant can't be talked into touching anything else on your machine.
It defaults to `~/Music/music21-mcp` (created on first use); relative paths resolve there.
Set `MUSIC21_MCP_ROOT` to use a different folder.

## Connect from Claude Desktop

Edit your Claude Desktop config file. The location depends on your OS:

| OS | Config path |
|---|---|
| Linux | `~/.config/Claude/claude_desktop_config.json` |
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |

Add a `music21` entry under `mcpServers`, pointing at the Python
executable inside your venv and the full path to `server.py`:

### Linux / macOS
```json
{
  "mcpServers": {
    "music21": {
      "command": "/absolute/path/to/music21-mcp/venv/bin/python",
      "args": ["/absolute/path/to/music21-mcp/server.py"]
    }
  }
}
```

### Windows
```json
{
  "mcpServers": {
    "music21": {
      "command": "C:\\absolute\\path\\to\\music21-mcp\\venv\\Scripts\\python.exe",
      "args": ["C:\\absolute\\path\\to\\music21-mcp\\server.py"]
    }
  }
}
```

Restart Claude Desktop. You should now be able to say:

> Analyze the chord progression C-Am-F-G in C major.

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

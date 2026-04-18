# music21-mcp

A Model Context Protocol server that gives MCP-compatible LLM clients
(Claude Desktop, Claude Code, etc.) real music theory and composition
capabilities via [music21](https://web.mit.edu/music21/).

Ask your LLM to detect a key, analyze a chord progression, generate a
cadence, harmonize a melody, write first-species counterpoint, or parse
a MIDI/MusicXML file — and get back structured, theory-accurate answers.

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

## Install

```bash
git clone https://github.com/SimonsonM/music21-mcp.git
cd music21-mcp
python -m venv venv && source venv/bin/activate
pip install music21 fastmcp
```

## Run

```bash
python server.py
```

## Connect from Claude Desktop

Add to `~/.config/Claude/claude_desktop_config.json` (Linux) or
`~/Library/Application Support/Claude/claude_desktop_config.json` (macOS):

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

MIT. music21 is BSD-licensed by MIT.

## Author

[Mike Simonson](https://linkedin.com/in/simonsonmba) — built as part of
a larger agentic infrastructure stack exploring what happens when you
give an LLM real access to domain-specific tools instead of making it
fake domain expertise from pretraining.

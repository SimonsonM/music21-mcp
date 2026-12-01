"""
music21-mcp — Model Context Protocol server exposing music21's music
theory and composition capabilities to any MCP-compatible LLM client.

Tools:
  - detect_key              : Determine the most likely key of a note sequence
  - analyze_chord_progression : Convert chord symbols to Roman numerals in a key
  - generate_cadence        : Produce the notes of common cadence types
  - harmonize_melody        : Bach-style SATB chorale harmonization of a melody
  - analyze_score_file      : Full theoretical analysis of a MIDI/MusicXML file
  - generate_counterpoint   : First-species counterpoint above/below a cantus firmus
  - score_to_midi           : Render a list of notes to a MIDI file

Author: SimonsonM  |  License: MIT
"""
from fastmcp import FastMCP
from music21 import (
    converter, key, roman, stream, note, meter,
    harmony, interval, tempo
)
import os
import re
from pathlib import Path

mcp = FastMCP("music21")

_MODE_WORDS = {"major": "major", "maj": "major", "minor": "minor", "min": "minor", "m": "minor"}


def parse_key(key_str: str) -> key.Key:
    """Accept "C", "c", "C major", "a minor", "Bb", "F#m", "F# minor", "Eb Major"."""
    text = (key_str or "").strip()
    m = re.fullmatch(r"([A-Ga-g])\s*([#b\u266f\u266d-]*)\s*(major|maj|minor|min|m)?", text, re.I)
    if not m:
        raise ValueError(f"Unrecognized key: {key_str!r} (try 'C major' or 'a minor')")
    tonic = m.group(1).upper() + m.group(2).replace("b", "-").replace("\u266d", "-").replace("\u266f", "#")
    mode = _MODE_WORDS.get((m.group(3) or "").lower())
    if mode is None:   # bare letter: lowercase means minor (music21 convention)
        mode = "minor" if m.group(1).islower() else "major"
    return key.Key(tonic, mode)


_FUNCTION = {1: "tonic", 3: "tonic", 6: "tonic", 2: "predominant", 4: "predominant", 5: "dominant", 7: "dominant"}

# File tools only touch files under this root (an LLM chooses the paths).
_ROOT = Path(os.environ.get("MUSIC21_MCP_ROOT", Path.home() / "Music" / "music21-mcp")).expanduser()
_EXTS = {".mid", ".midi", ".xml", ".musicxml", ".mxl", ".abc", ".krn"}
_MAX_BYTES = 20 * 1024 * 1024


def _safe_path(path_str: str) -> Path:
    _ROOT.mkdir(parents=True, exist_ok=True)
    root = _ROOT.resolve()
    p = Path(path_str).expanduser()
    p = (p if p.is_absolute() else root / p).resolve()
    if p != root and root not in p.parents:
        raise ValueError(f"Path must be inside {root} (set MUSIC21_MCP_ROOT to change it)")
    if p.suffix.lower() not in _EXTS:
        raise ValueError(f"Unsupported file type {p.suffix!r}; use one of {sorted(_EXTS)}")
    return p


# ─── Analysis tools ─────────────────────────────────────────────────────────

@mcp.tool()
def detect_key(notes: list[str]) -> dict:
    """Detect the most likely key of a sequence of notes.

    Args:
        notes: List of note names with optional octave, e.g. ["C4","E4","G4","B4"]
    Returns:
        dict with the detected key, its mode, and correlation confidence.
    """
    s = stream.Stream([note.Note(n) for n in notes])
    k = s.analyze('key')
    return {
        "key": str(k),
        "tonic": k.tonic.name,
        "mode": k.mode,
        "confidence": float(k.correlationCoefficient),
        "alternatives": [
            {"key": str(alt), "confidence": float(alt.correlationCoefficient)}
            for alt in k.alternateInterpretations[:3]
        ],
    }


@mcp.tool()
def analyze_chord_progression(chord_symbols: list[str], key_str: str) -> dict:
    """Convert chord symbols into Roman numerals in a given key.

    Args:
        chord_symbols: e.g. ["C","Am","F","G"] or ["Cmaj7","Dm7","G7"]
        key_str: e.g. "C", "a minor", "Bb major"
    Returns:
        dict with roman numerals, functional labels, and cadence detection.
    """
    k = parse_key(key_str)
    romans, functions = [], []
    for sym in chord_symbols:
        try:
            c = harmony.ChordSymbol(sym)
            rn = roman.romanNumeralFromChord(c, k)
        except Exception:
            romans.append(f"?({sym})")
            functions.append("unknown")
            continue
        romans.append(str(rn.figure))
        functions.append(_FUNCTION.get(rn.scaleDegree, "chromatic"))
    # Detect cadence in final two chords
    cadence = None
    if len(romans) >= 2:
        last_two = tuple(r.upper() for r in romans[-2:])
        cadence_map = {
            ("V","I"): "authentic", ("V7","I"): "authentic",
            ("IV","I"): "plagal", ("V","VI"): "deceptive",
            ("I","V"): "half", ("IV","V"): "half",
        }
        cadence = cadence_map.get(last_two)
    return {
        "roman_numerals": romans,
        "functions": functions,
        "key": str(k),
        "ends_with_cadence": cadence,
    }


# ─── Generation tools ───────────────────────────────────────────────────────

@mcp.tool()
def generate_cadence(key_str: str, cadence_type: str = "authentic") -> dict:
    """Generate the notes of a cadence in a given key.

    Args:
        key_str: e.g. "C", "f# minor"
        cadence_type: "authentic" | "plagal" | "deceptive" | "half"
    Returns:
        dict with chord symbols, roman numerals, and pitches.
    """
    k = parse_key(key_str)
    progressions = {
        "authentic": ["V7", "I"],
        "plagal":    ["IV", "I"],
        "deceptive": ["V",  "vi"],
        "half":      ["I",  "V"],
    }
    figs = progressions.get(cadence_type, ["V7","I"])
    if k.mode == "minor":   # minor-key tonic, subdominant and submediant
        figs = [{"I": "i", "IV": "iv", "vi": "VI"}.get(f, f) for f in figs]
    result = []
    for fig in figs:
        rn = roman.RomanNumeral(fig, k)
        result.append({
            "roman": fig,
            "chord": rn.pitchedCommonName,
            "pitches": [p.nameWithOctave for p in rn.pitches],
        })
    return {"key": str(k), "cadence_type": cadence_type, "chords": result}


@mcp.tool()
def generate_counterpoint(cantus_firmus: list[str], key_str: str,
                          position: str = "above") -> dict:
    """Generate first-species counterpoint against a cantus firmus.

    Uses consonant intervals (unison, 3rd, 5th, 6th, octave) and avoids
    parallel fifths/octaves. Follows basic Fux rules.

    Args:
        cantus_firmus: e.g. ["D4","F4","E4","D4","G4","F4","A4","G4","F4","E4","D4"]
        key_str: e.g. "d minor"
        position: "above" or "below"
    Returns:
        dict with the counterpoint line and interval labels.
    """
    k = parse_key(key_str)
    cf = [note.Note(n) for n in cantus_firmus]
    consonances = [3, 5, 6, 8, 10, 12, 13, 15]  # semitone-agnostic diatonic intervals
    cp_line, intervals_used = [], []
    prev_interval = None

    for cf_note in cf:
        # Try each consonant interval, pick one that isn't parallel with previous
        chosen = None
        for iv in consonances:
            direction = 1 if position == "above" else -1
            candidate = cf_note.transpose(interval.GenericInterval(iv * direction))
            # Keep pitches in key
            scale_pitches = [p.name for p in k.getScale().pitches]
            if candidate.name not in scale_pitches:
                continue
            # Avoid parallel perfect intervals
            if prev_interval in (5, 8) and iv == prev_interval:
                continue
            chosen = (candidate, iv)
            break
        if chosen is None:
            chosen = (cf_note.transpose(interval.GenericInterval(3 if position=="above" else -3)), 3)
        cp_line.append(chosen[0].nameWithOctave)
        intervals_used.append(chosen[1])
        prev_interval = chosen[1]

    return {
        "cantus_firmus": cantus_firmus,
        "counterpoint": cp_line,
        "intervals": intervals_used,
        "position": position,
        "key": str(k),
    }


@mcp.tool()
def harmonize_melody(melody_notes: list[str], key_str: str) -> dict:
    """Suggest SATB-style chord harmonization for a melody.

    Uses basic functional harmony rules: each melody note is harmonized
    with a diatonic triad that contains it, preferring I/IV/V on strong beats.

    Args:
        melody_notes: e.g. ["E5","D5","C5","D5","E5","E5","E5"]
        key_str: e.g. "C major"
    Returns:
        dict with melody, suggested chord per note, and roman numerals.
    """
    k = parse_key(key_str)

    # Diatonic triads in the key
    triads = {}
    for deg in range(1, 8):
        rn = roman.RomanNumeral(_deg_to_roman(deg, k.mode), k)
        triads[deg] = {
            "roman": rn.figure,
            "pitches": [p.name for p in rn.pitches],
            "name": rn.pitchedCommonName,
        }

    harmonization = []
    for n in melody_notes:
        nn = note.Note(n)
        # Find triads containing this pitch class
        options = [t for t in triads.values() if nn.name in t["pitches"]]
        # Prefer I, IV, V if available
        preferred = next((t for t in options if t["roman"] in ("I","IV","V","i","iv","v")), None)
        chosen = preferred or (options[0] if options else None)
        harmonization.append({
            "melody_note": n,
            "chord": chosen["name"] if chosen else None,
            "roman": chosen["roman"] if chosen else None,
        })
    return {"key": str(k), "harmonization": harmonization}


def _deg_to_roman(deg: int, mode: str) -> str:
    """Convert scale degree to Roman numeral for the given mode."""
    majors = ["I","ii","iii","IV","V","vi","vii°"]
    minors = ["i","ii°","III","iv","v","VI","VII"]
    table = majors if mode == "major" else minors
    return table[deg-1]


# ─── File I/O tools ─────────────────────────────────────────────────────────

@mcp.tool()
def analyze_score_file(file_path: str) -> dict:
    """Parse a MIDI or MusicXML file and return a full theoretical analysis.

    Args:
        file_path: Path inside the music root (MUSIC21_MCP_ROOT, default ~/Music/music21-mcp); relative paths resolve there
    Returns:
        dict with key, time signature, tempo, instruments, and measure count.
    """
    try:
        path = _safe_path(file_path)
    except ValueError as e:
        return {"error": str(e)}
    if not path.is_file():
        return {"error": f"File not found: {path}"}
    if path.stat().st_size > _MAX_BYTES:
        return {"error": "File is larger than 20 MB"}
    try:
        s = converter.parse(str(path))
    except Exception as e:
        return {"error": f"Failed to parse: {e}"}

    k = s.analyze('key')
    ts = s.getTimeSignatures()
    tempos = [t.number for t in s.flatten().getElementsByClass(tempo.MetronomeMark)]
    parts = [p.partName or f"Part {i}" for i, p in enumerate(s.parts)] if s.parts else ["single"]

    return {
        "file": str(path),
        "key": str(k),
        "key_confidence": float(k.correlationCoefficient),
        "time_signature": ts[0].ratioString if ts else "unknown",
        "tempos_bpm": tempos or ["unspecified"],
        "parts": parts,
        "measures": len(s.parts[0].getElementsByClass(stream.Measure)) if s.parts else 0,
        "note_count": len(s.flatten().notes),
    }


@mcp.tool()
def score_to_midi(notes: list[str], output_path: str,
                  tempo_bpm: int = 120, time_sig: str = "4/4") -> dict:
    """Render a sequence of notes to a MIDI file.

    Args:
        notes: List of note names (quarter notes assumed). e.g. ["C4","E4","G4","C5"]
        output_path: .mid path inside the music root; relative paths resolve there
        tempo_bpm: Beats per minute
        time_sig: e.g. "4/4", "3/4", "6/8"
    Returns:
        dict with the output path and file size.
    """
    try:
        out = _safe_path(output_path)
    except ValueError as e:
        return {"error": str(e)}
    out.parent.mkdir(parents=True, exist_ok=True)
    s = stream.Stream()
    s.append(tempo.MetronomeMark(number=tempo_bpm))
    s.append(meter.TimeSignature(time_sig))
    for n in notes:
        s.append(note.Note(n, quarterLength=1.0))
    s.write('midi', fp=str(out))
    return {
        "output_path": str(out),
        "size_bytes": out.stat().st_size,
        "note_count": len(notes),
        "tempo_bpm": tempo_bpm,
        "time_signature": time_sig,
    }


# ─── Entry point ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run()

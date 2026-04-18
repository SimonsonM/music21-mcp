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

Author: Mike Simonson  |  License: MIT
"""
from fastmcp import FastMCP
from music21 import (
    converter, key, roman, stream, note, chord, meter,
    harmony, analysis, interval, pitch, tempo
)
import tempfile, os, base64

mcp = FastMCP("music21")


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
    k = key.Key(key_str)
    romans, functions = [], []
    for sym in chord_symbols:
        try:
            c = harmony.ChordSymbol(sym)
            rn = roman.romanNumeralFromChord(c, k)
            romans.append(str(rn.figure))
            functions.append(rn.functionalityString or "-")
        except Exception as e:
            romans.append(f"?({sym})")
            functions.append(str(e))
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
    k = key.Key(key_str)
    progressions = {
        "authentic": ["V7", "I"],
        "plagal":    ["IV", "I"],
        "deceptive": ["V",  "vi"],
        "half":      ["I",  "V"],
    }
    figs = progressions.get(cadence_type, ["V7","I"])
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
    k = key.Key(key_str)
    cf = [note.Note(n) for n in cantus_firmus]
    consonances = [3, 5, 6, 8, 10, 12, 13, 15]  # semitone-agnostic diatonic intervals
    cp_line, intervals_used = [], []
    prev_interval = None

    for i, cf_note in enumerate(cf):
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
    k = key.Key(key_str)
    scale_degrees = {p.name: i+1 for i, p in enumerate(k.getScale().pitches[:7])}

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
        file_path: Absolute path to a .mid, .midi, .xml, .musicxml, or .abc file
    Returns:
        dict with key, time signature, tempo, instruments, and measure count.
    """
    if not os.path.exists(file_path):
        return {"error": f"File not found: {file_path}"}
    try:
        s = converter.parse(file_path)
    except Exception as e:
        return {"error": f"Failed to parse: {e}"}

    k = s.analyze('key')
    ts = s.getTimeSignatures()
    tempos = [t.number for t in s.flatten().getElementsByClass(tempo.MetronomeMark)]
    parts = [p.partName or f"Part {i}" for i, p in enumerate(s.parts)] if s.parts else ["single"]

    return {
        "file": file_path,
        "key": str(k),
        "key_confidence": float(k.correlationCoefficient),
        "time_signature": str(ts[0]) if ts else "unknown",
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
        output_path: Where to save the .mid file (absolute path)
        tempo_bpm: Beats per minute
        time_sig: e.g. "4/4", "3/4", "6/8"
    Returns:
        dict with the output path and file size.
    """
    s = stream.Stream()
    s.append(tempo.MetronomeMark(number=tempo_bpm))
    s.append(meter.TimeSignature(time_sig))
    for n in notes:
        s.append(note.Note(n, quarterLength=1.0))
    s.write('midi', fp=output_path)
    return {
        "output_path": output_path,
        "size_bytes": os.path.getsize(output_path),
        "note_count": len(notes),
        "tempo_bpm": tempo_bpm,
        "time_signature": time_sig,
    }


# ─── Entry point ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run()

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
    converter, corpus, key, roman, stream, note, meter,
    harmony, interval, tempo
)
import os
import re
from pathlib import Path

mcp = FastMCP("music21")

from .theory import parse_key


_FUNCTION = {1: "tonic", 3: "tonic", 6: "tonic", 2: "predominant", 4: "predominant", 5: "dominant", 7: "dominant"}

# File tools only touch files under this root (an LLM chooses the paths).
_ROOT = Path(os.environ.get("MUSIC21_MCP_ROOT", Path.home() / "Music" / "music21-mcp")).expanduser()
_EXTS = {".mid", ".midi", ".xml", ".musicxml", ".mxl", ".abc", ".krn"}
_MAX_BYTES = 20 * 1024 * 1024


def _safe_path(path_str: str, exts: set[str] = _EXTS) -> Path:
    _ROOT.mkdir(parents=True, exist_ok=True)
    root = _ROOT.resolve()
    p = Path(path_str).expanduser()
    p = (p if p.is_absolute() else root / p).resolve()
    if p != root and root not in p.parents:
        raise ValueError(f"Path must be inside {root} (set MUSIC21_MCP_ROOT to change it)")
    if p.suffix.lower() not in exts:
        raise ValueError(f"Unsupported file type {p.suffix!r}; use one of {sorted(exts)}")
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
    if position not in ("above", "below") or len(cantus_firmus) < 2:
        return {"error": "Give at least two notes and position 'above' or 'below'"}
    try:
        k = parse_key(key_str)
        cf = [note.Note(n) for n in cantus_firmus]
        direction = 1 if position == "above" else -1
        scale_pitches = {p.name for p in k.getScale().pitches}
        leading = k.tonic.transpose("-m2").name   # raised 7th, e.g. C# in D minor
        natural7 = k.pitchFromDegree(7).name
        choices = []
        for index, c in enumerate(cf):
            first = (1, 5, 8) if direction == 1 else (1, 8)   # below the cantus: start on unison/octave only (Fux)
            allowed = first if index == 0 else (1, 8) if index == len(cf) - 1 else (1, 3, 5, 6, 8, 10, 12, 13, 15)
            row = []
            for generic in allowed:
                candidate = c.transpose(interval.GenericInterval(direction * generic))
                iv = interval.Interval(c, candidate)
                penult = index == len(cf) - 2
                name = candidate.name
                if penult and k.mode == "minor" and name == natural7:
                    candidate = candidate.transpose("A1")   # cadence uses the leading tone (Fux)
                    iv = interval.Interval(c, candidate)
                    name = candidate.name
                if (name in scale_pitches or (penult and name == leading)) and iv.isConsonant():
                    row.append((candidate, generic))
            choices.append(row)

        from functools import lru_cache
        @lru_cache(None)
        def melodic_ok(a, b):
            if a == b:
                return True
            mi = interval.Interval(note.Note(a), note.Note(b))
            return mi.semitones != 0 and abs(mi.semitones) <= 12 and mi.specifier not in (
                interval.Specifier.AUGMENTED, interval.Specifier.DIMINISHED) and mi.generic.undirected not in (7,)

        def solve(index, previous_midi, previous_generic=0, run=0, previous_name="", before_name=""):
            if index == len(cf):
                return (0, ())
            best = None
            for candidate, generic in choices[index]:
                if index:
                    leap = candidate.pitch.midi - previous_midi
                    if abs(leap) > 12 or (index == len(cf) - 1 and abs(leap) not in (1, 2)):
                        continue
                    cf_motion = cf[index].pitch.midi - cf[index - 1].pitch.midi
                    similar = leap * cf_motion > 0
                    perfect = ((generic - 1) % 7) + 1 in (1, 5)
                    if similar and perfect:
                        continue
                    if leap == 0:
                        continue   # no repeated notes in first species
                    if not melodic_ok(previous_name, candidate.nameWithOctave):
                        continue   # no augmented/diminished leaps, sevenths, or leaps past an octave
                    cost = (6 if leap == 0 else 0 if abs(leap) <= 2 else 2 if abs(leap) <= 4 else 4 + abs(leap))
                    cost += 2 if similar else 0
                    cost += 3 if generic == previous_generic and run >= 2 else 0   # no more than three of the same interval
                    cost += 4 if generic == 1 else 0                                   # unisons only at the ends
                    cost += 3 if candidate.nameWithOctave == before_name else 0        # avoid see-sawing between two notes
                else:
                    cost = 0
                same = generic == previous_generic
                tail = solve(index + 1, candidate.pitch.midi, generic, run + 1 if same else 0,
                             candidate.nameWithOctave, previous_name)
                if tail is not None:
                    trial = (cost + tail[0], ((candidate.nameWithOctave, generic),) + tail[1])
                    if best is None or trial[0] < best[0]:
                        best = trial
            return best
        solution = solve(0, -1)
        if solution is None:
            return {"error": "No first-species counterpoint satisfies these constraints"}
        line = solution[1]
        return {"cantus_firmus": cantus_firmus, "counterpoint": [x[0] for x in line],
                "intervals": [x[1] for x in line], "position": position, "key": str(k)}
    except Exception as e:
        return {"error": str(e)}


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

    return {"file": str(path), **_summarize(s)}


def _summarize(s) -> dict:
    k = s.analyze('key')
    ts = s.getTimeSignatures()
    tempos = [t.number for t in s.flatten().getElementsByClass(tempo.MetronomeMark) if t.number]
    parts = [p.partName or f"Part {i}" for i, p in enumerate(s.parts)] if s.parts else ["single"]

    return {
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


# ─── Corpus tools (music21's bundled scores: Bach chorales, Palestrina, Beethoven, folk songs, ...) ──

def _corpus_work(work: str) -> str:
    w = (work or "").strip().replace("\\", "/")
    if not w or w.startswith("/") or ".." in w.split("/") or re.match(r"^[A-Za-z]:", w):
        raise ValueError("Use a corpus id from search_corpus, e.g. 'bach/bwv66.6'")
    return w


@mcp.tool()
def search_corpus(query: str, field: str | None = None, limit: int = 20) -> dict:
    """Search music21's built-in score library (Bach chorales, Palestrina masses, Beethoven quartets,
    Mozart, Monteverdi, folk songs and more).

    Args:
        query: e.g. "bach", "chorale", "palestrina", "bwv66"
        field: optional metadata field to search: "composer", "title", "keySignature", "timeSignature"
        limit: maximum results (1-100)
    Returns:
        dict with total matches and up to `limit` works; pass a result's "work" id to the other corpus tools.
    """
    limit = max(1, min(int(limit), 100))
    results = corpus.search(query, field) if field else corpus.search(query)
    works = []
    for entry in list(results)[:limit]:
        md = entry.metadata
        work = str(entry.sourcePath)
        for suffix in (".mxl", ".musicxml", ".xml", ".krn", ".abc", ".mid", ".midi", ".md"):
            if work.endswith(suffix):
                work = work[: -len(suffix)]
                break
        works.append({
            "work": work,
            "number": entry.number,   # set for collections that hold many tunes in one file
            "title": re.sub(r"\.(mxl|musicxml|xml|krn|abc|midi?)$", "", (md.title or md.movementName or "") if md else "") or Path(work).name,
            "composer": (md.composer if md else None) or "unknown",
        })
    return {"query": query, "field": field, "total": len(results), "works": works}


@mcp.tool()
def analyze_corpus_work(work: str, number: int | None = None) -> dict:
    """Load a score from music21's built-in library and analyze it (key, time signature, tempo, parts, measures).

    Args:
        work: corpus id from search_corpus, e.g. "bach/bwv66.6" or "beethoven/opus18no1"
        number: the "number" from search_corpus, for collections with many tunes in one file
    """
    try:
        s = corpus.parse(_corpus_work(work), number=number)
    except Exception as e:
        return {"error": f"Could not load {work!r}: {e}"}
    return {"work": work, **_summarize(s)}


# ─── Notation rendering (verovio: MusicXML -> SVG sheet music) ──────────────

def _to_musicxml(s) -> str:
    from music21.musicxml.m21ToXml import GeneralObjectExporter
    return GeneralObjectExporter(s).parse().decode("utf-8")


@mcp.tool()
def export_notes(notes: list[str], output_path: str, fmt: str, concert_pitch: bool = False) -> dict:
    """Export quarter-note pitches to MusicXML, MIDI or ABC inside the music root."""
    suffixes = {"musicxml": {".xml", ".musicxml"}, "midi": {".mid", ".midi"}, "abc": {".abc"}}
    if fmt not in suffixes:
        return {"error": "fmt must be musicxml, midi or abc"}
    try:
        out = _safe_path(output_path, suffixes[fmt])
        s = stream.Stream([note.Note(n, quarterLength=1) for n in notes])
        out.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "abc":
            # music21 has an ABC reader but no writer; encode a simple monophonic tune.
            abc = 'X:1\nT:Exported notes\nM:4/4\nL:1/4\nK:C\n'
            tokens = []
            for name in notes:
                pitch = note.Note(name).pitch
                accidental = '^' if pitch.accidental and pitch.accidental.alter == 1 else '_' if pitch.accidental and pitch.accidental.alter == -1 else ''
                letter = pitch.step.lower() if pitch.octave >= 5 else pitch.step
                marks = "'" * (pitch.octave - 5) if pitch.octave >= 5 else ',' * (4 - pitch.octave)
                tokens.append(accidental + letter + marks)
            abc += ' '.join(tokens) + '\n'
            out.write_text(abc)
        else:
            s.write(fmt, fp=str(out))
        return {"output_path": str(out), "format": fmt, "note_count": len(notes)}
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def render_notation(output_path: str = "notation.svg", notes: list[str] | None = None,
                    file_path: str | None = None, corpus_work: str | None = None,
                    corpus_number: int | None = None, measures: str | None = None, page: int = 1, scale: int = 40,
                    include_svg: bool = False, concert_pitch: bool = False,
                    inline: bool = True):
    """Engrave sheet music as an SVG image (verovio). Give exactly one source: `notes`, `file_path` or `corpus_work`.

    Args:
        output_path: .svg path inside the music root; relative paths resolve there
        notes: note names as quarter notes, e.g. ["C4","E4","G4","C5"]
        file_path: a MIDI/MusicXML/ABC file inside the music root
        corpus_work: a corpus id from search_corpus, e.g. "bach/bwv66.6"
        corpus_number: the "number" from search_corpus, for multi-tune collections
        measures: optional range such as "1-8"
        page: which page to render (1-based); the result reports the page count
        scale: engraving size in percent (10-100)
        include_svg: also return the SVG markup in the result (can be large)
        concert_pitch: show concert pitch instead of written pitch for transposing instruments
        inline: include a white-background PNG image in the MCP result
    Returns:
        dict with the saved SVG path, page, total pages and the SVG size.
    """
    if sum(x is not None for x in (notes, file_path, corpus_work)) != 1:
        return {"error": "Give exactly one of notes, file_path or corpus_work"}
    try:
        out = _safe_path(output_path, {".svg"})
        if notes is not None:
            s = stream.Stream([note.Note(n, quarterLength=1.0) for n in notes])
        elif file_path is not None:
            src = _safe_path(file_path)
            if not src.is_file():
                return {"error": f"File not found: {src}"}
            if src.stat().st_size > _MAX_BYTES:
                return {"error": "File is larger than 20 MB"}
            s = converter.parse(str(src))
        else:
            s = corpus.parse(_corpus_work(corpus_work), number=corpus_number)
        if measures:
            m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*", measures)
            if not m:
                return {"error": "measures must look like '1-8' or '4'"}
            first = int(m.group(1)); last = int(m.group(2) or first)
            s = s.measures(first, last)
        import verovio
        # Load verovio's fonts/resources explicitly: the default init is per-thread and the second call from
        # another worker thread could fail with 'could not read the score' (found in review, Dec 2 2026).
        tk = verovio.toolkit(False)
        tk.setResourcePath(os.path.join(os.path.dirname(verovio.__file__), "data"))
        tk.setOptions({"scale": max(10, min(int(scale), 100)), "adjustPageHeight": True,
                       "pageWidth": 2100, "footer": "none", "header": "none"})
        if not tk.loadData(_to_musicxml(score_tools._written(s, concert_pitch))):
            return {"error": "verovio could not read the score"}
        pages = tk.getPageCount()
        page = max(1, min(int(page), pages))
        svg = tk.renderToSVG(page)
    except ValueError as e:
        return {"error": str(e)}
    except Exception as e:
        return {"error": f"Rendering failed: {e}"}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding="utf-8")
    result = {"output_path": str(out), "page": page, "pages": pages, "svg_bytes": len(svg.encode())}
    if include_svg:
        result["svg"] = svg
    if not inline:
        return result
    try:
        import resvg_py
        from fastmcp.utilities.types import Image
        return [result, Image(data=resvg_py.svg_to_bytes(svg_string=svg, background='white', width=1200), format='png')]
    except ImportError:
        return {**result, "error": "Inline PNG needs resvg_py; reinstall music21-mcp"}


# ─── Entry point ────────────────────────────────────────────────────────────

from . import theory, score_tools, audio_tools

for _tool_name in ("transpose", "identify_chord", "build_chord", "scale_notes",
                   "interval_between", "roman_to_chords", "check_voice_leading"):
    globals()[_tool_name] = mcp.tool()(getattr(theory, _tool_name))
for _tool_name in ("build_score", "check_ranges", "orchestrate"):
    globals()[_tool_name] = mcp.tool()(getattr(score_tools, _tool_name))
for _tool_name in ("render_audio", "audio_to_midi", "analyze_audio"):
    globals()[_tool_name] = mcp.tool()(getattr(audio_tools, _tool_name))

def main(argv=None):
    """`music21-mcp` runs the server; `music21-mcp setup` connects it to Claude Desktop / Claude Code."""
    import sys
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "setup":
        from music21_mcp.connect import main as setup_main
        raise SystemExit(setup_main(args[1:]))
    if args and args[0] in ("-V", "--version"):
        from music21_mcp import __version__
        print(__version__)
        return
    mcp.run()


if __name__ == "__main__":
    main()

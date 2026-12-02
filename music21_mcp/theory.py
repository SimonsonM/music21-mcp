"""Pure music-theory operations used by the MCP tools."""
from music21 import chord, harmony, interval, key, note, roman, scale
import re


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

def transpose(notes: list[str], interval: str | None = None,
              from_key: str | None = None, to_key: str | None = None) -> dict:
    """Transpose notes by a music21 interval (M3, -P5) or from one key tonic to another."""
    if bool(interval) == bool(from_key and to_key) or (not interval and bool(from_key) != bool(to_key)):
        return {"error": "Give either interval or both from_key and to_key"}
    try:
        from music21 import interval as music_interval
        iv = music_interval.Interval(interval) if interval else music_interval.Interval(parse_key(from_key).tonic, parse_key(to_key).tonic)
        return {"notes": [note.Note(n).transpose(iv).nameWithOctave for n in notes], "interval": iv.directedName}
    except Exception as e:
        return {"error": str(e)}


def identify_chord(pitches: list[str], key: str | None = None) -> dict:
    """Identify a pitch collection's common name, root, quality, inversion and optional Roman numeral."""
    try:
        c = chord.Chord(pitches)
        result = {"common_name": c.commonName, "root": c.root().name,
                  "quality": c.quality, "inversion": c.inversion()}
        if key:
            result["roman_numeral"] = roman.romanNumeralFromChord(c, parse_key(key)).figure
        return result
    except Exception as e:
        return {"error": str(e)}


def build_chord(symbol: str) -> dict:
    """Expand a chord symbol such as Cmaj7, F#m7b5 or G7/B into ordered pitches."""
    try:
        c = harmony.ChordSymbol(symbol)
        if not c.pitches:
            raise ValueError("Chord has no pitches")
        return {"symbol": symbol, "pitches": [p.nameWithOctave for p in c.pitches],
                "root": c.root().name, "quality": c.quality, "inversion": c.inversion()}
    except Exception as e:
        return {"error": str(e)}


def scale_notes(key: str, mode: str = "major") -> dict:
    """List one octave of a major, church mode, harmonic minor or melodic minor scale."""
    modes = {"major": scale.MajorScale, "ionian": scale.MajorScale,
             "minor": scale.MinorScale, "aeolian": scale.MinorScale,
             "dorian": scale.DorianScale, "phrygian": scale.PhrygianScale,
             "lydian": scale.LydianScale, "mixolydian": scale.MixolydianScale,
             "locrian": scale.LocrianScale, "harmonic minor": scale.HarmonicMinorScale,
             "melodic minor": scale.MelodicMinorScale}
    mode = mode.lower().replace('_', ' ').replace('-', ' ')
    if mode not in modes:
        return {"error": f"Unknown mode: {mode}; use {', '.join(modes)}"}
    try:
        tonic = parse_key(key).tonic
        return {"key": key, "mode": mode,
                "notes": [p.name for p in modes[mode](tonic).getPitches(f"{tonic.name}4", f"{tonic.name}5")]}
    except Exception as e:
        return {"error": str(e)}


def interval_between(note_a: str, note_b: str) -> dict:
    """Name the directed interval between two notes, its semitones and consonance."""
    try:
        iv = interval.Interval(note.Note(note_a), note.Note(note_b))
        return {"name": iv.directedName, "semitones": iv.semitones,
                "consonant": iv.isConsonant()}
    except Exception as e:
        return {"error": str(e)}


def roman_to_chords(numerals: list[str], key: str) -> dict:
    """Turn Roman numerals such as ii7, V7, I into chords in a named key."""
    try:
        k = parse_key(key)
        return {"key": str(k), "chords": [
            {"roman": fig, "pitches": [p.nameWithOctave for p in roman.RomanNumeral(fig, k).pitches]}
            for fig in numerals]}
    except Exception as e:
        return {"error": str(e)}


def check_voice_leading(voices: list[list[str]]) -> dict:
    """Find parallel fifths/octaves, hidden outer fifths, crossing and wide upper-voice spacing; voices are highest first, one note per beat in 4/4."""
    if len(voices) < 2 or not voices[0] or any(len(v) != len(voices[0]) for v in voices):
        return {"error": "Give at least two nonempty voices of equal length, highest voice first"}
    try:
        p = [[note.Note(n).pitch for n in v] for v in voices]
    except Exception as e:
        return {"error": str(e)}
    issues = []
    for t in range(len(p[0])):
        for i in range(len(p) - 1):
            if p[i][t] < p[i + 1][t]:
                issues.append({"type": "voice crossing", "index": t, "voices": [i, i + 1]})
            if i < len(p) - 2 and p[i][t].midi - p[i + 1][t].midi > 12:
                issues.append({"type": "spacing over an octave", "index": t, "voices": [i, i + 1]})
        if t == 0:
            continue
        for i in range(len(p)):
            for j in range(i + 1, len(p)):
                before = abs(p[i][t - 1].midi - p[j][t - 1].midi) % 12
                after = abs(p[i][t].midi - p[j][t].midi) % 12
                a = p[i][t].midi - p[i][t - 1].midi
                b = p[j][t].midi - p[j][t - 1].midi
                if a * b > 0 and before == after and after in (0, 7):
                    issues.append({"type": "parallel octaves" if after == 0 else "parallel fifths", "index": t, "voices": [i, j]})
                elif i == 0 and j == len(p) - 1 and a * b > 0 and after == 7 and abs(a) > 2:
                    issues.append({"type": "hidden fifths", "index": t, "voices": [i, j]})
    # shortcut: one note per beat in 4/4, add timing input for other meters.
    for issue in issues:
        issue['measure'] = issue['index'] // 4 + 1
        issue['beat'] = issue['index'] % 4 + 1
    return {"issues": issues}

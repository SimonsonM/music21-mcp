"""Multi-part score construction and instrument range tools."""
import difflib

from music21 import converter, corpus, instrument, meter, note, stream, tempo

def _instrument(name):
    try:
        item = instrument.fromString(name)
        item.instrumentName = type(item).__name__
        return item
    except instrument.InstrumentException:
        names = [n for n, value in vars(instrument).items()
                 if isinstance(value, type) and issubclass(value, instrument.Instrument)]
        matches = difflib.get_close_matches(name.lower(), [n.lower() for n in names], n=3, cutoff=0.3)
        raise ValueError(f"Unknown instrument {name!r}. Close matches: {', '.join(matches) or ', '.join(names[:3])}")


def _event(text):
    name, sep, length = text.partition(':')
    duration = float(length) if sep else 1.0
    if duration <= 0:
        raise ValueError("Duration must be positive")
    return note.Rest(quarterLength=duration) if name.upper() == 'R' else note.Note(name, quarterLength=duration)


def _score(parts, key_name=None, time_signature='4/4', tempo_bpm=120):
    from .server import parse_key
    if not parts:
        raise ValueError('Give at least one part')
    score = stream.Score()
    score.insert(0, tempo.MetronomeMark(number=tempo_bpm))
    score.insert(0, meter.TimeSignature(time_signature))
    if key_name:
        score.insert(0, parse_key(key_name))
    for spec in parts:
        part = stream.Part()
        inst = _instrument(spec['instrument'])
        part.partName = type(inst).__name__
        part.insert(0, inst)
        for token in spec['notes']:
            part.append(_event(token))
        score.insert(0, part)
    score.atSoundingPitch = True
    return score


def _written(score, concert_pitch=False):
    if not concert_pitch:
        return score.toWrittenPitch(inPlace=False)
    sounding = score.toSoundingPitch(inPlace=False)
    for inst in sounding.recurse().getElementsByClass(instrument.Instrument):
        inst.transposition = None
    return sounding


def _write(score, path, concert_pitch=False):
    from .server import _safe_path
    out = _safe_path(path, {'.xml', '.musicxml', '.mxl', '.mid', '.midi'})
    out.parent.mkdir(parents=True, exist_ok=True)
    fmt = 'midi' if out.suffix.lower() in ('.mid', '.midi') else 'musicxml'
    _written(score, concert_pitch).write(fmt, fp=str(out))
    return str(out)


def build_score(parts: list[dict], key: str | None = None, time_signature: str = '4/4',
                tempo_bpm: int = 120, output_path: str | None = None,
                concert_pitch: bool = False) -> dict:
    """Build a concert-pitch multi-part score from instruments and notes (C4:0.5, R:1); optionally export MusicXML/MIDI."""
    try:
        score = _score(parts, key, time_signature, tempo_bpm)
        result = {'parts': [{'instrument': p.partName, 'note_count': len(p.notes),
                             'duration': float(p.duration.quarterLength)} for p in score.parts],
                  'time_signature': time_signature, 'tempo_bpm': tempo_bpm}
        if output_path:
            result['output_path'] = _write(score, output_path, concert_pitch)
        return result
    except Exception as e:
        return {'error': str(e)}


def check_ranges(parts: list[dict]) -> dict:
    """Flag concert-pitch notes outside each instrument's playable range and suggest an octave shift."""
    try:
        issues = []
        for part_index, spec in enumerate(parts):
            inst = _instrument(spec['instrument'])
            for index, token in enumerate(spec['notes']):
                n = _event(token)
                if n.isRest:
                    continue
                low = inst.lowestNote.midi if inst.lowestNote else None
                high = inst.highestNote.midi if inst.highestNote else None
                shift = 0
                if low is not None:
                    while n.pitch.midi + shift < low:
                        shift += 12
                if high is not None:
                    while n.pitch.midi + shift > high:
                        shift -= 12
                if shift:
                    issues.append({'part': part_index, 'instrument': type(inst).__name__, 'index': index,
                                   'note': n.nameWithOctave, 'suggested_note': n.transpose(shift).nameWithOctave})
        return {'issues': issues}
    except Exception as e:
        return {'error': str(e)}


def orchestrate(corpus_work: str | None = None, file_path: str | None = None,
                instruments: list[str] | None = None, output_path: str | None = None,
                concert_pitch: bool = False) -> dict:
    """Assign an existing score's parts to instruments in order, shifting octaves into range; optionally export."""
    if bool(corpus_work) == bool(file_path) or not instruments:
        return {'error': 'Give exactly one source and a list of instruments'}
    try:
        from .server import _MAX_BYTES, _corpus_work, _safe_path
        if file_path:
            src = _safe_path(file_path)
            if not src.is_file() or src.stat().st_size > _MAX_BYTES:
                return {'error': 'Source missing or larger than 20 MB'}
            score = converter.parse(str(src))
        else:
            score = corpus.parse(_corpus_work(corpus_work))
        if len(score.parts) != len(instruments):
            return {'error': f'Expected {len(score.parts)} instruments'}
        score = score.toSoundingPitch(inPlace=False)
        for part, name in zip(score.parts, instruments):
            inst = _instrument(name)
            for old in list(part.getElementsByClass(instrument.Instrument)):
                part.remove(old)
            part.insert(0, inst)
            part.partName = type(inst).__name__
            for n in part.recurse().notes:
                low = inst.lowestNote.midi if inst.lowestNote else None
                high = inst.highestNote.midi if inst.highestNote else None
                shift = 0
                pitches = n.pitches
                if low is not None:
                    while min(p.midi for p in pitches) + shift < low:
                        shift += 12
                if high is not None:
                    while max(p.midi for p in pitches) + shift > high:
                        shift -= 12
                if shift:
                    n.transpose(shift, inPlace=True)
        score.atSoundingPitch = True
        result = {'parts': [p.partName for p in score.parts], 'note_count': len(score.flatten().notes)}
        if output_path:
            result['output_path'] = _write(score, output_path, concert_pitch)
        return result
    except Exception as e:
        return {'error': str(e)}

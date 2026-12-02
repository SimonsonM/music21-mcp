"""Optional audio tools; imports stay lazy so the core install stays light."""
import importlib.util
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from urllib.request import urlopen

from music21 import converter, corpus, note, stream

_AUDIO = {'.wav', '.mp3', '.flac', '.ogg'}
_EXTRA = "Install music21-mcp[audio] to use audio tools"
_SF_URL = 'https://raw.githubusercontent.com/mrbumpy409/GeneralUser-GS/main/GeneralUser-GS.sf2'


def _source(file_path, exts):
    from .server import _MAX_BYTES, _safe_path
    path = _safe_path(file_path, exts)
    if not path.is_file() or path.stat().st_size > _MAX_BYTES:
        raise ValueError('Source missing or larger than 20 MB')
    return path


def _soundfont(path):
    from .server import _safe_path
    if path:
        sf = _safe_path(path, {'.sf2'})
        if not sf.is_file():
            raise ValueError(f'SoundFont not found: {sf}')
        return sf
    out = _safe_path('GeneralUser-GS.sf2', {'.sf2'})
    if not out.exists():
        with tempfile.NamedTemporaryFile(dir=out.parent, delete=False) as target:
            temp = Path(target.name)
            try:
                with urlopen(_SF_URL, timeout=60) as response:
                    shutil.copyfileobj(response, target)
                temp.replace(out)
            finally:
                temp.unlink(missing_ok=True)
    return out


def _synthesize(midi_path, sf, out):
    try:
        import fluidsynth
    except (ImportError, OSError):
        fluidsynth = None
    if fluidsynth:
        import mido
        synth = fluidsynth.Synth(gain=0.8, samplerate=44100)
        sid = synth.sfload(str(sf))
        for ch in range(16):   # every channel needs a preset or notes play silently (piano; drums on 10)
            synth.program_select(ch, sid, 128 if ch == 9 else 0, 0)
        channels = set()
        song = mido.MidiFile(str(midi_path))
        current_tempo = 500000
        with wave.open(str(out), 'wb') as wav:
            wav.setnchannels(2); wav.setsampwidth(2); wav.setframerate(44100)
            for msg in mido.merge_tracks(song.tracks):
                seconds = mido.tick2second(msg.time, song.ticks_per_beat, current_tempo)
                if seconds:
                    wav.writeframes(synth.get_samples(int(seconds * 44100)).tobytes())
                if msg.type == 'set_tempo':
                    current_tempo = msg.tempo
                elif msg.type == 'program_change':
                    synth.program_select(msg.channel, sid, 0, msg.program)
                    channels.add(msg.channel)
                elif msg.type == 'note_on' and msg.velocity:
                    synth.noteon(msg.channel, msg.note, msg.velocity)
                elif msg.type in ('note_off', 'note_on'):
                    synth.noteoff(msg.channel, msg.note)
            wav.writeframes(synth.get_samples(44100).tobytes())
        synth.delete()
    elif shutil.which('fluidsynth'):
        subprocess.run(['fluidsynth', '-ni', '-F', str(out), '-r', '44100', str(sf), str(midi_path)],
                       check=True, capture_output=True, text=True)
    else:
        raise RuntimeError('Install music21-mcp[audio] or the fluidsynth binary')


def render_audio(output_path: str, notes: list[str] | None = None, file_path: str | None = None,
                 corpus_work: str | None = None, soundfont: str | None = None) -> dict:
    """Render notes, a score file, or a corpus score to WAV with General MIDI instrument sounds."""
    if sum(x is not None for x in (notes, file_path, corpus_work)) != 1:
        return {'error': 'Give exactly one of notes, file_path or corpus_work'}
    try:
        from .server import _corpus_work, _safe_path
        _safe_path(output_path, {'.wav'})
        if file_path:
            _safe_path(file_path, {'.mid', '.midi', '.xml', '.musicxml', '.mxl'})
        if soundfont:
            _safe_path(soundfont, {'.sf2'})
    except ValueError as e:
        return {'error': str(e)}
    if not importlib.util.find_spec('fluidsynth') and not shutil.which('fluidsynth'):
        return {'error': _EXTRA}
    try:
        out = _safe_path(output_path, {'.wav'})
        if notes is not None:
            score = stream.Stream([note.Note(n) for n in notes])
        elif file_path:
            score = converter.parse(str(_source(file_path, {'.mid', '.midi', '.xml', '.musicxml', '.mxl'})))
        else:
            score = corpus.parse(_corpus_work(corpus_work))
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as folder:
            midi_path = Path(folder) / 'score.mid'
            wav_path = Path(folder) / 'render.wav'
            score.write('midi', fp=str(midi_path))
            _synthesize(midi_path, _soundfont(soundfont), wav_path)
            wav_path.replace(out)
        return {'output_path': str(out), 'size_bytes': out.stat().st_size}
    except Exception as e:
        return {'error': str(e)}


def audio_to_midi(file_path: str, output_path: str) -> dict:
    """Transcribe a WAV, MP3, FLAC or OGG recording to MIDI with Basic Pitch."""
    try:
        from .server import _safe_path
        _safe_path(file_path, _AUDIO)
        _safe_path(output_path, {'.mid', '.midi'})
    except ValueError as e:
        return {'error': str(e)}
    if not importlib.util.find_spec('basic_pitch'):
        return {'error': _EXTRA}
    try:
        src = _source(file_path, _AUDIO)
        out = _safe_path(output_path, {'.mid', '.midi'})
        from basic_pitch.inference import predict
        from basic_pitch import ICASSP_2022_MODEL_PATH
        _, midi, _ = predict(str(src), ICASSP_2022_MODEL_PATH)
        out.parent.mkdir(parents=True, exist_ok=True)
        midi.write(str(out))
        return {'output_path': str(out)}
    except Exception as e:
        return {'error': str(e)}


def analyze_audio(file_path: str) -> dict:
    """Estimate tempo, beat times, chroma-based key and duration of an audio recording."""
    try:
        from .server import _safe_path
        _safe_path(file_path, _AUDIO)
    except ValueError as e:
        return {'error': str(e)}
    if not importlib.util.find_spec('librosa'):
        return {'error': _EXTRA}
    try:
        src = _source(file_path, _AUDIO)
        import librosa
        import numpy as np
        y, sr = librosa.load(str(src))
        bpm, frames = librosa.beat.beat_track(y=y, sr=sr)
        chroma = librosa.feature.chroma_stft(y=y, sr=sr).mean(axis=1)
        major = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
        minor = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
        scores = [(np.corrcoef(chroma, np.roll(profile, offset))[0, 1], offset, mode)
                  for mode, profile in [('major', major), ('minor', minor)] for offset in range(12)]
        _, root, mode = max(scores)
        return {'tempo_bpm': float(np.asarray(bpm).item()),
                'beats': librosa.frames_to_time(frames, sr=sr).tolist(),
                'key': f"{['C','C#','D','E-','E','F','F#','G','A-','A','B-','B'][root]} {mode}",
                'duration_seconds': float(librosa.get_duration(y=y, sr=sr))}
    except Exception as e:
        return {'error': str(e)}

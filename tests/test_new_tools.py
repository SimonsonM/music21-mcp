import base64
import importlib.util
import sys
import types
import wave

import pytest
from music21 import converter, midi, note

import music21_mcp.server as S


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(S, '_ROOT', tmp_path)
    return tmp_path


def test_theory_tools():
    assert S.transpose(['C4'], interval='M3')['notes'] == ['E4']
    assert S.transpose(['C4'], from_key='C', to_key='D')['notes'] == ['D4']
    assert S.identify_chord(['E4', 'G4', 'C5'], 'C')['inversion'] == 1
    assert S.identify_chord(['C4', 'E4', 'G4'], 'C')['roman_numeral'] == 'I'
    assert S.build_chord('F#m7b5')['root'] == 'F#'
    assert S.build_chord('G7/B')['inversion'] == 1
    for mode in ('dorian', 'phrygian', 'lydian', 'mixolydian', 'aeolian',
                 'locrian', 'harmonic minor', 'melodic minor'):
        assert len(S.scale_notes('C', mode)['notes']) == 8
    assert S.interval_between('C4', 'G4')['semitones'] == 7
    assert len(S.roman_to_chords(['ii7', 'V7', 'I'], 'C')['chords']) == 3


def test_minor_cadence_figures():
    assert [c['roman'] for c in S.generate_cadence('a minor', 'plagal')['chords']] == ['iv', 'i']
    assert [c['roman'] for c in S.generate_cadence('a minor', 'deceptive')['chords']] == ['V', 'VI']


def test_counterpoint_first_species():
    cf = ['D4', 'F4', 'E4', 'D4', 'G4', 'F4', 'A4', 'G4', 'F4', 'E4', 'D4']
    result = S.generate_counterpoint(cf, 'd minor')
    assert 'error' not in result
    cp = result['counterpoint']
    assert result['intervals'][0] in (1, 5, 8)
    assert result['intervals'][-1] in (1, 8)
    assert abs(note.Note(cp[-1]).pitch.midi - note.Note(cp[-2]).pitch.midi) in (1, 2)
    leaps = [abs(note.Note(a).pitch.midi - note.Note(b).pitch.midi) for a, b in zip(cp, cp[1:])]
    assert max(leaps) <= 12
    assert sum(x <= 2 for x in leaps) > len(leaps) / 2
    assert not any(i['type'].startswith(('parallel', 'hidden')) for i in
                   S.check_voice_leading([cp, cf])['issues'])


def test_voice_leading_issues():
    result = S.check_voice_leading([['C5', 'D5'], ['F4', 'G4']])
    assert any(x['type'] == 'parallel fifths' and x['index'] == 1 for x in result['issues'])
    assert S.check_voice_leading([['C5'], ['C6']])['issues'][0]['type'] == 'voice crossing'
    assert S.check_voice_leading([['C6'], ['C4'], ['C3']])['issues'][0]['type'] == 'spacing over an octave'


def test_export_paths(root):
    for fmt, suffix in [('musicxml', 'xml'), ('midi', 'mid'), ('abc', 'abc')]:
        result = S.export_notes(['C4', 'E4'], f'notes.{suffix}', fmt)
        assert 'error' not in result and (root / f'notes.{suffix}').is_file()
        assert 'error' in S.export_notes(['C4'], f'../../outside.{suffix}', fmt)
    parsed = converter.parse(str(root / 'notes.abc'))
    assert [n.nameWithOctave for n in parsed.flatten().notes] == ['C4', 'E4']


def test_score_and_written_clarinet(root):
    parts = [{'instrument': 'Violin', 'notes': ['C4:0.5', 'R:1']},
             {'instrument': 'Cello', 'notes': ['C3']},
             {'instrument': 'Piano', 'notes': ['C4']}]
    result = S.build_score(parts, output_path='trio.musicxml')
    assert len(result['parts']) == 3
    assert result['parts'][0]['duration'] == 1.5
    clarinet = S.build_score([{'instrument': 'Clarinet', 'notes': ['C4']}], output_path='cl.musicxml')
    assert 'error' not in clarinet
    written = converter.parse(str(root / 'cl.musicxml'))
    assert written.parts[0].recurse().notes[0].nameWithOctave == 'D4'
    S.build_score([{'instrument': 'Clarinet', 'notes': ['C4']}],
                  output_path='concert.musicxml', concert_pitch=True)
    concert = converter.parse(str(root / 'concert.musicxml'))
    assert concert.parts[0].recurse().notes[0].nameWithOctave == 'C4'
    engraving = S.render_notation('trio.svg', file_path='trio.musicxml', inline=False)
    assert 'error' not in engraving and 'Violin' in (root / 'trio.svg').read_text()
    S.build_score(parts, output_path='trio.mid')
    mf = midi.MidiFile()
    mf.open(str(root / 'trio.mid'))
    mf.read()
    mf.close()
    programs = {int(e.data) for track in mf.tracks for e in track.events
                if e.type == midi.ChannelVoiceMessages.PROGRAM_CHANGE}
    assert {0, 40, 42} <= programs
    assert S.check_ranges([{'instrument': 'Violin', 'notes': ['C3']}])['issues'][0]['suggested_note'] == 'C4'
    assert 'Close matches' in S.build_score([{'instrument': 'Violn', 'notes': ['C4']}])['error']


def test_orchestrate_bach(root):
    result = S.orchestrate(corpus_work='bach/bwv66.6',
                           instruments=['Violin', 'Violin', 'Viola', 'Cello'], output_path='quartet.musicxml')
    assert result['parts'] == ['Violin', 'Violin', 'Viola', 'Violoncello']
    assert (root / 'quartet.musicxml').exists()
    assert 'error' in S.orchestrate(corpus_work='bach/bwv66.6',
                                    instruments=['Violin'] * 4, output_path='../../outside.xml')


@pytest.mark.skipif(importlib.util.find_spec('librosa') is not None, reason='audio extra installed')
def test_audio_extra_missing(root):
    assert 'music21-mcp[audio]' in S.analyze_audio('a.wav')['error']
    assert 'music21-mcp[audio]' in S.audio_to_midi('a.wav', 'a.mid')['error']
    assert 'music21-mcp[audio]' in S.render_audio('a.wav', notes=['C4'])['error']


def test_audio_paths_stay_inside_root(root):
    assert 'error' in S.analyze_audio('../../outside.wav')
    assert 'inside' in S.audio_to_midi('../../outside.wav', 'a.mid')['error']
    assert 'inside' in S.render_audio('../../outside.wav', notes=['C4'])['error']


@pytest.mark.skipif(importlib.util.find_spec('librosa') is None, reason='audio extra not installed')
def test_analyze_audio_wav(root):
    with wave.open(str(root / 'silence.wav'), 'wb') as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(22050)
        out.writeframes(b'\0\0' * 22050)
    result = S.analyze_audio('silence.wav')
    assert result['duration_seconds'] == pytest.approx(1, abs=0.01)


def test_render_inline_mcp_image(root, monkeypatch):
    # The converter is a core wheel in a fresh install; stub its byte output for offline tests.
    png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/lXcAAAAASUVORK5CYII=')
    monkeypatch.setitem(sys.modules, 'resvg_py', types.SimpleNamespace(svg_to_bytes=lambda **kwargs: png))
    result = S.render_notation('inline.svg', notes=['C4'])
    assert result[1].to_image_content().mime_type == 'image/png'
    assert (root / 'inline.svg').exists()

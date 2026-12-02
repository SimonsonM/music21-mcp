"""Regressions found in review: counterpoint rules, silent audio, inline images over a real MCP client."""
import asyncio
import importlib.util

import pytest
from music21 import interval, note

import music21_mcp.server as S

CASES = [
    (["D4", "F4", "E4", "D4", "G4", "F4", "A4", "G4", "F4", "E4", "D4"], "D minor", "above"),
    (["C4", "D4", "F4", "E4", "F4", "G4", "A4", "G4", "E4", "D4", "C4"], "C major", "above"),
    (["D4", "F4", "E4", "D4", "G4", "F4", "A4", "G4", "F4", "E4", "D4"], "D minor", "below"),
    (["A3", "C4", "B3", "D4", "C4", "E4", "D4", "C4", "B3", "A3"], "a minor", "below"),
]


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "_ROOT", tmp_path)
    try:
        import music21_mcp.audio_tools as A
        monkeypatch.setattr(A, "_ROOT", tmp_path, raising=False)
    except ImportError:
        pass
    return tmp_path


@pytest.mark.parametrize("cf,key,position", CASES)
def test_counterpoint_follows_first_species(cf, key, position):
    r = S.generate_counterpoint(cf, key, position)
    line = r["counterpoint"]
    ivs = r["intervals"]
    assert ivs[0] in ((1, 5, 8) if position == "above" else (1, 8))
    assert ivs[-1] in (1, 8)
    for a, b in zip(line, line[1:], strict=False):
        mi = interval.Interval(note.Note(a), note.Note(b))
        assert a != b, "repeated note"
        assert mi.specifier not in (interval.Specifier.AUGMENTED, interval.Specifier.DIMINISHED), f"{a}->{b}"
        assert abs(mi.semitones) <= 12
    voices = [line, cf] if position == "above" else [cf, line]
    assert S.check_voice_leading(voices)["issues"] == []


def test_minor_cadence_uses_leading_tone():
    r = S.generate_counterpoint(*CASES[0])
    assert r["counterpoint"][-2] == "C#5"


@pytest.mark.skipif(importlib.util.find_spec("fluidsynth") is None, reason="audio extra not installed")
def test_render_audio_is_not_silent(root):
    import numpy as np
    import soundfile as sf
    r = S.render_audio("c.wav", notes=["C4", "E4", "G4", "C5"])
    y, _ = sf.read(r["output_path"])
    assert np.abs(y).max() > 0.01


def test_inline_notation_over_mcp_client():
    pytest.importorskip("resvg_py")
    from fastmcp import Client

    async def run():
        async with Client(S.mcp) as c:
            r = await c.call_tool("render_notation", {"output_path": "i.svg", "notes": ["C4", "E4", "G4"]})
            return [x.type for x in r.content] + [getattr(x, "text", "")[:200] for x in r.content]

    assert "image" in asyncio.run(run())

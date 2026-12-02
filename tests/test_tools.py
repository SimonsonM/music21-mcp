import pytest

import music21_mcp.server as S


def call(tool, *a, **k):
    return getattr(tool, "fn", tool)(*a, **k)


@pytest.fixture(autouse=True)
def music_root(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "_ROOT", tmp_path)
    return tmp_path


@pytest.mark.parametrize("text,expected", [
    ("C", "C major"), ("a", "a minor"), ("C major", "C major"), ("a minor", "a minor"),
    ("Bb major", "B- major"), ("F#m", "f# minor"), ("F# minor", "f# minor"), ("Eb Major", "E- major"),
])
def test_parse_key(text, expected):
    assert str(S.parse_key(text)) == expected


def test_parse_key_rejects_garbage():
    with pytest.raises(ValueError):
        S.parse_key("H minor")


def test_chord_progression_one_entry_per_chord():
    r = call(S.analyze_chord_progression, ["C", "Am", "F", "G7", "C"], "C major")
    assert r["roman_numerals"] == ["I", "vi", "IV", "V7", "I"]
    assert r["functions"] == ["tonic", "tonic", "predominant", "dominant", "tonic"]
    assert r["ends_with_cadence"] == "authentic"


def test_minor_key_cadence_resolves_to_minor_tonic():
    r = call(S.generate_cadence, "a minor", "authentic")
    assert r["chords"][-1]["chord"] == "A-minor triad"


def test_midi_roundtrip_and_time_signature(music_root):
    assert call(S.score_to_midi, ["C4", "E4", "G4"], "t.mid")["note_count"] == 3
    r = call(S.analyze_score_file, "t.mid")
    assert r["time_signature"] == "4/4" and r["key"] == "C major"


@pytest.mark.parametrize("path", ["/etc/passwd", "../../outside.mid", "/tmp/elsewhere.mid"])
def test_file_tools_stay_inside_root(path):
    assert "error" in call(S.analyze_score_file, path)
    assert "error" in call(S.score_to_midi, ["C4"], path)


def test_search_corpus_and_analyze():
    r = call(S.search_corpus, "bwv66.6")
    work = r["works"][0]["work"]
    assert work == "bach/bwv66.6"
    a = call(S.analyze_corpus_work, work)
    assert a["key"] == "f# minor" and a["parts"] == ["Soprano", "Alto", "Tenor", "Bass"]


@pytest.mark.parametrize("work", ["/etc/passwd", "../../x", "C:/Windows/win.ini"])
def test_corpus_rejects_paths(work):
    assert "error" in call(S.analyze_corpus_work, work)


def test_render_notes_to_svg(music_root):
    r = call(S.render_notation, "c.svg", notes=["C4", "E4", "G4", "C5"], inline=False)
    assert r["pages"] == 1 and (music_root / "c.svg").read_text().startswith("<svg")


def test_render_corpus_measures(music_root):
    r = call(S.render_notation, "bach.svg", corpus_work="bach/bwv66.6", measures="1-4", include_svg=True, inline=False)
    assert r["svg"].startswith("<svg") and r["svg_bytes"] > 1000


def test_render_needs_exactly_one_source():
    assert "error" in call(S.render_notation, "x.svg")
    assert "error" in call(S.render_notation, "x.svg", notes=["C4"], corpus_work="bach/bwv66.6")


def test_render_output_must_be_svg_inside_root():
    assert "error" in call(S.render_notation, "x.mid", notes=["C4"])
    assert "error" in call(S.render_notation, "/tmp/evil.svg", notes=["C4"])


def test_render_inline_returns_png(music_root):
    pytest.importorskip("resvg_py")
    r = call(S.render_notation, "inline.svg", corpus_work="bach/bwv66.6", measures="1-2")
    info, image = r[0], r[1]
    assert info["pages"] >= 1
    assert image.to_image_content().mime_type == "image/png"

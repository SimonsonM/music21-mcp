import asyncio
import json

from music21_mcp import connect


def test_setup_adds_entry_and_keeps_other_servers(tmp_path):
    cfg = tmp_path / "claude_desktop_config.json"
    cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}))
    msg = connect.add_to_desktop(cfg, {"command": "/bin/music21-mcp", "args": []}, None)
    data = json.loads(cfg.read_text())
    assert "added" in msg
    assert data["mcpServers"]["other"] == {"command": "x"} and data["theme"] == "dark"
    assert data["mcpServers"]["music21"]["command"] == "/bin/music21-mcp"
    assert list(tmp_path.glob("claude_desktop_config.backup-*.json"))


def test_setup_creates_missing_config_with_music_folder(tmp_path):
    cfg = tmp_path / "Claude" / "claude_desktop_config.json"
    connect.add_to_desktop(cfg, {"command": "m", "args": []}, "/music")
    assert json.loads(cfg.read_text())["mcpServers"]["music21"]["env"] == {"MUSIC21_MCP_ROOT": "/music"}


def test_setup_refuses_to_overwrite_broken_json(tmp_path):
    cfg = tmp_path / "claude_desktop_config.json"
    cfg.write_text("{broken")
    assert "Not changed" in connect.add_to_desktop(cfg, {"command": "m", "args": []}, None)
    assert cfg.read_text() == "{broken"


def test_server_lists_tools_over_mcp():
    from fastmcp import Client
    from music21_mcp.server import mcp

    async def names():
        async with Client(mcp) as client:
            return {t.name for t in await client.list_tools()}

    tools = asyncio.run(names())
    assert {"detect_key", "search_corpus", "render_notation", "score_to_midi",
            "transpose", "identify_chord", "build_chord", "scale_notes", "interval_between",
            "roman_to_chords", "check_voice_leading", "export_notes", "build_score",
            "check_ranges", "orchestrate", "render_audio", "audio_to_midi", "analyze_audio"} <= tools

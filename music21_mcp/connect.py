"""`music21-mcp setup`: connect the server to Claude Desktop (and Claude Code if installed).

Adds one entry to Claude Desktop's config file, keeps a backup of the old file, and leaves every other
server in that file untouched. Run it again any time; it only updates its own entry.
"""
import argparse
import datetime as dt
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

NAME = "music21"


def desktop_config_path() -> Path:
    system = platform.system()
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    if system == "Windows":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "Claude" / "claude_desktop_config.json"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "Claude" / "claude_desktop_config.json"


def server_command() -> dict:
    """The command Claude should launch: the installed `music21-mcp` executable, else this Python."""
    exe = shutil.which("music21-mcp")
    if exe:
        return {"command": exe, "args": []}
    return {"command": sys.executable, "args": ["-m", "music21_mcp.server"]}


def add_to_desktop(path: Path, entry: dict, music_root: str | None) -> str:
    config = {}
    if path.exists():
        text = path.read_text(encoding="utf-8").strip()
        if text:
            try:
                config = json.loads(text)
            except json.JSONDecodeError:
                return f"Not changed: {path} isn't valid JSON. Fix or delete it, then run setup again."
        backup = path.with_suffix(f".backup-{dt.datetime.now():%Y%m%d-%H%M%S}.json")
        shutil.copy2(path, backup)
    if music_root:
        entry = {**entry, "env": {"MUSIC21_MCP_ROOT": music_root}}
    config.setdefault("mcpServers", {})[NAME] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return f"Claude Desktop: added '{NAME}' to {path}. Quit and reopen Claude Desktop to load it."


def add_to_claude_code(entry: dict) -> str | None:
    claude = shutil.which("claude")
    if not claude:
        return None
    subprocess.run([claude, "mcp", "remove", NAME, "--scope", "user"], capture_output=True)
    r = subprocess.run([claude, "mcp", "add", NAME, "--scope", "user", "--", entry["command"], *entry["args"]],
                       capture_output=True, text=True)
    return f"Claude Code: added '{NAME}'." if r.returncode == 0 else f"Claude Code: skipped ({(r.stderr or r.stdout).strip()[:120]})"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="music21-mcp setup", description=__doc__.splitlines()[0])
    ap.add_argument("--config", help="path to claude_desktop_config.json (default: this OS's standard location)")
    ap.add_argument("--music-folder", help="folder the file tools may use (default ~/Music/music21-mcp)")
    ap.add_argument("--no-claude-code", action="store_true", help="don't register with Claude Code")
    ap.add_argument("--print", action="store_true", help="only print the config snippet")
    args = ap.parse_args(argv)
    entry = server_command()
    if args.print:
        print(json.dumps({"mcpServers": {NAME: entry}}, indent=2))
        return 0
    print(add_to_desktop(Path(args.config) if args.config else desktop_config_path(), entry, args.music_folder))
    if not args.no_claude_code:
        msg = add_to_claude_code(entry)
        if msg:
            print(msg)
    print('Try asking Claude: "Find Bach chorale BWV 66.6 and show me the first four measures as sheet music."')
    return 0


if __name__ == "__main__":
    sys.exit(main())

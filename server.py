"""Compatibility shim: older Claude Desktop configs run `python server.py`."""
from music21_mcp.server import *  # noqa: F401,F403
from music21_mcp.server import main, parse_key, _ROOT  # noqa: F401

if __name__ == "__main__":
    main()

# music21-mcp installer for Windows (PowerShell).
#   powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/SimonsonM/music21-mcp/main/install.ps1 | iex"
# Installs uv (if missing), installs music21-mcp as a command, then connects it to Claude Desktop / Claude Code.
$ErrorActionPreference = "Stop"
$Repo = "git+https://github.com/SimonsonM/music21-mcp"

function Say($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Say "Installing uv (Python package manager from Astral)"
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}

Say "Installing music21-mcp"
uv tool install --force --python 3.12 $Repo
$env:Path = "$(uv tool dir --bin);$env:Path"

Say "Connecting it to Claude"
music21-mcp setup @args

Say "Done. Quit and reopen Claude Desktop (from the system tray), then ask it something like:"
Write-Host '    "Find Bach chorale BWV 66.6, tell me its key, and show the first four measures as sheet music."'

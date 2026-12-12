# AI Clip Factory

Offline Windows desktop application for finding meaningful short clips in long vertical videos.

## Requirements
- Windows 10 Pro, x64
- Python 3.10+ for development
- FFmpeg (bundled in release builds)
- CPU-first processing; optional compatible local model adapters

## Development
```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
python -m ai_clip_factory
```

## Product scope
The application follows the approved AI Clip Factory v1.2 specification. It does not create subtitles, remove pauses, add hooks, upload media, or modify source videos.

## Current status
Initial application foundation: project creation, source-video validation, persistent project metadata, and the Russian desktop shell. AI analysis, preview editing, and export are being implemented in subsequent milestones.

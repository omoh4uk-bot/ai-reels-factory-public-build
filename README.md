# AI Clip Factory v1.2

Windows desktop application for finding meaningful, self-contained clips in long vertical videos and exporting only the fragments selected by the user.

## Current implementation
- Russian desktop interface with project creation, source import and autosave.
- Vertical 9:16 H.264 / HEVC source validation.
- Local Whisper transcription (Tiny / Base / Small, CPU INT8).
- Local Qwen GGUF semantic analysis with global timestamps and chunk overlap.
- Candidate list, recommendations, editable boundaries and selection.
- Embedded preview and separate H.264/AAC MP4 export.
- Project settings, disk warnings, stop controls and safe deletion flows.

## Development environment
Windows 10/11 x64, Python 3.10+ and FFmpeg.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev,speech,semantic]"
python -m ai_clip_factory
```

Whisper model folders are selected in the application and must contain the local Tiny/Base/Small model files. Select a compatible Qwen2.5 Instruct GGUF file in the application. FFmpeg/FFprobe must be available on PATH during development.

## Offline and release status
The application code uses local inference and does not send video, audio, transcripts or projects to cloud services. A complete offline installer still requires bundling and licensing review of FFmpeg, Python/Qt runtime, Whisper model assets and Qwen GGUF assets.

The repository is a development build, not a release installer. Performance, codecs, cancellation/recovery and offline installation must still be verified on the target PC (Intel Core i5-3550, 16 GB RAM, NVIDIA GTX 560 Ti). The approved v1.2 specification is the acceptance baseline.

## Windows release build (build machine only)

Install Inno Setup 6, then run PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File tools/build_windows.ps1
```

The script prepares FFmpeg/FFprobe and local Whisper/Qwen assets, builds a PyInstaller folder, and invokes Inno Setup. It downloads several gigabytes on the build machine. It does not make the installed application download models or media at runtime.

A release must not be distributed until the exact FFmpeg build license, all package/model notices, installer contents, offline startup, codecs and target-PC performance have been reviewed and verified. The current repository is still a development build.

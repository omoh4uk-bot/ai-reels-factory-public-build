# FFmpeg runtime

Release builds must place the matching Windows x64 `ffmpeg.exe` and `ffprobe.exe` under `resources/ffmpeg/bin/`. The application resolves these bundled binaries first. A PATH lookup is permitted only for development runs; a frozen release fails with a clear message if a bundled executable is missing.

The installer must include the FFmpeg build and its required DLLs. The user must not install FFmpeg or add it to PATH manually.

## Reproducible build input

`tools/prepare_ffmpeg.py` downloads the pinned FFmpeg 8.1.4 Windows x64 GPL shared archive from the FFmpeg-Builds GitHub release dated 2026-12-10. It verifies the archive SHA-256 before extraction and copies the complete `bin` directory plus the bundled license file. Do not replace the pinned URL or checksum without reviewing the archive contents, codec support, and exact license terms.

The selected shared GPL build is used to retain the required H.264 encoding capability and runtime DLLs. Its redistribution obligations must be reviewed before any public release; successful packaging is not legal approval.

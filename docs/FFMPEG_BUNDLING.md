# FFmpeg runtime

Release builds must place the matching Windows x64 `ffmpeg.exe` and `ffprobe.exe` under `resources/ffmpeg/bin/`. The application resolves these bundled binaries first. A PATH lookup is permitted only for development runs; a frozen release fails with a clear message if a bundled executable is missing.

The installer must include the FFmpeg build and its required DLLs. The user must not install FFmpeg or add it to PATH manually.

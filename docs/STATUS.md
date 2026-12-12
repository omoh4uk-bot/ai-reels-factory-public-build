# Development status

## Implemented
- Russian-language Windows desktop shell with dark grey/yellow styling.
- Project creation, listing, rename, source import, project folders and JSON autosave/restore.
- Input validation: vertical 9:16, H.264 / HEVC, FFprobe metadata.
- Local Whisper Tiny / Base / Small adapter, Russian transcription, CPU INT8, cancellable background work.
- Local Qwen GGUF adapter, 1.5B / 3B-compatible models, long transcript chunks with global timestamps, candidate deduplication.
- Candidate list with selection, editable titles and start/end boundaries, recommendation and explanation.
- Embedded video preview, play/pause, timeline seeking and frame stepping.
- Separate selected-clip export to MP4 H.264/AAC, quality presets, temporary output and cancellation.
- Disk-space warnings, project folder / clips folder opening, safe project deletion choices.
- Event log file for analysis and export operations.
- Windows GitHub Actions test workflow.

## In progress / not yet complete
- Timeline zoom, word-level boundary alignment and complete playback hotkeys.
- Full model catalogue: install/remove custom models, protect bundled models, and built-in Tiny/Base/Small plus Qwen 1.5B/3B assets.
- Bundled FFmpeg, model runtimes and offline model files in the Windows installer.
- First-run setup wizard, progress ETA, sound notification preferences and safe restart/resume.
- Full event-log viewer and project status metadata.
- Automated media fixtures for H.264/HEVC, audio preservation, output FPS and codec acceptance.
- Target-PC performance tests on Intel Core i5-3550 / 16 GB RAM / GTX 560 Ti.

The repository contains a development build, not a release installer. The approved AI Clip Factory v1.2 specification remains the acceptance baseline. Do not treat model inference or offline installation as validated until target-machine tests pass.

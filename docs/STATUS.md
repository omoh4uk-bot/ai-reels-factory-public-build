# Development status

## Implemented
- Russian-language Windows desktop shell with dark grey/yellow styling.
- Project creation, listing, rename, source import, project folders and JSON autosave/restore.
- Project list shows last-opened date, source/output counts and last operation.
- Input validation: vertical 9:16, H.264 / HEVC, FFprobe metadata.
- Local Whisper Tiny / Base / Small adapter, Russian transcription, CPU INT8, no runtime downloads.
- Local Qwen GGUF adapter, 1.5B / 3B-compatible models, long transcript chunks with global timestamps, candidate deduplication and speech-boundary alignment.
- Qwen model manager: list installed models, add compatible GGUF files, protect bundled models, confirm custom-model removal.
- Candidate list with selection, editable titles and start/end boundaries, recommendation and explanation.
- Embedded video preview, play/pause, seeking, timeline zoom, frame stepping and Space/arrow shortcuts.
- Separate selected-clip export to MP4 H.264/AAC, quality presets, audio sample-rate/channel preservation, temporary output and cancellation.
- FFprobe validation of every rendered MP4 before it is committed to the Clips folder; recovered exports are re-validated before being skipped.
- Existing export files are not overwritten; output names and in-progress temporary files are unique.
- Export plans and per-clip completion states are atomically checkpointed; interrupted exports resume without re-rendering completed clips. The final checkpoint is removed only after the completed project state is saved.
- Project manifests, app settings, transcript checkpoints, Qwen chunk checkpoints and export checkpoints use flushed atomic replacement to reduce corruption after interruption.
- The “delete project but keep videos” operation stages the copy before removing project data; copy failure leaves the original project untouched.
- Disk-space warnings, project folder / clips folder opening, safe project deletion choices.
- Event log file for analysis and export operations.
- Analysis/export progress percentage with a rough ETA, plus optional sound notifications.
- Bundled FFmpeg/FFprobe resolver; scripts to prepare full FFmpeg runtime assets and offline Whisper/Qwen models.
- First-run diagnostics for project storage, free disk, FFmpeg/FFprobe and Whisper/Qwen models.
- Bundled Whisper/Qwen resource paths are resolved consistently from the packaged resources directory.
- Windows PyInstaller + Inno Setup build scripts with fail-fast command checks, plus a fail-closed preflight for FFmpeg binaries/DLLs, all five model files and their license notices before packaging; verifier has dedicated passing-path and missing-resource tests.
- Windows GitHub Actions checks: source compilation, desktop import, window construction and unit tests.

## In progress / not yet complete
- Execute the Windows packaging scripts with actual model assets and FFmpeg binaries; verify the complete installer on a clean offline Windows machine.
- Final runtime dependency packaging and a clean-machine offline installation check.
- Validate analysis/export resume behavior with long real-world media and injected process failures.
- Full event-log viewer and detailed operation status.
- Installer build and release pipeline.
- Run full real-media H.264/HEVC decode and export acceptance fixtures, including output FPS/audio and failure recovery.
- Target-PC performance tests on Intel Core i5-3550 / 16 GB RAM / GTX 560 Ti.

The repository contains a development build, not a release installer. The approved AI Clip Factory v1.2 specification remains the acceptance baseline. Do not treat model inference or offline installation as validated until target-machine tests pass.

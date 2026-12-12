# Development status

## Implemented foundation
- Project creation and project folder layout: Source, Clips, Settings, Logs.
- Atomic JSON project persistence and project restoration.
- Source-video probing and validation for vertical 9:16 H.264 / HEVC.
- Local Whisper adapter (Tiny / Base / Small), CPU INT8, Russian transcription.
- Sequential Qwen GGUF adapter for 1.5B / 3B-compatible local models.
- Long-transcript chunking with global timestamps and overlap.
- Candidate extraction, utterance-boundary alignment, and duplicate suppression.
- Background analysis thread with Stop support.
- Candidate list with selection and editable title/time values.
- MP4 H.264/AAC export engine with temporary output and cancellation.

## Not yet complete
- Integrated video playback, timeline zoom, frame stepping, and keyboard controls.
- Full model management/settings screens and bundled model/runtime packaging.
- Multi-clip export UI, export presets, progress/ETA, and safe resume.
- Disk-space warnings, delete-project flows, event log viewer, first-run wizard.
- Windows installer and target-machine performance/acceptance tests.

The application is not yet a release build. The approved specification remains the acceptance baseline.

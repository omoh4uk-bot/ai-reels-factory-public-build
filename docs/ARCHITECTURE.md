# Architecture

- `domain.py`: project and clip data structures.
- `project_store.py`: project folders and atomic JSON autosave.
- `media.py`: FFprobe inspection and 9:16 / H.264 / HEVC validation.
- `speech.py`: lazy-loaded faster-whisper, CPU INT8, Russian transcription.
- `semantic.py`: local Qwen adapter, global timestamp chunks, candidate deduplication.
- `render.py`: H.264/AAC MP4 export with temporary output and cancellation.
- `app.py`: Russian Qt desktop interface.

Heavy model dependencies are optional and loaded only when the corresponding operation starts. No cloud services are used.

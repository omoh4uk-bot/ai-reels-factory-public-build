# Third-party notices

This file must be completed and checked against the exact binaries and model revisions before distributing a release.

- Python packages: include the license notices for every bundled dependency. The release build should generate and retain a package inventory.
- Whisper model assets from Systran/faster-whisper: retain the upstream repository license and model notices with the downloaded assets.
- Qwen2.5 Instruct GGUF model assets: retain the upstream Apache-2.0 license files downloaded by tools/prepare_models.py.
- FFmpeg: the release builder must place the exact build's complete license and configuration notices at resources/ffmpeg/LICENSE.txt. Verify whether the selected build is LGPL or GPL and include applicable source-offer obligations.

Do not distribute a release until the exact binary and model licenses, notices, and redistribution terms have been reviewed. Uninstalling the application must not remove user projects, source videos, exported clips, or user-added models.

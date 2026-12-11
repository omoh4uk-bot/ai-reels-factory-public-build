# Windows installer

The installer definition is `installer/AIReelsFactory.iss`. It is built in the Windows smoke workflow after the Nuitka standalone directory passes its layout and GUI-startup checks.

## Installer behavior

- Creates a per-user installation under `%LOCALAPPDATA%\\Programs\\AI Reels Factory`; administrator rights are not requested.
- Adds a Start Menu shortcut and offers an optional desktop shortcut.
- Installs the complete standalone application directory, including bundled models and local runtimes.
- Uses the Russian Inno Setup wizard and can launch the app after installation.

## Build validation

The workflow installs Inno Setup on the Windows build runner, compiles the script, checks that the setup executable exists, and uploads a private CI smoke artifact. This is a packaging test, not yet a release installer.

## Release blockers

Before distributing the installer outside the private development repository, complete the third-party license and corresponding-source review for the exact FFmpeg GPL build and all bundled components. Confirm that the required source code, build configuration, and notices are provided with the distribution. See [FFmpeg bundling](FFMPEG_BUNDLING.md) and [model licenses](MODEL_LICENSES.md).

The final installer also remains subject to a full acceptance run on the target Windows 10 PC. The CI smoke test cannot establish playback compatibility, model inference performance, or export speed on the user's hardware.

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Could not upgrade pip.' }
python -m pip install -e '.[speech,build]'
if ($LASTEXITCODE -ne 0) { throw 'Could not install application build dependencies.' }
$env:FORCE_CMAKE = '1'
$env:CMAKE_ARGS = '-DGGML_NATIVE=OFF -DGGML_AVX=ON -DGGML_AVX2=OFF -DGGML_AVX512=OFF -DGGML_FMA=OFF -DGGML_F16C=OFF'
python -m pip install --no-cache-dir --no-binary=llama-cpp-python 'llama-cpp-python>=0.2.80'
if ($LASTEXITCODE -ne 0) { throw 'Could not build the CPU-compatible Qwen runtime. Install Visual Studio C++ Build Tools and CMake on the build machine.' }
Remove-Item Env:FORCE_CMAKE
Remove-Item Env:CMAKE_ARGS
$Ffmpeg = Join-Path $Root 'resources/ffmpeg/bin/ffmpeg.exe'
$Ffprobe = Join-Path $Root 'resources/ffmpeg/bin/ffprobe.exe'
$License = Join-Path $Root 'resources/ffmpeg/LICENSE.txt'
$FfmpegDlls = Join-Path $Root 'resources/ffmpeg/bin'
$HasFfmpegDll = (Get-ChildItem -Path $FfmpegDlls -Filter '*.dll' -File -ErrorAction SilentlyContinue | Select-Object -First 1) -ne $null
if (!(Test-Path $Ffmpeg) -or !(Test-Path $Ffprobe) -or !$HasFfmpegDll -or !(Test-Path $License)) {
    Write-Host 'Preparing complete FFmpeg runtime binaries and license for this build machine.'
    python tools/prepare_ffmpeg.py --destination (Join-Path $Root 'resources/ffmpeg/bin')
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare FFmpeg binaries.' }
}
if (!(Test-Path $Ffmpeg) -or !(Test-Path $Ffprobe)) { throw 'FFmpeg and FFprobe binaries were not prepared.' }
$HasFfmpegDll = (Get-ChildItem -Path $FfmpegDlls -Filter '*.dll' -File -ErrorAction SilentlyContinue | Select-Object -First 1) -ne $null
if (!$HasFfmpegDll) { throw 'FFmpeg DLL dependencies are missing.' }
if (!(Test-Path $License)) { throw 'FFmpeg license file missing. Review the exact build license before packaging.' }
$Models = Join-Path $Root 'resources/models'
$WhisperTiny = Join-Path $Models 'whisper/tiny/model.bin'
$Whisper = Join-Path $Models 'whisper/base/model.bin'
$WhisperSmall = Join-Path $Models 'whisper/small/model.bin'
$Qwen15 = Join-Path $Models 'qwen/qwen2.5-1.5b-instruct.gguf'
$Qwen3 = Join-Path $Models 'qwen/qwen2.5-3b-instruct.gguf'
$WhisperAssetsMissing = @(
    (Join-Path $Models 'whisper/tiny/config.json'),
    (Join-Path $Models 'whisper/base/config.json'),
    (Join-Path $Models 'whisper/small/config.json')
) | Where-Object { !(Test-Path $_) }
foreach ($Size in @('tiny','base','small')) {
    $NoticeFiles = Get-ChildItem -Path (Join-Path $Models "whisper/$Size") -File -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^(LICENSE|COPYING|NOTICE)' }
    if (!$NoticeFiles) { $WhisperAssetsMissing += "whisper/$Size license/notice" }
}
$QwenLicensesMissing = !(Test-Path (Join-Path $Models 'qwen/qwen2.5-1.5b-instruct.gguf.LICENSE')) -or !(Test-Path (Join-Path $Models 'qwen/qwen2.5-3b-instruct.gguf.LICENSE'))
$QwenDuplicates = @(Get-ChildItem -Path (Join-Path $Models 'qwen') -Filter 'qwen2.5-*-instruct-q4_k_m.gguf' -File -ErrorAction SilentlyContinue)
if ($QwenDuplicates.Count -gt 0 -or !(Test-Path $WhisperTiny) -or !(Test-Path $Whisper) -or !(Test-Path $WhisperSmall) -or !(Test-Path $Qwen15) -or !(Test-Path $Qwen3) -or !(Test-Path (Join-Path $Models 'MODEL_SOURCES.json')) -or $WhisperAssetsMissing.Count -gt 0 -or $QwenLicensesMissing) {
    python tools/prepare_models.py --destination $Models
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare offline AI models.' }
}
# Clean cache metadata left by previous builds as well as fresh model preparation.
Get-ChildItem -Path $Models -Directory -Force -Recurse -Filter '.cache' -ErrorAction SilentlyContinue |
    Sort-Object { $_.FullName.Length } -Descending |
    Remove-Item -Recurse -Force
foreach ($File in @($WhisperTiny,$Whisper,$WhisperSmall,$Qwen15,$Qwen3)) { if (!(Test-Path $File)) { throw "Missing model asset: $File" } }
python tools/verify_release_assets.py --resources (Join-Path $Root 'resources')
if ($LASTEXITCODE -ne 0) { throw 'Offline release asset/license verification failed. Packaging stopped.' }
if (Test-Path 'build') { Remove-Item 'build' -Recurse -Force }
if (Test-Path 'dist/AI Clip Factory') { Remove-Item 'dist/AI Clip Factory' -Recurse -Force }
# PyInstaller's PySide6 hooks collect the explicitly imported Qt modules and required plugins.
# Avoid --collect-all PySide6: it also bundles unused QtWebEngine/QtPdf stacks and resources.
pyinstaller --noconfirm --clean --windowed --onedir --name 'AI Clip Factory' --collect-all faster_whisper --collect-all ctranslate2 --collect-all tokenizers --collect-all llama_cpp --add-data 'resources;resources' src/ai_clip_factory/__main__.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller packaging failed.' }
$LicenseDir = Join-Path $Root 'dist/AI Clip Factory/licenses'
New-Item -ItemType Directory -Force $LicenseDir | Out-Null
Copy-Item (Join-Path $Root 'docs/THIRD_PARTY_NOTICES.md') $LicenseDir
pip-licenses --format=plain-vertical --output-file (Join-Path $LicenseDir 'PYTHON-LICENSES.txt')
if ($LASTEXITCODE -ne 0) { throw 'Could not generate Python dependency license inventory.' }
# Measure the staged onedir payload before Inno Setup compression; categories are disjoint.
python tools/report_bundle_sizes.py 'dist/AI Clip Factory' --output 'dist/bundle-size-report.txt'
if ($LASTEXITCODE -ne 0) { throw 'Could not generate the staged bundle size report.' }
$Iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if (!$Iscc) { throw 'PyInstaller build complete. Install Inno Setup 6 and run ISCC.exe installer.iss.' }
& $Iscc.Source (Join-Path $Root 'installer.iss')
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed: $LASTEXITCODE" }

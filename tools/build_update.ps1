$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

# Build only the application executable. Do not prepare/download FFmpeg or AI models.
python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Could not upgrade pip.' }

python -m pip install -e '.[speech,build]'
if ($LASTEXITCODE -ne 0) { throw 'Could not install application build dependencies.' }

# Match the CPU-compatible Qwen runtime used by the full Windows package.
$env:FORCE_CMAKE = '1'
$env:CMAKE_ARGS = '-DGGML_NATIVE=OFF -DGGML_AVX=ON -DGGML_AVX2=OFF -DGGML_AVX512=OFF -DGGML_FMA=OFF -DGGML_F16C=OFF'
python -m pip install --no-cache-dir --no-binary=llama-cpp-python 'llama-cpp-python>=0.2.80'
if ($LASTEXITCODE -ne 0) { throw 'Could not build the CPU-compatible Qwen runtime.' }
Remove-Item Env:FORCE_CMAKE
Remove-Item Env:CMAKE_ARGS

if (Test-Path 'build') { Remove-Item 'build' -Recurse -Force }
if (Test-Path 'dist/AI Clip Factory') { Remove-Item 'dist/AI Clip Factory' -Recurse -Force }

# Intentionally omit --add-data resources; the updater preserves the installed
# _internal/resources tree (models and FFmpeg) and replaces only the app EXE.
pyinstaller --noconfirm --clean --windowed --onedir --name 'AI Clip Factory' --collect-all faster_whisper --collect-all ctranslate2 --collect-all tokenizers --collect-all llama_cpp src/ai_clip_factory/__main__.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller code-only packaging failed.' }

$Exe = Join-Path $Root 'dist/AI Clip Factory/AI Clip Factory.exe'
if (!(Test-Path $Exe)) { throw 'The code-only application executable was not created.' }
$SizeMB = [math]::Round((Get-Item $Exe).Length / 1MB, 1)
Write-Host "Code-only executable ready: $SizeMB MB"

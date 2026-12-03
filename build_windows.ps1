param(
    [switch]$SkipInstall,
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"
$python = if ($Python) { $Python } elseif (Test-Path ".\.venv\Scripts\python.exe") { ".\.venv\Scripts\python.exe" } else { "python" }

if (-not $SkipInstall) {
    & $python -m pip install --upgrade pip
    & $python -m pip install -r requirements.txt
    & $python -m pip install "pyinstaller>=6.10"
}

# The speech model is not bundled: the app downloads it once on first launch.
& $python -m PyInstaller `
    --noconfirm `
    --clean `
    --windowed `
    --onefile `
    --name SuperFlow `
    --icon app_icon.ico `
    --paths app `
    --add-data "app/assets;app/assets" `
    --collect-data onnx_asr `
    --copy-metadata onnx-asr `
    --copy-metadata onnxruntime `
    --exclude-module tkinter `
    --exclude-module matplotlib `
    --exclude-module PIL `
    --exclude-module pytest `
    --exclude-module pyarrow `
    --exclude-module hf_xet `
    --exclude-module faster_whisper `
    --exclude-module av `
    app\main.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

Write-Host "Build complete: dist\SuperFlow.exe"

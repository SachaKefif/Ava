$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = ".\.venv\Scripts\python.exe"
if (Get-Process Ava -ErrorAction SilentlyContinue) { throw "Quit Ava before rebuilding." }
& $python -m pytest -q
if ($LASTEXITCODE) { throw "Tests failed" }
& $python -m scripts.icon
if ($LASTEXITCODE) { throw "Icon failed" }
& $python -c "import comtypes.client; comtypes.client.GetModule('UIAutomationCore.dll')"
if ($LASTEXITCODE) { throw "UI Automation bindings failed" }
& $python -m PyInstaller --noconfirm --onedir --windowed --name Ava --icon .cache\Ava.ico --noupx `
  --collect-all vosk --collect-data piper_tts --hidden-import piper_tts.espeakbridge `
  --collect-data faster_whisper --collect-all ctranslate2 --collect-data dateparser --collect-data pint `
  --collect-all pycaw --collect-submodules winrt.windows --collect-data winrt --collect-data tzdata `
  --hidden-import comtypes.gen.UIAutomationClient --hidden-import win32timezone --hidden-import win32com.client.dynamic --copy-metadata faster-whisper `
  --copy-metadata ollama --copy-metadata huggingface_hub --copy-metadata tokenizers main.py
if ($LASTEXITCODE) { throw "Build failed" }
Write-Host "Built $PSScriptRoot\dist\Ava\Ava.exe"

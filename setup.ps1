param([string]$ModelRoot = "D:\Ava\models",[string]$Whisper = "base")
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Check-AvaCommand {
    if ($LASTEXITCODE -ne 0) { throw "Ava installation failed ($LASTEXITCODE)" }
}
if (-not (Test-Path .venv\Scripts\python.exe)) {
    py -3.11 -m venv .venv
    Check-AvaCommand
}
$python = ".\.venv\Scripts\python.exe"
& $python -c "import sys,platform;assert sys.version_info[:2]==(3,11) and platform.machine()=='AMD64'"
Check-AvaCommand
$env:PIP_CACHE_DIR = "$PSScriptRoot\.cache\pip"
$env:UV_CACHE_DIR = "$PSScriptRoot\.cache\uv"
if (Get-Command uv -ErrorAction SilentlyContinue) {
    uv pip install --python $python --dry-run -r requirements.txt
    Check-AvaCommand
    uv pip install --python $python -r requirements.txt
    Check-AvaCommand
} else {
    & $python -m pip install --dry-run -r requirements.txt
    Check-AvaCommand
    & $python -m pip install -r requirements.txt
    Check-AvaCommand
}
& $python -m pip check
Check-AvaCommand
& $python scripts\models.py --root $ModelRoot --whisper $Whisper
Check-AvaCommand
if ($PSBoundParameters.ContainsKey("ModelRoot") -or $PSBoundParameters.ContainsKey("Whisper")) {
    & $python -c "from ava.config import Settings;import sys;c=Settings.load();c.models=sys.argv[1];c.whisper=sys.argv[2];Settings.model_validate(c.model_dump()).save()" $ModelRoot $Whisper
    Check-AvaCommand
}
& $python -m pytest -q
Check-AvaCommand
Write-Host "Ava ready. Launch with launch.ps1."

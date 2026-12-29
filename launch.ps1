Set-Location -LiteralPath $PSScriptRoot
Start-Process -FilePath "$PSScriptRoot\.venv\Scripts\pythonw.exe" -ArgumentList "-m ava" -WorkingDirectory $PSScriptRoot

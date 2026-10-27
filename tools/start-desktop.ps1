$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$exePath = Join-Path $projectRoot 'release\desktop\Forma\Forma.exe'
if (Test-Path -LiteralPath $exePath) {
    Start-Process -FilePath $exePath -WorkingDirectory $projectRoot -WindowStyle Normal
    exit 0
}
$pythonPath = Join-Path $projectRoot '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'First run tools\setup.cmd.' }
$entryPath = Join-Path $projectRoot 'src\backend\desktop.py'
Start-Process -FilePath $pythonPath -ArgumentList ('"' + $entryPath + '"') -WorkingDirectory $projectRoot -WindowStyle Normal

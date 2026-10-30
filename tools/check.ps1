param([ValidateSet('quick','all','python','unit','integration','javascript','browser','lint')][string]$Group = 'all')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
& .venv/Scripts/python.exe tools/test.py $Group
if ($LASTEXITCODE -ne 0) { throw 'Checks failed; see storage/test-results/runs.' }

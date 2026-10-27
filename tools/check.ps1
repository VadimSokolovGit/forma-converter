$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$ruffPath = Join-Path $projectRoot '.venv\Scripts\ruff.exe'

& $ruffPath check --config src/backend/pyproject.toml src/backend tools tests
if ($LASTEXITCODE -ne 0) { throw 'Python lint failed.' }

& $pythonPath -m pytest -c src/backend/pyproject.toml -q
if ($LASTEXITCODE -ne 0) { throw 'Python tests failed.' }

if (Get-Command node -ErrorAction SilentlyContinue) {
    node --test tests/format-options.test.mjs tests/file-inspection.test.mjs tests/preview-queue.test.mjs tests/presets.test.mjs tests/conversion-warnings.test.mjs tests/job-ui.test.mjs tests/settings-summary.test.mjs tests/format-picker.test.mjs tests/comparison-utils.test.mjs tests/input-progress.test.mjs
    if ($LASTEXITCODE -ne 0) { throw 'JavaScript tests failed.' }
}

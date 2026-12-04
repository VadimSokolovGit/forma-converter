$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot

# Не привязываемся к компьютеру автора. Ищем совместимый Python 3.11–3.14.
$pythonCandidates = @()
foreach ($version in @('3.12', '3.14', '3.13', '3.11')) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $ErrorActionPreference = 'Continue'
        $candidate = & py "-$version" -c 'import sys; print(sys.executable)' 2>$null
        $launcherExitCode = $LASTEXITCODE
        $ErrorActionPreference = 'Stop'
        if ($launcherExitCode -eq 0 -and $candidate) { $pythonCandidates += $candidate }
    }
}
if (Get-Command python -ErrorAction SilentlyContinue) {
    $pythonCandidates += (Get-Command python).Source
}
foreach ($version in @('314', '313', '312', '311')) {
    $pythonCandidates += Join-Path $env:LOCALAPPDATA "Programs\Python\Python$version\python.exe"
}
# Резервный вариант для запуска из Codex с его встроенным Python.
$pythonCandidates += Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
$selectedPython = $null
foreach ($candidate in ($pythonCandidates | Select-Object -Unique)) {
    if (-not (Test-Path -LiteralPath $candidate)) { continue }
    $ErrorActionPreference = 'Continue'
    & $candidate -c 'import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] < (3,15) else 1)' 2>$null
    $versionExitCode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($versionExitCode -eq 0) { $selectedPython = $candidate; break }
}
if (-not $selectedPython) {
    throw 'Install Python 3.12, 3.13 or 3.14 from https://www.python.org/downloads/ and run setup again.'
}
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    & $selectedPython -m venv --without-pip .venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create .venv.' }
}
$ErrorActionPreference = 'Continue'
& $venvPython -m pip --version 2>$null | Out-Null
$pipExitCode = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($pipExitCode -ne 0) {
    # Встроенный Python Codex не содержит ensurepip, зато содержит pip.
    $ErrorActionPreference = 'Continue'
    & $selectedPython -m pip --version 2>$null | Out-Null
    $basePipExitCode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($basePipExitCode -eq 0) {
        & $selectedPython -m pip --python $venvPython install pip
    } else {
        & $venvPython -m ensurepip --upgrade
    }
    if ($LASTEXITCODE -ne 0) { throw 'Could not install pip in .venv.' }
}
& $venvPython tools/build/sync_dependencies.py --check
if ($LASTEXITCODE -ne 0) { throw 'Dependency metadata is out of date.' }
$pythonMinor = & $venvPython -c 'import sys; print(sys.version_info.minor)'
if ($pythonMinor -eq '12') {
    & $venvPython -m pip install --require-hashes -r requirements/requirements-runtime-lock.txt
} else {
    Write-Warning 'Reproducible platform locks target Python 3.12; this interpreter uses direct pins.'
    & $venvPython -m pip install -r requirements/requirements.txt
}
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check your internet connection.' }
& $venvPython tools\build\fetch_ocr_models.py
if ($LASTEXITCODE -ne 0) { throw 'OCR model installation failed. Check your internet connection.' }
Write-Host 'Forma is ready. Use the launcher in the project root.' -ForegroundColor Green

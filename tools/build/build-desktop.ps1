$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $projectRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$env:PYINSTALLER_CONFIG_DIR = Join-Path $projectRoot 'storage\cache\pyinstaller'
& $pythonPath tools\build\prepare_calibre.py
if ($LASTEXITCODE -ne 0) { throw 'Calibre preparation failed.' }
& $pythonPath tools\build\fetch_ocr_models.py
if ($LASTEXITCODE -ne 0) { throw 'OCR models are missing or damaged.' }
& $pythonPath tools\build\make_desktop_icon.py
if ($LASTEXITCODE -ne 0) { throw 'Icon creation failed.' }
& $pythonPath -m PyInstaller --noconfirm --distpath release\desktop --workpath storage\build\desktop deploy\desktop\Forma.spec
if ($LASTEXITCODE -ne 0) { throw 'Desktop build failed.' }
Copy-Item -LiteralPath 'docs\DESKTOP.md' -Destination 'release\desktop\Forma\README.md' -Force
Copy-Item -LiteralPath 'docs\RELIABILITY.md' -Destination 'release\desktop\Forma\RELIABILITY.md' -Force
Copy-Item -LiteralPath 'docs\WORKFLOW-UI.md' -Destination 'release\desktop\Forma\WORKFLOW-UI.md' -Force
Copy-Item -LiteralPath 'docs\FORMAT-COMPARISON.md' -Destination 'release\desktop\Forma\FORMAT-COMPARISON.md' -Force
Copy-Item -LiteralPath 'docs\PROGRESS-DESIGN.md' -Destination 'release\desktop\Forma\PROGRESS-DESIGN.md' -Force
Copy-Item -LiteralPath 'docs\ADAPTIVE-LAYOUT.md' -Destination 'release\desktop\Forma\ADAPTIVE-LAYOUT.md' -Force
Copy-Item -LiteralPath 'docs\OFFLINE-INSTALLER.md' -Destination 'release\desktop\Forma\OFFLINE-INSTALLER.md' -Force
Copy-Item -LiteralPath 'docs\SQLITE.md' -Destination 'release\desktop\Forma\SQLITE.md' -Force
$archivePath = Join-Path $projectRoot 'release\Forma-Windows-x64.zip'
& $pythonPath tools\packaging\package_desktop.py
if ($LASTEXITCODE -ne 0) { throw 'Desktop archive failed.' }
Write-Host "Build complete: $archivePath" -ForegroundColor Green

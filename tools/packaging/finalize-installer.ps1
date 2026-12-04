param([string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../../src/backend/infrastructure/VERSION') -Raw).Trim())
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid release version.' }
$directory = [IO.Path]::GetFullPath((Join-Path (Split-Path -Parent $projectRoot) 'Установщик'))
$current = Join-Path $directory "Forma-Setup-$Version-x64.msi"
$webLauncher = Join-Path $directory "Запустить веб-сайт.cmd"
$file = Get-Item -LiteralPath $current
$info = (& (Join-Path $projectRoot '.venv/Scripts/python.exe') (Join-Path $projectRoot 'tools/diagnostics/msi_info.py') $current | ConvertFrom-Json)
if ($LASTEXITCODE -ne 0 -or $info.name -ne 'Forma' -or $info.version -ne $Version -or -not $info.embedded_only -or $file.Length -lt 100000000) {
    throw 'The current single installer is missing or has invalid metadata.'
}
$metadata = [ordered]@{name=$file.Name;bytes=$file.Length;version=$info.version;product_code=$info.product_code;format='MSI';sha256=(Get-FileHash -LiteralPath $current -Algorithm SHA256).Hash.ToLower();offline=$true;external_payload_files=0}
foreach ($old in Get-ChildItem -LiteralPath $directory -Recurse -File) {
    if ($old.FullName -eq $current -or $old.FullName -eq $webLauncher) { continue }
    if ($old.Name -notmatch '^Forma-(?:Base-Setup|Full-Setup|OCR|Books|Setup)-\d+\.\d+\.\d+-x64\.(exe|msi)$') {
        throw "Unexpected file in the installer directory; preserved: $($old.FullName)"
    }
    $absolute = [IO.Path]::GetFullPath($old.FullName)
    if (-not $absolute.StartsWith($directory + [IO.Path]::DirectorySeparatorChar)) { throw 'Unsafe cleanup path.' }
    Remove-Item -LiteralPath $absolute -Force
}
foreach ($name in @('Компоненты', 'Полная версия')) {
    $oldDirectory = [IO.Path]::GetFullPath((Join-Path $directory $name))
    if (-not $oldDirectory.StartsWith($directory + [IO.Path]::DirectorySeparatorChar)) { throw 'Unsafe directory.' }
    if ((Test-Path -LiteralPath $oldDirectory) -and -not (Get-ChildItem -LiteralPath $oldDirectory -Force)) {
        Remove-Item -LiteralPath $oldDirectory
    }
}
$remaining = @(Get-ChildItem -LiteralPath $directory -Force | Where-Object { $_.FullName -ne $webLauncher })
if ($remaining.Count -ne 1 -or $remaining[0].FullName -ne $current) { throw 'Expected exactly one public installer.' }
$reports = Join-Path $projectRoot "docs/reports/$Version"
New-Item -ItemType Directory -Force -Path $reports | Out-Null
$metadata | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $reports 'installer.json') -Encoding utf8
$metadata | ConvertTo-Json

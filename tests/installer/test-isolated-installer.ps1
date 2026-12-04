param(
    [string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../../src/backend/infrastructure/VERSION') -Raw).Trim()
)
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $projectRoot
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid test version.' }
$installer = Join-Path $projectRoot "storage/installer-tests/Forma-Test-Setup-$Version-x64.exe"
if (-not (Test-Path -LiteralPath $installer)) { throw 'Build the isolated -TestMode installer first.' }
$scratch = Join-Path $projectRoot 'storage/test-results'
$target = Join-Path $scratch ('installer-' + [guid]::NewGuid().ToString('N'))
$reports = Join-Path $projectRoot "docs/reports/$Version"
New-Item -ItemType Directory -Force -Path $target,$reports | Out-Null
$registryPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{71EF02CB-12A1-43AD-900E-994CED7B2C6E}_is1'
$before = if (Test-Path -LiteralPath $registryPath) { Get-ItemProperty -LiteralPath $registryPath | ConvertTo-Json -Depth 3 } else { '' }
$stages = @()
foreach ($mode in @('compact', 'full')) {
    $log = Join-Path $reports "isolated-$mode.log"
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $process = Start-Process -FilePath $installer -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/LANG=russian',"/TYPE=$mode",('/DIR="'+$target+'"'),('/LOG="'+$log+'"')) -WindowStyle Hidden -PassThru
    if (-not $process.WaitForExit(240000)) {
        & "$env:SystemRoot/System32/taskkill.exe" /PID $process.Id /T /F | Out-Null
        throw "Isolated $mode installation timed out."
    }
    if ($process.ExitCode -ne 0) { throw "Isolated $mode installation failed: $($process.ExitCode)" }
    $seconds = $watch.Elapsed.TotalSeconds
    $testMode = if ($mode -eq 'compact') { 'core' } else { 'full' }
    & .venv/Scripts/python.exe tests/integration/frozen/smoke_installed_components.py --folder $target --mode $testMode --report (Join-Path $reports "installed-$testMode.json")
    if ($LASTEXITCODE -ne 0) { throw "Installed $testMode conversions failed." }
    $stats = Get-ChildItem -LiteralPath $target -Recurse -File | Measure-Object Length -Sum
    $stages += [ordered]@{mode=$mode;seconds=$seconds;files=$stats.Count;bytes=$stats.Sum}
}
$after = if (Test-Path -LiteralPath $registryPath) { Get-ItemProperty -LiteralPath $registryPath | ConvertTo-Json -Depth 3 } else { '' }
if ($before -ne $after) { throw 'The actual Forma uninstall registry entry changed.' }
if (Test-Path -LiteralPath (Join-Path $target 'unins000.exe')) { throw 'Isolated test unexpectedly created an uninstaller.' }
[ordered]@{passed=$true;stages=$stages;installed_user_copy_untouched=$true;test_directory=$target} | ConvertTo-Json -Depth 5 | Set-Content (Join-Path $reports 'isolated-installer.json') -Encoding utf8
Write-Host "Isolated installer and conversions verified. Test directory: $target"

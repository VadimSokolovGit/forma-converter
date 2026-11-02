param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$Report
)
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$Installer = (Resolve-Path -LiteralPath $Installer).Path
$storageRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot 'storage')) + [IO.Path]::DirectorySeparatorChar
if (-not $Installer.StartsWith($storageRoot) -or (Split-Path -Leaf $Installer) -notmatch '^Forma-(Test-Setup|Bench-test)') {
    throw 'Only an isolated test build inside project storage is allowed.'
}
$reportPath = [IO.Path]::GetFullPath($Report)
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $reportPath) | Out-Null
$registryPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{71EF02CB-12A1-43AD-900E-994CED7B2C6E}_is1'
$before = if (Test-Path -LiteralPath $registryPath) { Get-ItemProperty -LiteralPath $registryPath | ConvertTo-Json -Depth 3 } else { '' }
$measurements = @()
foreach ($mode in @('compact', 'full')) {
    $target = Join-Path $storageRoot ('test-results/extract-' + [guid]::NewGuid().ToString('N'))
    $log = Join-Path (Split-Path -Parent $reportPath) ((Split-Path -LeafBase $reportPath) + "-$mode.log")
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $process = Start-Process -FilePath $Installer -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/LANG=russian',"/TYPE=$mode",('/DIR="'+$target+'"'),('/LOG="'+$log+'"')) -WindowStyle Hidden -PassThru
    if (-not $process.WaitForExit(240000)) {
        & "$env:SystemRoot/System32/taskkill.exe" /PID $process.Id /T /F | Out-Null
        throw 'Isolated extraction timed out.'
    }
    if ($process.ExitCode -ne 0) { throw "Isolated extraction failed: $($process.ExitCode)" }
    $seconds = $watch.Elapsed.TotalSeconds
    $stages = @{}
    foreach ($line in Get-Content -LiteralPath $log) {
        if ($line -match '^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+)\s+FORMA_STAGE: (\w+)') {
            $stages[$Matches[2]] = [DateTime]::ParseExact($Matches[1], 'yyyy-MM-dd HH:mm:ss.fff', [Globalization.CultureInfo]::InvariantCulture)
        }
    }
    $stats = Get-ChildItem -LiteralPath $target -Recurse -File | Measure-Object Length -Sum
    $measurements += [ordered]@{mode=$mode;total_seconds=$seconds;file_install_seconds=($stages['install_end']-$stages['install_begin']).TotalSeconds;files=$stats.Count;bytes=$stats.Sum;directory=$target}
    Write-Host "$mode`: total $([math]::Round($seconds,2)) s; files $([math]::Round($measurements[-1].file_install_seconds,2)) s"
}
$after = if (Test-Path -LiteralPath $registryPath) { Get-ItemProperty -LiteralPath $registryPath | ConvertTo-Json -Depth 3 } else { '' }
if ($before -ne $after) { throw 'The actual Forma uninstall registry entry changed.' }
[ordered]@{passed=$true;installer=(Split-Path -Leaf $Installer);measurements=$measurements;user_copy_untouched=$true} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $reportPath -Encoding utf8

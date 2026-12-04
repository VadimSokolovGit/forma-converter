param([string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../../src/backend/infrastructure/VERSION') -Raw).Trim(), [string]$ResumeDirectory = '', [string]$Installer = '')
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $projectRoot
$msi = if ($Installer) { (Resolve-Path -LiteralPath $Installer).Path } else { Join-Path $projectRoot "storage/installer-tests/Forma-Test-$Version-x64.msi" }
$reports = Join-Path $projectRoot "docs/reports/$Version"
$target = if ($ResumeDirectory) { [IO.Path]::GetFullPath($ResumeDirectory) } else { Join-Path $projectRoot ('storage/msi-test/' + [guid]::NewGuid().ToString('N').Substring(0,8)) }
$allowedRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot 'storage/msi-test')) + [IO.Path]::DirectorySeparatorChar
if (-not $target.StartsWith($allowedRoot)) { throw 'Test directory must remain in project storage/msi-test.' }
New-Item -ItemType Directory -Force -Path $reports,$target | Out-Null
$info = (& .venv/Scripts/python.exe tools/diagnostics/msi_info.py $msi | ConvertFrom-Json)
if ($LASTEXITCODE -ne 0 -or $info.name -ne 'Forma Installer Test' -or -not $info.embedded_only) { throw 'Not an isolated self-contained MSI.' }
$registry = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{71EF02CB-12A1-43AD-900E-994CED7B2C6E}_is1'
$before = if (Test-Path -LiteralPath $registry) { Get-ItemProperty -LiteralPath $registry | ConvertTo-Json -Depth 3 } else { '' }
$stages = @()
$installedCode = $null
Add-Type 'using System.Runtime.InteropServices; public static class FormaMsiState { [DllImport("msi.dll",CharSet=CharSet.Unicode)] public static extern int MsiQueryProductState(string code); }'
function Run-Msi([string]$Stage, [string[]]$Arguments, [switch]$ExpectFailure) {
    $log = Join-Path $reports "msi-$Stage.log"
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $process = Start-Process -FilePath "$env:SystemRoot/System32/msiexec.exe" -ArgumentList ($Arguments + @('/qn','/norestart','/L*V',('"'+$log+'"'))) -WindowStyle Hidden -PassThru
    if (-not $process.WaitForExit(300000)) {
        & "$env:SystemRoot/System32/taskkill.exe" /PID $process.Id /T /F | Out-Null
        throw "MSI stage timed out: $Stage"
    }
    $good = $process.ExitCode -in @(0,3010)
    if ($good -eq [bool]$ExpectFailure) { throw "Unexpected result in $Stage`: $($process.ExitCode), $log" }
    $cacheBytes = $null
    try {
        $code = if ($Stage -eq 'upgrade') { $upgrade.product_code } else { $info.product_code }
        $service = New-Object -ComObject WindowsInstaller.Installer
        $cached = $service.ProductInfo($code, 'LocalPackage')
        if ($cached) { $cacheBytes = (Get-Item -LiteralPath $cached).Length }
    } catch { }
    $script:stages += [ordered]@{stage=$Stage;seconds=$watch.Elapsed.TotalSeconds;exit_code=$process.ExitCode;cached_msi_bytes=$cacheBytes}
    [ordered]@{stages=$script:stages;test_directory=$target} | ConvertTo-Json -Depth 6 | Set-Content (Join-Path $reports 'msi-progress.json') -Encoding utf8
}
try {
    if ($ResumeDirectory) {
        $registered = (Get-ItemProperty 'HKCU:\Software\Forma\InstallerTests' -Name InstallDir).InstallDir
        if ([IO.Path]::GetFullPath($registered).TrimEnd('\') -ne $target.TrimEnd('\') -or [FormaMsiState]::MsiQueryProductState($info.product_code) -lt 1) { throw 'No matching isolated installation to resume.' }
        foreach ($report in @('msi-installed-core.json','msi-installed-full.json')) {
            if (-not (Get-Content -LiteralPath (Join-Path $reports $report) -Raw | ConvertFrom-Json).passed) { throw 'Prior conversion checks did not pass.' }
        }
        $installedCode = $info.product_code
        $sentinel = Join-Path $target 'user-result.txt'
        if (-not (Test-Path -LiteralPath $sentinel)) { throw 'Missing preserved test data.' }
        $stages += [ordered]@{stage='reuse-verified-base-full-repair';reports=@('msi-installed-core.json','msi-installed-full.json','msi-repair.log')}
    } else {
    Run-Msi 'base' @('/i',('"'+$msi+'"'),'ADDLOCAL=core',('INSTALLFOLDER="'+$target+'"'))
    $installedCode = $info.product_code
    & .venv/Scripts/python.exe tests/integration/frozen/smoke_installed_components.py --folder $target --mode core --report (Join-Path $reports 'msi-installed-core.json')
    if ($LASTEXITCODE -ne 0) { throw 'MSI base conversions failed.' }
    $sentinel = Join-Path $target 'user-result.txt'
    [IO.File]::WriteAllText($sentinel, 'Unmanaged user data must survive repair, upgrade and removal.')
    Run-Msi 'add-components' @('/i',('"'+$msi+'"'),'ADDLOCAL=ALL')
    & .venv/Scripts/python.exe tests/integration/frozen/smoke_installed_components.py --folder $target --mode full --report (Join-Path $reports 'msi-installed-full.json')
    if ($LASTEXITCODE -ne 0) { throw 'MSI full conversions failed.' }
    $file = Join-Path $target '_internal/frontend/shared/api.js'
    $original = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
    [IO.File]::WriteAllText($file, 'damaged test fixture')
    Run-Msi 'repair' @('/i',('"'+$msi+'"'),'REINSTALL=core','REINSTALLMODE=amus')
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $original) { throw 'MSI repair failed.' }
    }
    $file = Join-Path $target '_internal/frontend/shared/api.js'
    $next = Join-Path $projectRoot ('storage/installer-tests/Forma-Test-Upgrade-' + [guid]::NewGuid().ToString('N').Substring(0,8) + '.msi')
    $currentVersion = [version]$info.version
    $upgradeVersion = "$($currentVersion.Major).$($currentVersion.Minor).$($currentVersion.Build + 1)"
    $upgrade = (& .venv/Scripts/python.exe tools/diagnostics/msi_info.py $msi --clone $next --version $upgradeVersion | ConvertFrom-Json)
    if ($LASTEXITCODE -ne 0) { throw 'Upgrade fixture preparation failed.' }
    Run-Msi 'upgrade' @('/i',('"'+$next+'"'),'ADDLOCAL=ALL')
    $installedCode = $upgrade.product_code
    if (-not (Test-Path -LiteralPath $file) -or -not (Test-Path -LiteralPath $sentinel)) { throw 'Upgrade lost application or user data.' }
    Run-Msi 'reject-downgrade' @('/i',('"'+$msi+'"'),'ADDLOCAL=core') -ExpectFailure
    Run-Msi 'remove' @('/x', $installedCode)
    $installedCode = $null
    if ((Test-Path -LiteralPath (Join-Path $target 'Forma.exe')) -or -not (Test-Path -LiteralPath $sentinel)) { throw 'Uninstall ownership check failed.' }
    $after = if (Test-Path -LiteralPath $registry) { Get-ItemProperty -LiteralPath $registry | ConvertTo-Json -Depth 3 } else { '' }
    if ($before -ne $after) { throw 'Actual installed Forma was changed.' }
    [ordered]@{passed=$true;stages=$stages;user_data_preserved=$true;installed_user_copy_untouched=$true;test_directory=$target} | ConvertTo-Json -Depth 6 | Set-Content (Join-Path $reports 'msi-lifecycle.json') -Encoding utf8
} finally {
    $cleanupCodes = @($installedCode, $info.product_code, $(if ($upgrade) { $upgrade.product_code })) | Where-Object { $_ } | Select-Object -Unique
    foreach ($code in $cleanupCodes) {
        # Only a ProductCode read from a verified isolated MSI, never the actual Forma installation.
        if ([FormaMsiState]::MsiQueryProductState($code) -ge 0) {
            $cleanup = Start-Process -FilePath "$env:SystemRoot/System32/msiexec.exe" -ArgumentList @('/x',$code,'/qn','/norestart') -WindowStyle Hidden -PassThru
            $cleanup.WaitForExit(120000) | Out-Null
        }
    }
}

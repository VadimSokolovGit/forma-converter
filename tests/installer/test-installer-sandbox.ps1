param(
    [string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../../src/backend/infrastructure/VERSION') -Raw).Trim(),
    [string]$Baseline = ''
)
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$packages = Join-Path (Split-Path -Parent $projectRoot) 'Установщик'
$installerName = "Forma-Setup-$Version-x64.msi"
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid version.' }
if (-not (Get-Command WindowsSandbox.exe -ErrorAction SilentlyContinue)) {
    throw 'Windows Sandbox is unavailable. Use a clean Windows VM or the installer-validation CI workflow. This script does not enable Windows features.'
}
if (-not $Baseline) { $Baseline = Join-Path $projectRoot 'storage\installer-baseline\Forma-Base-Setup-1.2.6-x64.exe' }
$Baseline = (Resolve-Path -LiteralPath $Baseline).Path
if (-not (Test-Path -LiteralPath (Join-Path $packages $installerName))) { throw 'Build the current installer first.' }
$reports = Join-Path $projectRoot 'storage\installer-tests\reports'
New-Item -ItemType Directory -Force -Path $reports | Out-Null
function Escape-Xml([string]$Text) { return [Security.SecurityElement]::Escape($Text) }
$command = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\FormaTools\test-installer.ps1 -DisposableWindows -Installer "C:\FormaPackages\' + $installerName + '" -Baseline "C:\FormaBaseline\' + (Split-Path -Leaf $Baseline) + '" -ReportDirectory C:\FormaReports'
$configuration = @"
<Configuration>
  <Networking>Enable</Networking>
  <ClipboardRedirection>Disable</ClipboardRedirection>
  <MappedFolders>
    <MappedFolder><HostFolder>$(Escape-Xml $PSScriptRoot)</HostFolder><SandboxFolder>C:\FormaTools</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$(Escape-Xml $packages)</HostFolder><SandboxFolder>C:\FormaPackages</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$(Escape-Xml (Split-Path -Parent $Baseline))</HostFolder><SandboxFolder>C:\FormaBaseline</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$(Escape-Xml $reports)</HostFolder><SandboxFolder>C:\FormaReports</SandboxFolder><ReadOnly>false</ReadOnly></MappedFolder>
  </MappedFolders>
  <LogonCommand><Command>$(Escape-Xml $command)</Command></LogonCommand>
</Configuration>
"@
$path = Join-Path $projectRoot 'storage\installer-tests\Forma.wsb'
Set-Content -LiteralPath $path -Value $configuration -Encoding UTF8
Start-Process -FilePath 'WindowsSandbox.exe' -ArgumentList ('"' + $path + '"') -WindowStyle Hidden
Write-Host "Reports will be written to $reports. A successful result.json confirms completion."

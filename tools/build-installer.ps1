param(
    [string]$Version = '1.2.14',
    [switch]$TestMode
)
$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/build-msi.ps1" -Version $Version -TestMode:$TestMode
if (-not $TestMode) { & "$PSScriptRoot/finalize-installer.ps1" -Version $Version }

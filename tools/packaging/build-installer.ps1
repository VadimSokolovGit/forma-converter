param(
    [string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../../src/backend/infrastructure/VERSION') -Raw).Trim(),
    [switch]$TestMode
)
$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/build-msi.ps1" -Version $Version -TestMode:$TestMode
if (-not $TestMode) { & "$PSScriptRoot/finalize-installer.ps1" -Version $Version }

param([string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../src/backend/infrastructure/VERSION') -Raw).Trim(), [string]$ResumeDirectory = '', [string]$Installer = '')
# Stable compatibility command; lifecycle guards remain in the canonical script.
& (Join-Path $PSScriptRoot '../tests/installer/test-msi.ps1') @PSBoundParameters @args

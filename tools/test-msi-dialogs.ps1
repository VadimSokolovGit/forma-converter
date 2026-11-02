param([string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../src/backend/infrastructure/VERSION') -Raw).Trim(), [string]$Installer = '')
# Stable compatibility command; lifecycle guards remain in the canonical script.
& (Join-Path $PSScriptRoot '../tests/installer/test-msi-dialogs.ps1') @PSBoundParameters @args

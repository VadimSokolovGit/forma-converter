param(
    [string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../src/backend/infrastructure/VERSION') -Raw).Trim(),
    [string]$Baseline = ''
)
# Stable compatibility command; lifecycle guards remain in the canonical script.
& (Join-Path $PSScriptRoot '../tests/installer/test-installer-sandbox.ps1') @PSBoundParameters @args

param(
    [string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../src/backend/infrastructure/VERSION') -Raw).Trim()
)
# Stable compatibility command; lifecycle guards remain in the canonical script.
& (Join-Path $PSScriptRoot '../tests/installer/test-isolated-installer.ps1') @PSBoundParameters @args

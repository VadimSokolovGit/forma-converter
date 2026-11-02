param(
    [string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../src/backend/infrastructure/VERSION') -Raw).Trim(),
    [switch]$TestMode
)
# Stable compatibility entrypoint; actual command remains explicit.
& (Join-Path $PSScriptRoot '../tools/packaging/build-installer.ps1') @PSBoundParameters @args

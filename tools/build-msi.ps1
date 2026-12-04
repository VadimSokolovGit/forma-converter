param([string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../src/backend/infrastructure/VERSION') -Raw).Trim(), [switch]$TestMode, [string]$TestVariant = '', [switch]$StageOnly)
# Stable compatibility entrypoint; actual command remains explicit.
& (Join-Path $PSScriptRoot '../tools/packaging/build-msi.ps1') @PSBoundParameters @args

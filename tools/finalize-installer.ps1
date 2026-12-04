param([string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../src/backend/infrastructure/VERSION') -Raw).Trim())
# Stable compatibility entrypoint; actual command remains explicit.
& (Join-Path $PSScriptRoot '../tools/packaging/finalize-installer.ps1') @PSBoundParameters @args

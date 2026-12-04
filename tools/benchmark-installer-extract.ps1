param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$Report
)
# Stable compatibility entrypoint; actual command remains explicit.
& (Join-Path $PSScriptRoot '../tools/diagnostics/benchmark-installer-extract.ps1') @PSBoundParameters @args

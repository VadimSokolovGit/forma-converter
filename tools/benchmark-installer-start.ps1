param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$Report,
    [int]$Runs = 2
)
# Stable compatibility entrypoint; actual command remains explicit.
& (Join-Path $PSScriptRoot '../tools/diagnostics/benchmark-installer-start.ps1') @PSBoundParameters @args

param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$Baseline,
    [Parameter(Mandatory)][string]$ReportDirectory,
    [switch]$DisposableWindows
)
# Stable compatibility command; lifecycle guards remain in the canonical script.
& (Join-Path $PSScriptRoot '../tests/installer/test-installer.ps1') @PSBoundParameters @args

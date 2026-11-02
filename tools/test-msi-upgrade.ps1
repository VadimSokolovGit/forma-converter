param([Parameter(Mandatory=$true)][string]$UpdateInstaller)
# Stable compatibility command; lifecycle guards remain in the canonical script.
& (Join-Path $PSScriptRoot '../tests/installer/test-msi-upgrade.ps1') @PSBoundParameters @args

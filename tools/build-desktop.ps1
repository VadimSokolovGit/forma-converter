# Stable compatibility entrypoint; actual command remains explicit.
& (Join-Path $PSScriptRoot '../tools/build/build-desktop.ps1') @args

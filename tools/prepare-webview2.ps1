# Stable compatibility entrypoint; actual command remains explicit.
& (Join-Path $PSScriptRoot '../tools/build/prepare-webview2.ps1') @args

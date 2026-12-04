$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$manifest = Get-Content -LiteralPath (Join-Path $projectRoot 'config/webview2-runtime.json') -Raw | ConvertFrom-Json
if ($manifest.sha256 -notmatch '^[a-f0-9]{64}$' -or ([Uri]$manifest.url).Scheme -ne 'https') {
    throw 'Invalid pinned WebView2 runtime manifest.'
}
$directory = Join-Path $projectRoot 'storage/installer-assets'
New-Item -ItemType Directory -Force -Path $directory | Out-Null
$target = Join-Path $directory $manifest.filename
if (-not (Test-Path -LiteralPath $target)) {
    $temporary = $target + '.download'
    try {
        Invoke-WebRequest -Uri $manifest.url -OutFile $temporary
        if ((Get-FileHash -LiteralPath $temporary -Algorithm SHA256).Hash -ne $manifest.sha256) {
            throw 'WebView2 download SHA256 mismatch.'
        }
        Move-Item -LiteralPath $temporary -Destination $target
    } finally {
        if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary -Force }
    }
}
if ((Get-Item -LiteralPath $target).Length -ne $manifest.size -or
    (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $manifest.sha256) {
    throw 'WebView2 standalone installer differs from the pinned manifest.'
}
$signature = Get-AuthenticodeSignature -LiteralPath $target
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') {
    throw 'WebView2 standalone installer must have a valid Microsoft signature.'
}
Write-Host "Verified offline WebView2: $target"

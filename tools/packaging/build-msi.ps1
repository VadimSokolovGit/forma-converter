param([string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../../src/backend/infrastructure/VERSION') -Raw).Trim(), [switch]$TestMode, [string]$TestVariant = '', [switch]$StageOnly)
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $projectRoot
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid MSI version.' }
if (-not $TestMode -and $Version -ne (Get-Content src/backend/infrastructure/VERSION -Raw).Trim()) {
    throw 'Release MSI version must match src/backend/infrastructure/VERSION.'
}
if ($TestVariant -and $TestVariant -notmatch '^[a-z0-9-]+$') { throw 'Invalid test variant.' }
& .venv/Scripts/python.exe tools/packaging/prepare_msi_toolchain.py
if ($LASTEXITCODE -ne 0) { throw 'MSI toolchain preparation failed.' }
& "$PSScriptRoot/../build/prepare-webview2.ps1"
$build = Join-Path $projectRoot 'storage/build/msi'
New-Item -ItemType Directory -Force -Path $build | Out-Null
foreach ($document in @('DESKTOP','RELIABILITY','WORKFLOW-UI','FORMAT-COMPARISON','PROGRESS-DESIGN','ADAPTIVE-LAYOUT','OFFLINE-INSTALLER','MSI-INSTALLER','SQLITE')) {
    $targetName = if ($document -eq 'DESKTOP') { 'README.md' } else { "$document.md" }
    Copy-Item -LiteralPath "docs/$document.md" -Destination "release/desktop/Forma/$targetName" -Force
}
$manifest = Get-Content -LiteralPath 'config/webview2-runtime.json' -Raw | ConvertFrom-Json
$helperSource = Join-Path $build 'InstallerHelper.generated.cs'
$source = [IO.File]::ReadAllText((Join-Path $projectRoot 'deploy/msi/InstallerHelper.cs'))
$source = $source.Replace('__WEBVIEW_SHA256__', $manifest.sha256)
[IO.File]::WriteAllText($helperSource, $source, [Text.UTF8Encoding]::new($true))
$helperName = if ($TestMode) { 'InstallerHelperTest.exe' } else { 'InstallerHelper.exe' }
$compiler = Join-Path $env:SystemRoot 'Microsoft.NET/Framework/v4.0.30319/csc.exe'
$helperArguments = @('/nologo','/target:winexe','/platform:x64','/codepage:65001','/r:System.Windows.Forms.dll',('/out:'+(Join-Path $build $helperName)))
if ($TestMode) { $helperArguments += '/define:FORMA_INSTALLER_TEST' }
& $compiler @helperArguments $helperSource
if ($LASTEXITCODE -ne 0) { throw 'Installer helper compilation failed.' }
& .venv/Scripts/python.exe tools/packaging/installer_layout.py
if ($LASTEXITCODE -ne 0) { throw 'Component inventory generation failed.' }
$layoutArguments = @('tools/packaging/msi_layout.py', '--version', $Version)
if ($TestMode) { $layoutArguments += '--test' }
& .venv/Scripts/python.exe @layoutArguments
if ($LASTEXITCODE -ne 0) { throw 'MSI layout generation failed.' }
$scope = if ($TestMode) { 'test' } else { 'release' }
$outputDirectory = if ($TestMode) { Join-Path $projectRoot 'storage/installer-tests' } else { Join-Path (Split-Path -Parent $projectRoot) 'Установщик' }
New-Item -ItemType Directory -Force -Path $outputDirectory | Out-Null
$outputName = if ($TestMode) { "Forma-Test-$Version$(if ($TestVariant) { '-' + $TestVariant })-x64.msi" } else { "Forma-Setup-$Version-x64.msi" }
$stagingDirectory = Join-Path $build ("package-$scope")
New-Item -ItemType Directory -Force -Path $stagingDirectory | Out-Null
$temporary = Join-Path $stagingDirectory $outputName
$env:DOTNET_ROLL_FORWARD = 'Major'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$env:DOTNET_CLI_HOME = Join-Path $projectRoot 'storage/cache/dotnet'
& ./storage/toolchains/dotnet8/dotnet.exe storage/toolchains/wix-4/tools/net6.0/any/wix.dll build "storage/build/msi/$scope.wxs" deploy/msi/FormaUI.wxs -arch x64 -culture ru-ru -ext storage/toolchains/wixtoolset.ui.wixext-4/wixext4/WixToolset.UI.wixext.dll -cc storage/cache/msi-cabinets -o $temporary -intermediateFolder "storage/build/msi/$scope-obj"
if ($LASTEXITCODE -ne 0) { throw 'MSI build failed; previous public installer has been preserved.' }
if ($StageOnly) {
    Write-Host "Staged MSI: $temporary"
} else {
    Move-Item -LiteralPath $temporary -Destination (Join-Path $outputDirectory $outputName) -Force
    Write-Host "Built MSI: $(Join-Path $outputDirectory $outputName)"
}

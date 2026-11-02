param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$Baseline,
    [Parameter(Mandatory)][string]$ReportDirectory,
    [switch]$DisposableWindows
)
$ErrorActionPreference = 'Stop'
# Run only in a disposable VM. This script intentionally installs/uninstalls Forma.
if (-not $DisposableWindows) { throw 'Use a clean disposable Windows VM and pass -DisposableWindows.' }
$registryPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{71EF02CB-12A1-43AD-900E-994CED7B2C6E}_is1'
$appDirectory = Join-Path $env:LOCALAPPDATA 'Programs\Forma'
if ((Test-Path -LiteralPath $registryPath) -or (Test-Path -LiteralPath $appDirectory)) {
    throw 'Forma already exists. Refusing to modify this Windows installation. Use a clean VM.'
}
$Installer = (Resolve-Path -LiteralPath $Installer).Path
$Baseline = (Resolve-Path -LiteralPath $Baseline).Path
New-Item -ItemType Directory -Force -Path $ReportDirectory | Out-Null
$ReportDirectory = (Resolve-Path -LiteralPath $ReportDirectory).Path
$profileDirectory = Join-Path $env:LOCALAPPDATA 'FormaInstallerTest'
$resultDirectory = Join-Path $profileDirectory 'Saved'
New-Item -ItemType Directory -Force -Path $profileDirectory,$resultDirectory | Out-Null
$preferences = @{folder=$resultDirectory; auto_save=$true; jobs=@{}} | ConvertTo-Json
[IO.File]::WriteAllText((Join-Path $profileDirectory 'desktop-results.json'), $preferences, [Text.UTF8Encoding]::new($false))
$stages = [Collections.Generic.List[object]]::new()
$applicationProcess = $null
$runtime = $null
Add-Type -AssemblyName System.Net.Http
Add-Type -AssemblyName System.Drawing

function Write-Report($Value) {
    $json = $Value | ConvertTo-Json -Depth 8
    [IO.File]::WriteAllText((Join-Path $ReportDirectory 'result.json'), $json, [Text.UTF8Encoding]::new($false))
}

function Msi-Property([string]$Path, [string]$Name) {
    $engine = New-Object -ComObject WindowsInstaller.Installer
    $database = $engine.OpenDatabase($Path, 0)
    $view = $database.OpenView("SELECT ``Value`` FROM ``Property`` WHERE ``Property``='$Name'")
    $view.Execute()
    $record = $view.Fetch()
    if (-not $record) { throw "Missing MSI property: $Name" }
    return $record.StringData(1)
}
function Run-Setup([string]$Path, [string]$Stage) {
    $log = Join-Path $ReportDirectory "$Stage.log"
    $watch = [Diagnostics.Stopwatch]::StartNew()
    if ([IO.Path]::GetExtension($Path) -eq '.msi') {
        $process = Start-Process -FilePath "$env:SystemRoot/System32/msiexec.exe" -ArgumentList @('/i',('"'+$Path+'"'),'/qn','ADDLOCAL=ALL','REBOOT=ReallySuppress','/L*V',('"'+$log+'"')) -WindowStyle Hidden -Wait -PassThru
    } elseif ($Path -match '^\{[A-Fa-f0-9-]+\}$') {
        $process = Start-Process -FilePath "$env:SystemRoot/System32/msiexec.exe" -ArgumentList @('/x',$Path,'/qn','REBOOT=ReallySuppress','/L*V',('"'+$log+'"')) -WindowStyle Hidden -Wait -PassThru
    } else {
        $process = Start-Process -FilePath $Path -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',('/LOG="' + $log + '"')) -WindowStyle Hidden -Wait -PassThru
    }
    if ($process.ExitCode -notin @(0,3010)) { throw "$Stage failed: exit code $($process.ExitCode). See $log" }
    $stages.Add(@{stage=$Stage; seconds=$watch.Elapsed.TotalSeconds; exit_code=$process.ExitCode})
}
function Start-Forma {
    $runtimeFile = Join-Path $profileDirectory 'runtime.json'
    if (Test-Path -LiteralPath $runtimeFile) { Remove-Item -LiteralPath $runtimeFile -Force }
    $script:applicationProcess = Start-Process -FilePath (Join-Path $appDirectory 'Forma.exe') -ArgumentList @('--data-dir', ('"' + $profileDirectory + '"')) -WindowStyle Hidden -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(120)
    while ([DateTime]::UtcNow -lt $deadline) {
        if (Test-Path -LiteralPath $runtimeFile) {
            $script:runtime = Get-Content -LiteralPath $runtimeFile -Raw -Encoding UTF8 | ConvertFrom-Json
            if (-not $runtime.frozen -or ([Uri]$runtime.url).Host -ne '127.0.0.1') { throw 'Expected packaged app on loopback.' }
            return
        }
        if ($applicationProcess.HasExited) { throw 'Installed Forma exited before startup.' }
        Start-Sleep -Milliseconds 200
    }
    throw 'Installed Forma startup timed out.'
}
function Stop-Forma {
    if ($applicationProcess -and -not $applicationProcess.HasExited) {
        # Only this test instance and its WebView children.
        & "$env:SystemRoot\System32\taskkill.exe" /PID $applicationProcess.Id /T /F | Out-Null
        $applicationProcess.WaitForExit(20000) | Out-Null
        Start-Sleep -Seconds 2
    }
}
function Assert-Shortcuts {
    $desktop = [Environment]::GetFolderPath('Desktop')
    $programs = [Environment]::GetFolderPath('Programs')
    foreach ($path in @((Join-Path $desktop 'Forma.lnk'), (Join-Path $programs 'Forma\Forma.lnk'))) {
        if (-not (Test-Path -LiteralPath $path)) { throw "Missing shortcut: $path" }
        $shell = New-Object -ComObject WScript.Shell
        if ($shell.CreateShortcut($path).TargetPath -ne (Join-Path $appDirectory 'Forma.exe')) { throw 'Shortcut target mismatch.' }
    }
}
function Convert-TestFile([string]$Name, [byte[]]$Bytes, [string]$Target) {
    $http = [Net.Http.HttpClient]::new()
    $http.Timeout = [TimeSpan]::FromSeconds(120)
    $form = [Net.Http.MultipartFormDataContent]::new()
    try {
        $form.Add([Net.Http.ByteArrayContent]::new($Bytes), 'files', $Name)
        $form.Add([Net.Http.StringContent]::new($Target), 'target')
        $response = $http.PostAsync("$($runtime.url)/api/jobs", $form).GetAwaiter().GetResult()
        $response.EnsureSuccessStatusCode() | Out-Null
        $job = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json
        $deadline = [DateTime]::UtcNow.AddSeconds(120)
        do {
            $job = Invoke-RestMethod -Uri "$($runtime.url)/api/jobs/$($job.id)"
            if ($job.status -notin @('queued','running','cancelling')) { break }
            Start-Sleep -Milliseconds 200
        } while ([DateTime]::UtcNow -lt $deadline)
        if ($job.status -ne 'done') { throw "Conversion failed: $Name -> $Target; $($job.error)" }
        $result = $http.GetByteArrayAsync("$($runtime.url)/api/jobs/$($job.id)/files/$($job.outputs[0].id)").GetAwaiter().GetResult()
        if ($result.Length -eq 0) { throw 'Empty conversion result.' }
        $stages.Add(@{stage='conversion'; source=$Name; target=$Target; bytes=$result.Length})
        return ,$result
    } finally { $form.Dispose(); $http.Dispose() }
}

try {
    Run-Setup $Baseline 'install-baseline'
    if (-not (Test-Path -LiteralPath $registryPath)) { throw 'Missing uninstall registry entry.' }
    Assert-Shortcuts
    Start-Forma
    $bitmap = [Drawing.Bitmap]::new(64, 32)
    $stream = [IO.MemoryStream]::new()
    try { $bitmap.Save($stream, [Drawing.Imaging.ImageFormat]::Png); $png = $stream.ToArray() }
    finally { $bitmap.Dispose(); $stream.Dispose() }
    $jpeg = Convert-TestFile 'sample.png' $png 'jpg'
    if ($jpeg[0] -ne 255 -or $jpeg[1] -ne 216) { throw 'JPEG signature mismatch.' }
    $imageStream = [IO.MemoryStream]::new($jpeg, $false)
    $decoded = [Drawing.Image]::FromStream($imageStream)
    try { if ($decoded.Width -ne 64 -or $decoded.Height -ne 32) { throw 'JPEG dimensions mismatch.' } }
    finally { $decoded.Dispose(); $imageStream.Dispose() }
    $preset = Invoke-RestMethod -Uri "$($runtime.url)/api/presets" -Method Post -ContentType 'application/json; charset=utf-8' -Body '{"name":"Installer upgrade check","target":"jpg","options":{"quality":75}}'
    Stop-Forma
    $oldVersion = (Get-ItemProperty -LiteralPath $registryPath).DisplayVersion
    # MSI deliberately requires explicit UI consent for legacy EXE migration.
    # On this disposable VM exercise the same old uninstaller separately.
    Run-Setup (Join-Path $appDirectory 'unins000.exe') 'remove-legacy-for-migration'
    Run-Setup $Installer 'upgrade'
    $newVersion = Msi-Property $Installer 'ProductVersion'
    $productCode = Msi-Property $Installer 'ProductCode'
    $engine = New-Object -ComObject WindowsInstaller.Installer
    if ($engine.ProductState($productCode) -ne 5) { throw 'MSI registration missing.' }
    if ([Version]$newVersion -le [Version]$oldVersion) { throw 'Upgrade must install a newer version.' }
    Assert-Shortcuts
    Start-Forma
    $saved = @(Invoke-RestMethod -Uri "$($runtime.url)/api/presets")
    if (-not ($saved | Where-Object id -eq $preset.id)) { throw 'Upgrade lost user preferences.' }
    $jsonBytes = Convert-TestFile 'table.csv' ([Text.Encoding]::UTF8.GetBytes("Name,Value`nExample,42")) 'json'
    $table = [Text.Encoding]::UTF8.GetString($jsonBytes) | ConvertFrom-Json
    if ($table[1][0] -ne 'Example' -or $table[1][1] -ne '42') { throw 'Converted table values mismatch.' }
    $pdf = Convert-TestFile 'sample.png' $png 'pdf'
    if ([Text.Encoding]::ASCII.GetString($pdf,0,5) -ne '%PDF-') { throw 'PDF signature mismatch.' }
    Stop-Forma
    $savedFiles = @(Get-ChildItem -LiteralPath $resultDirectory -File)
    if ($savedFiles.Count -lt 2) { throw 'Autosave did not create permanent results.' }
    $hashes = @{}; foreach ($file in $savedFiles) { $hashes[$file.FullName] = (Get-FileHash -LiteralPath $file.FullName).Hash }
    Run-Setup $productCode 'uninstall'
    if ((Test-Path -LiteralPath $registryPath) -or (Test-Path -LiteralPath (Join-Path $appDirectory 'Forma.exe'))) { throw 'Uninstall left executable or registration.' }
    foreach ($path in @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Forma.lnk'), (Join-Path ([Environment]::GetFolderPath('Programs')) 'Forma\Forma.lnk'))) {
        if (Test-Path -LiteralPath $path) { throw "Uninstall left shortcut: $path" }
    }
    foreach ($path in $hashes.Keys) {
        if (-not (Test-Path -LiteralPath $path) -or (Get-FileHash -LiteralPath $path).Hash -ne $hashes[$path]) { throw 'Uninstall modified saved user results.' }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $profileDirectory 'presets.json'))) { throw 'Uninstall removed preferences.' }
    $stages.Add(@{stage='verify-uninstall'; saved_results_preserved=$true; preferences_preserved=$true})
    Write-Report @{passed=$true; baseline=$oldVersion; upgraded=$newVersion; stages=$stages}
} catch {
    Write-Report @{passed=$false; error=$_.Exception.Message; stages=$stages}
    throw
} finally { Stop-Forma }

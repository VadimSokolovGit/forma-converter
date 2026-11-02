param([Parameter(Mandatory=$true)][string]$UpdateInstaller)
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $projectRoot
if ($PSVersionTable.PSEdition -eq 'Core') {
    & "$env:SystemRoot/System32/WindowsPowerShell/v1.0/powershell.exe" -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath -UpdateInstaller $UpdateInstaller
    if ($LASTEXITCODE -ne 0) { throw "Windows PowerShell installer test failed: $LASTEXITCODE" }
    return
}
$baseline = Join-Path $projectRoot 'storage/installer-tests/Forma-Test-1.2.14-x64.msi'
$update = (Resolve-Path -LiteralPath $UpdateInstaller).Path
$old = (& .venv/Scripts/python.exe tools/diagnostics/msi_info.py $baseline | ConvertFrom-Json)
$new = (& .venv/Scripts/python.exe tools/diagnostics/msi_info.py $update | ConvertFrom-Json)
if ($old.name -ne 'Forma Installer Test' -or $new.name -ne 'Forma Installer Test' -or
    [version]$new.version -le [version]$old.version -or -not $old.embedded_only -or -not $new.embedded_only) {
    throw 'Only two verified isolated test MSIs in increasing version order are allowed.'
}
Add-Type @'
using System.Runtime.InteropServices;
public static class FormaUpgradeTestState {
  [DllImport("msi.dll", CharSet=CharSet.Unicode)] public static extern int MsiQueryProductState(string product);
  [DllImport("msi.dll", CharSet=CharSet.Unicode)] public static extern int MsiQueryFeatureState(string product, string feature);
}
'@
if ([FormaUpgradeTestState]::MsiQueryProductState($old.product_code) -ge 0 -or
    [FormaUpgradeTestState]::MsiQueryProductState($new.product_code) -ge 0) {
    throw 'A matching test product is already registered; refusing to touch it.'
}
$dialogScript = [IO.File]::ReadAllText((Join-Path $projectRoot 'tests/installer/test-msi-dialogs.ps1'))
$dialogSource = [regex]::Match($dialogScript, "(?s)Add-Type -ReferencedAssemblies System.Drawing @'\r?\n(.*?)\r?\n'@").Groups[1].Value
if (-not $dialogSource) { throw 'Could not load the existing MSI dialog inspection helper.' }
# Hidden test dialogs may ignore BM_CLICK; post the dialog command directly.
$oldClick = 'public static void Click(IntPtr button) {if(button==IntPtr.Zero)throw new Exception("Missing button");SendMessage(button,0xF5,IntPtr.Zero,IntPtr.Zero);}'
$newClick = @'
[DllImport("user32.dll")] static extern IntPtr GetParent(IntPtr child);
[DllImport("user32.dll")] static extern int GetDlgCtrlID(IntPtr child);
[DllImport("user32.dll")] static extern bool PostMessage(IntPtr h,uint message,IntPtr w,IntPtr l);
[DllImport("user32.dll")] public static extern bool IsWindowEnabled(IntPtr h);
public static void Click(IntPtr button) {
  if(button==IntPtr.Zero)throw new Exception("Missing button");
  if(!PostMessage(GetParent(button),0x111,(IntPtr)GetDlgCtrlID(button),button))throw new Exception("Cannot post dialog command");
}
'@
if (-not $dialogSource.Contains($oldClick)) { throw 'Unexpected dialog helper implementation.' }
$dialogSource = $dialogSource.Replace($oldClick, $newClick)
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition $dialogSource
$testRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot 'storage/msi-test')) + [IO.Path]::DirectorySeparatorChar
$target = [IO.Path]::GetFullPath((Join-Path $testRoot ('upgrade-' + [guid]::NewGuid().ToString('N').Substring(0,8))))
if (-not $target.StartsWith($testRoot, [StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe test path.' }
New-Item -ItemType Directory -Force -Path $target | Out-Null
$logRoot = Join-Path $projectRoot ("docs/reports/" + $new.version)
New-Item -ItemType Directory -Force -Path $logRoot | Out-Null
$actualRegistry = 'HKCU:\Software\Forma\Installer'
$actualBefore = if (Test-Path -LiteralPath $actualRegistry) { Get-ItemProperty -LiteralPath $actualRegistry -Name InstallDir -ErrorAction SilentlyContinue | Select-Object -ExpandProperty InstallDir -ErrorAction SilentlyContinue } else { $null }
$process = $null
function Wait-Dialog([string]$Text) {
    $limit = [DateTime]::UtcNow.AddSeconds(120)
    while ([DateTime]::UtcNow -lt $limit) {
        $window = [FormaMsiDialogTest]::Find($process.Id, $Text)
        if ($window -ne [IntPtr]::Zero) {
            $button = [FormaMsiDialogTest]::Control($window, $Text)
            if ($button -ne [IntPtr]::Zero -and [FormaMsiDialogTest]::IsWindowEnabled($button)) { return $window }
        }
        if ($process.HasExited) { throw "Installer exited before dialog: $Text ($($process.ExitCode))." }
        Start-Sleep -Milliseconds 150
    }
    throw "Installer dialog timed out: $Text"
}
try {
    $msiArguments = @('/i',('"'+$baseline+'"'),'/qn','/norestart','ADDLOCAL=core,media',('INSTALLFOLDER="'+$target+'"'),'/L*V',('"'+(Join-Path $logRoot 'update-baseline.log')+'"'))
    $install = Start-Process -FilePath "$env:SystemRoot/System32/msiexec.exe" -ArgumentList $msiArguments -WindowStyle Hidden -PassThru
    if (-not $install.WaitForExit(300000)) { & "$env:SystemRoot/System32/taskkill.exe" /PID $install.Id /T /F | Out-Null; throw 'Baseline installation timed out.' }
    if ($install.ExitCode -notin @(0,3010)) { throw "Baseline installation failed: $($install.ExitCode)." }
    Write-Host 'Isolated baseline installed; starting the graphical update.'
    foreach ($feature in @('core','media')) {
        if ([FormaUpgradeTestState]::MsiQueryFeatureState($old.product_code,$feature) -ne 3) { throw "Baseline feature missing: $feature." }
    }
    $sentinel = Join-Path $target 'user-result.txt'
    [IO.File]::WriteAllText($sentinel, 'User data must survive an update.')
    $baselineApp = Join-Path $target '_internal/frontend/app.js'
    if (-not (Test-Path -LiteralPath $baselineApp)) { $baselineApp = Join-Path $target '_internal/frontend/js/app.js' }
    if (-not (Test-Path -LiteralPath $baselineApp)) { throw 'Baseline frontend entrypoint is missing.' }
    $msiArguments = @('/i',('"'+$update+'"'),'/norestart','/L*V',('"'+(Join-Path $logRoot 'update-ui.log')+'"'))
    $process = Start-Process -FilePath "$env:SystemRoot/System32/msiexec.exe" -ArgumentList $msiArguments -WindowStyle Hidden -PassThru
    $welcome = Wait-Dialog 'Далее'
    [FormaMsiDialogTest]::Capture($welcome,(Join-Path $logRoot 'update-welcome.png'))
    [FormaMsiDialogTest]::Click([FormaMsiDialogTest]::Control($welcome,'Далее'))
    $dialog = Wait-Dialog 'Обновить'
    [FormaMsiDialogTest]::Capture($dialog,(Join-Path $logRoot 'update-dialog.png'))
    Write-Host 'Update dialog detected; running the update.'
    [FormaMsiDialogTest]::Click([FormaMsiDialogTest]::Control($dialog,'Обновить'))
    $deadline = [DateTime]::UtcNow.AddSeconds(300)
    while (-not $process.HasExited -and [DateTime]::UtcNow -lt $deadline) {
        foreach ($caption in @('Готово','Завершить')) {
            $window = [FormaMsiDialogTest]::Find($process.Id, $caption)
            if ($window -ne [IntPtr]::Zero) {
                $button = [FormaMsiDialogTest]::Control($window, $caption)
                if ($button -ne [IntPtr]::Zero -and [FormaMsiDialogTest]::IsWindowEnabled($button)) { [FormaMsiDialogTest]::Click($button); break }
            }
        }
        Start-Sleep -Milliseconds 300
    }
    if (-not $process.HasExited) { throw 'Update timed out.' }
    if ($process.ExitCode -notin @(0,3010)) { throw "Update failed: $($process.ExitCode)." }
    if ([FormaUpgradeTestState]::MsiQueryProductState($new.product_code) -lt 1 -or
        [FormaUpgradeTestState]::MsiQueryProductState($old.product_code) -ge 0) { throw 'Product registration was not upgraded.' }
    foreach ($feature in @('core','media')) {
        if ([FormaUpgradeTestState]::MsiQueryFeatureState($new.product_code,$feature) -ne 3) { throw "Installed feature lost: $feature." }
    }
    foreach ($feature in @('markup','ocr','books')) {
        if ([FormaUpgradeTestState]::MsiQueryFeatureState($new.product_code,$feature) -eq 3) { throw "Unselected feature unexpectedly installed: $feature." }
    }
    $registered = (Get-ItemProperty 'HKCU:\Software\Forma\InstallerTests' -Name InstallDir).InstallDir
    if ([IO.Path]::GetFullPath($registered).TrimEnd('\') -ne $target.TrimEnd('\')) { throw 'Custom installation path was not preserved.' }
    if ([IO.File]::ReadAllText($sentinel) -ne 'User data must survive an update.') { throw 'User data changed.' }
    $newJs = (Get-FileHash -LiteralPath (Join-Path $target '_internal/frontend/app.js') -Algorithm SHA256).Hash
    $sourceJs = (Get-FileHash -LiteralPath 'src/frontend/app.js' -Algorithm SHA256).Hash
    # A structural move can preserve app.js bytes; verify the canonical layout and source hashes.
    if ($newJs -ne $sourceJs) { throw 'Application frontend does not match the current code.' }
    $frontendRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot 'src/frontend'))
    foreach ($file in Get-ChildItem -LiteralPath $frontendRoot -Recurse -File) {
        $relative = $file.FullName.Substring($frontendRoot.Length).TrimStart('\')
        $installed = Join-Path (Join-Path $target '_internal/frontend') $relative
        if (-not (Test-Path -LiteralPath $installed) -or
            (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -ne
            (Get-FileHash -LiteralPath $installed -Algorithm SHA256).Hash) {
            throw "Updated frontend does not match: $relative"
        }
    }
    $actualAfter = if (Test-Path -LiteralPath $actualRegistry) { Get-ItemProperty -LiteralPath $actualRegistry -Name InstallDir -ErrorAction SilentlyContinue | Select-Object -ExpandProperty InstallDir -ErrorAction SilentlyContinue } else { $null }
    if ($actualBefore -ne $actualAfter) { throw 'User installation registry changed.' }
    [ordered]@{passed=$true;from=$old.version;to=$new.version;update_dialog=$true;custom_folder_preserved=$true;selected_components_preserved=$true;user_file_preserved=$true;new_frontend_verified=$true;actual_installation_untouched=$true} |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $logRoot 'update-test.json') -Encoding utf8
    Write-Host 'Passed: update dialog, existing folder and selected components, preserved user file and current frontend.'
} finally {
    if ($process -and -not $process.HasExited) { & "$env:SystemRoot/System32/taskkill.exe" /PID $process.Id /T /F | Out-Null }
    foreach ($code in @($new.product_code,$old.product_code)) {
        if ([FormaUpgradeTestState]::MsiQueryProductState($code) -ge 0) {
            $cleanup = Start-Process -FilePath "$env:SystemRoot/System32/msiexec.exe" -ArgumentList @('/x',$code,'/qn','/norestart') -WindowStyle Hidden -PassThru -Wait
            if ($cleanup.ExitCode -notin @(0,1605,1614,3010)) { Write-Warning "Test cleanup returned $($cleanup.ExitCode)." }
        }
    }
}

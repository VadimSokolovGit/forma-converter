param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$Report,
    [int]$Runs = 2
)
$ErrorActionPreference = 'Stop'
$Installer = (Resolve-Path -LiteralPath $Installer).Path
$reportPath = [IO.Path]::GetFullPath($Report)
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $reportPath) | Out-Null
Add-Type @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class FormaWizardProbe {
    public delegate bool Callback(IntPtr h, IntPtr p);
    [DllImport("user32.dll")] static extern bool EnumWindows(Callback callback, IntPtr p);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint id);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder value, int capacity);
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    struct ProcessEntry {
        public uint size, usage, id; public UIntPtr heap;
        public uint module, threads, parent; public int priority; public uint flags;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst=260)] public string name;
    }
    [DllImport("kernel32.dll")] static extern IntPtr CreateToolhelp32Snapshot(uint flags, uint process);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern bool Process32FirstW(IntPtr snapshot, ref ProcessEntry entry);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern bool Process32NextW(IntPtr snapshot, ref ProcessEntry entry);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    public static bool HasWizard(int root) {
        var ids = new HashSet<int>{root}; var children = new Dictionary<int,int>();
        var snapshot = CreateToolhelp32Snapshot(2,0);
        if (snapshot != new IntPtr(-1)) {
            try {
                var entry = new ProcessEntry(); entry.size = (uint)Marshal.SizeOf(entry);
                if (Process32FirstW(snapshot, ref entry)) do { children[(int)entry.id]=(int)entry.parent; }
                    while (Process32NextW(snapshot, ref entry));
            } finally { CloseHandle(snapshot); }
        }
        bool added;
        do { added=false; foreach(var pair in children) if(ids.Contains(pair.Value) && ids.Add(pair.Key)) added=true; }
            while(added);
        bool found = false;
        EnumWindows((h,p) => { uint id; GetWindowThreadProcessId(h,out id);
            if (!ids.Contains((int)id)) return true;
            var name = new StringBuilder(256); GetClassName(h,name,name.Capacity);
            if (name.ToString() == "TWizardForm" || name.ToString() == "MsiDialogCloseClass") { found = true; return false; }
            return true;
        }, IntPtr.Zero); return found;
    }
}
'@
$measurements = @()
for ($index=0; $index -lt $Runs; $index++) {
    $log = Join-Path (Split-Path -Parent $reportPath) ((Split-Path -LeafBase $reportPath) + "-$index.log")
    $watch = [Diagnostics.Stopwatch]::StartNew()
    if ([IO.Path]::GetExtension($Installer) -eq '.msi') {
        $process = Start-Process -FilePath "$env:SystemRoot/System32/msiexec.exe" -ArgumentList @('/i',('"'+$Installer+'"'),'/L*V',('"'+$log+'"'),'REBOOT=ReallySuppress') -WindowStyle Hidden -PassThru
    } else {
        $process = Start-Process -FilePath $Installer -ArgumentList @('/LANG=russian','/NORESTART',('/LOG="'+$log+'"')) -WindowStyle Hidden -PassThru
    }
    $launchReturnedSeconds = $watch.Elapsed.TotalSeconds
    $firstLogSeconds = $null
    $found = $false
    try {
        while ($watch.Elapsed.TotalSeconds -lt 60) {
            if ($null -eq $firstLogSeconds -and (Test-Path -LiteralPath $log)) { $firstLogSeconds=$watch.Elapsed.TotalSeconds }
            if ([FormaWizardProbe]::HasWizard([int]$process.Id)) { $found=$true; break }
            if ($process.HasExited) { break }
            Start-Sleep -Milliseconds 100
        }
        $seconds=$watch.Elapsed.TotalSeconds
        $measurements += [ordered]@{run=$index+1;wizard_created=$found;seconds=$seconds;launch_returned_seconds=$launchReturnedSeconds;first_log_seconds=$firstLogSeconds}
        Write-Host "Run $($index+1): wizard_created=$found, $([math]::Round($seconds,2)) s"
    } finally {
        # Only this process tree; no Install button is pressed and no application is installed.
        if (-not $process.HasExited) {
            & "$env:SystemRoot/System32/taskkill.exe" /PID $process.Id /T /F | Out-Null
            $process.WaitForExit(10000) | Out-Null
        }
    }
}
[ordered]@{installer=(Split-Path -Leaf $Installer);bytes=(Get-Item -LiteralPath $Installer).Length;measurements=$measurements;method='Start-Process to own TWizardForm creation; native process snapshot; no WMI in polling; no installation; local machine only'} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $reportPath -Encoding utf8
if (@($measurements | Where-Object { -not $_.wizard_created }).Count) { throw 'Wizard creation was not observed in every run.' }

param([string]$Version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../../src/backend/infrastructure/VERSION') -Raw).Trim(), [string]$Installer = '')
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$msi = if ($Installer) { (Resolve-Path -LiteralPath $Installer).Path } else { Join-Path $projectRoot "storage/installer-tests/Forma-Test-$Version-x64.msi" }
$reports = Join-Path $projectRoot "docs/reports/$Version"
Add-Type -ReferencedAssemblies System.Drawing @'
using System;
using System.Text;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
public static class FormaMsiDialogTest {
  delegate bool Callback(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumWindows(Callback c,IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr h,Callback c,IntPtr p);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
  [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h,StringBuilder s,int n);
  [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h,StringBuilder s,int n);
  [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h,uint m,IntPtr w,IntPtr l);
  [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h,out Rect r);
  [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h,IntPtr d,uint f);
  [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);
  struct Rect { public int left,top,right,bottom; }
  static string Text(IntPtr h) { var s=new StringBuilder(2048);GetWindowText(h,s,s.Capacity);return s.ToString().Replace("&","").Trim(); }
  public static IntPtr Find(int process,string contains) {
    IntPtr found=IntPtr.Zero;
    EnumWindows((h,p)=>{uint id;GetWindowThreadProcessId(h,out id);if(id!=process)return true;
      var cls=new StringBuilder(128);GetClassName(h,cls,cls.Capacity);
      if(cls.ToString()!="MsiDialogCloseClass")return true;
      bool match=false;EnumChildWindows(h,(child,q)=>{if(Text(child).Contains(contains))match=true;return true;},IntPtr.Zero);
      if(match){found=h;return false;}return true;
    },IntPtr.Zero);return found;
  }
  public static IntPtr Control(IntPtr dialog,string text) {
    IntPtr found=IntPtr.Zero; EnumChildWindows(dialog,(h,p)=>{
      if(Text(h).Trim(' ','<','>')==text){found=h;return false;}return true;
    },IntPtr.Zero);return found;
  }
  public static void Click(IntPtr button) {if(button==IntPtr.Zero)throw new Exception("Missing button");SendMessage(button,0xF5,IntPtr.Zero,IntPtr.Zero);}
  public static bool Checked(IntPtr control) {return SendMessage(control,0xF0,IntPtr.Zero,IntPtr.Zero).ToInt32()==1;}
  public static void Capture(IntPtr dialog,string path) {
    var previous=SetThreadDpiAwarenessContext(new IntPtr(-4));
    try {Rect r;GetWindowRect(dialog,out r);using(var image=new Bitmap(r.right-r.left,r.bottom-r.top))
      using(var graphics=Graphics.FromImage(image)){var dc=graphics.GetHdc();try{if(!PrintWindow(dialog,dc,2))throw new Exception("PrintWindow failed");}finally{graphics.ReleaseHdc(dc);}image.Save(path,ImageFormat.Png);}
    } finally {SetThreadDpiAwarenessContext(previous);}
  }
}
'@
$process = Start-Process -FilePath "$env:SystemRoot/System32/msiexec.exe" -ArgumentList @('/i',('"'+$msi+'"'),'/L*V',('"'+(Join-Path $reports 'msi-dialogs.log')+'"')) -WindowStyle Hidden -PassThru
function Wait-Dialog([string]$Text) {
    $limit = [DateTime]::UtcNow.AddSeconds(45)
    while ([DateTime]::UtcNow -lt $limit) {
        $window = [FormaMsiDialogTest]::Find($process.Id,$Text)
        if ($window -ne [IntPtr]::Zero) { return $window }
        if ($process.HasExited) { throw 'Test MSI exited before dialog verification.' }
        Start-Sleep -Milliseconds 100
    }
    throw "MSI dialog timed out: $Text"
}
try {
    $welcome = Wait-Dialog 'Далее'
    [FormaMsiDialogTest]::Click([FormaMsiDialogTest]::Control($welcome,'Далее'))
    $features = Wait-Dialog 'Компоненты Forma'
    [FormaMsiDialogTest]::Click([FormaMsiDialogTest]::Control($features,'Выбрать всё'))
    foreach($label in @('Аудио и видео — FFmpeg','Документы и разметка — Pandoc','OCR — русский и английский текст','Электронные книги — Calibre')) {
        if (-not [FormaMsiDialogTest]::Checked([FormaMsiDialogTest]::Control($features,$label))) { throw "Component checkbox did not update: $label" }
    }
    [FormaMsiDialogTest]::Capture($features,(Join-Path $reports 'msi-components.png'))
    [FormaMsiDialogTest]::Click([FormaMsiDialogTest]::Control($features,'Далее'))
    $ready = Wait-Dialog 'Установить'
    [FormaMsiDialogTest]::Capture($ready,(Join-Path $reports 'msi-ready.png'))
    [ordered]@{passed=$true;checked_all_components=$true;next_reaches_ready=$true;install_button_not_pressed=$true} | ConvertTo-Json | Set-Content (Join-Path $reports 'msi-dialogs.json') -Encoding utf8
} finally {
    if (-not $process.HasExited) { & "$env:SystemRoot/System32/taskkill.exe" /PID $process.Id /T /F | Out-Null }
}


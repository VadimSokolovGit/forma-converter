// Small .NET Framework helper. The application itself does not depend on the build-time .NET 8 runtime.
using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Win32;

internal static class InstallerHelper {
    const string WebviewKey = @"Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}";
#if FORMA_INSTALLER_TEST
    const string LegacyKey = @"Software\Forma\InstallerTests\Legacy";
#else
    const string LegacyKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\{71EF02CB-12A1-43AD-900E-994CED7B2C6E}_is1";
#endif
    const string RuntimeHash = "__WEBVIEW_SHA256__";
    static bool HasRuntime() {
        foreach (var hive in new[]{RegistryHive.CurrentUser, RegistryHive.LocalMachine})
            foreach (var view in new[]{RegistryView.Registry32, RegistryView.Registry64})
                using (var root=RegistryKey.OpenBaseKey(hive,view))
                using (var key=root.OpenSubKey(WebviewKey)) {
                    var version=key == null ? null : key.GetValue("pv") as string;
                    if (!String.IsNullOrEmpty(version) && version != "0.0.0.0") return true;
                }
        return false;
    }

    static string RuntimePath(string value) {
        var file=Path.GetFullPath(value);
        var parent=Path.GetDirectoryName(file);
        var root=Path.GetFullPath(Path.GetTempPath()).TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar;
        if(!parent.StartsWith(root,StringComparison.OrdinalIgnoreCase) ||
           !Path.GetFileName(parent).StartsWith("Forma-WebView2-",StringComparison.Ordinal) ||
           Path.GetFileName(file)!="MicrosoftEdgeWebView2RuntimeInstallerX64.exe")
            throw new InvalidOperationException("Unexpected WebView2 staging path.");
        return file;
    }
    static int InstallRuntime(string value) {
        if(HasRuntime()) return 0;
#if FORMA_INSTALLER_TEST
        throw new InvalidOperationException("Tests never install a shared Windows runtime.");
#else
        var file=RuntimePath(value);
        using(var sha=SHA256.Create()) using(var stream=File.OpenRead(file)) {
            var digest=BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
            if(digest!=RuntimeHash) throw new IOException("WebView2 SHA-256 mismatch.");
        }
        using(var process=Process.Start(new ProcessStartInfo(file,"/silent /install") {UseShellExecute=false,CreateNoWindow=true})) {
            if(!process.WaitForExit(300000)) throw new TimeoutException("WebView2 installation timed out.");
            if(!HasRuntime()) throw new InvalidOperationException("WebView2 installation failed: "+process.ExitCode);
        }
        return 0;
#endif
    }
    static int CleanupRuntime(string value) {
        var file=RuntimePath(value);
        if(File.Exists(file)) File.Delete(file);
        var directory=Path.GetDirectoryName(file);
        if(Directory.Exists(directory) && Directory.GetFileSystemEntries(directory).Length==0) Directory.Delete(directory);
        return 0;
    }

    static string LegacyUninstaller(string location,string command) {
        if(String.IsNullOrWhiteSpace(location) || String.IsNullOrWhiteSpace(command)) throw new InvalidOperationException("Не найден путь прежней установки.");
        var match=Regex.Match(command,"^\"([^\"]+)\"(?:\\s.*)?$");
        var executable=match.Success ? match.Groups[1].Value : command.Trim();
        executable=Path.GetFullPath(executable);
        var parent=Path.GetFullPath(location).TrimEnd(Path.DirectorySeparatorChar);
        if(!Regex.IsMatch(Path.GetFileName(executable),@"^unins\d+\.exe$",RegexOptions.IgnoreCase) ||
           !String.Equals(Path.GetDirectoryName(executable),parent,StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("Не удалось проверить программу удаления предыдущей версии. Удалите её через настройки Windows.");
        return executable;
    }

    static int RemoveLegacy() {
        string executable, location;
        using(var root=RegistryKey.OpenBaseKey(RegistryHive.CurrentUser,RegistryView.Registry64))
        using(var key=root.OpenSubKey(LegacyKey)) {
            if(key==null) return 0;
            location=key.GetValue("InstallLocation") as string;
            executable=LegacyUninstaller(location,key.GetValue("UninstallString") as string);
        }
        foreach(var running in Process.GetProcessesByName("Forma")) {
            using(running) {
                try {
                    if(String.Equals(Path.GetDirectoryName(running.MainModule.FileName),Path.GetFullPath(location).TrimEnd('\\'),StringComparison.OrdinalIgnoreCase))
                        throw new InvalidOperationException("Сначала закройте Forma, затем повторите переход на новую версию.");
                } catch(System.ComponentModel.Win32Exception) {}
            }
        }
        var info=new ProcessStartInfo(executable,"/VERYSILENT /SUPPRESSMSGBOXES /NORESTART") {UseShellExecute=false,CreateNoWindow=true};
        using(var process=Process.Start(info)) {
            if(!process.WaitForExit(180000) || process.ExitCode!=0) throw new InvalidOperationException("Не удалось удалить прежнюю версию. Используйте настройки Windows.");
        }
        using(var root=RegistryKey.OpenBaseKey(RegistryHive.CurrentUser,RegistryView.Registry64))
        using(var key=root.OpenSubKey(LegacyKey)) {
            if(key!=null) throw new InvalidOperationException("Прежняя версия ещё зарегистрирована в Windows.");
        }
        return 0;
    }

    static int Main(string[] args) {
        try {
            if(args.Length==1 && args[0]=="--remove-legacy") return RemoveLegacy();
            if(args.Length==2 && args[0]=="--webview") return InstallRuntime(args[1]);
            if(args.Length==2 && args[0]=="--cleanup-webview") return CleanupRuntime(args[1]);
            if(args.Length==1 && args[0]=="--probe") return HasRuntime() ? 0 : 2;
            if(args.Length==1 && args[0]=="--self-test") {
                var sample=Path.Combine(Path.GetTempPath(),"Forma","unins000.exe");
                if(LegacyUninstaller(Path.GetDirectoryName(sample),'"'+sample+'"')!=sample) return 1;
                try {LegacyUninstaller(Path.GetDirectoryName(sample),"cmd.exe /c test");return 1;} catch(InvalidOperationException) {}
                return 0;
            }
            return 1;
        } catch(Exception error) {
            if(args.Length>0 && args[0]=="--remove-legacy") MessageBox.Show(error.Message,"Установка Forma",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1603;
        }
    }
}

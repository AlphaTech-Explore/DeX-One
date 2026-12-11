using System;
using System.Diagnostics;
using System.IO;
using System.Management;
using System.Windows.Forms;
using Microsoft.Win32;
using System.Reflection;

[assembly: AssemblyVersion("1.4.1.0")]
[assembly: AssemblyFileVersion("1.4.1.0")]
[assembly: AssemblyProduct("DeX One")]
[assembly: AssemblyTitle("Uninstall DeX One")]

namespace DeXOneUninstaller
{
    internal static class Program
    {
        [STAThread]
        static void Main(string[] args)
        {
            bool silent = false;
            foreach (string arg in args)
            {
                if (string.Equals(arg, "/S", StringComparison.OrdinalIgnoreCase))
                    silent = true;
            }

            if (!silent)
            {
                DialogResult res = MessageBox.Show(
                    "Are you sure you want to completely remove DeX One and all of its components?",
                    "Uninstall DeX One",
                    MessageBoxButtons.YesNo,
                    MessageBoxIcon.Question
                );
                if (res != DialogResult.Yes) return;
            }

            string appDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');

            // Stop running processes
            try
            {
                using (var searcher = new ManagementObjectSearcher(
                    "SELECT ProcessId, CommandLine FROM Win32_Process WHERE Name = 'python.exe' OR Name = 'pythonw.exe'"))
                {
                    foreach (ManagementObject obj in searcher.Get())
                    {
                        string cmd = obj["CommandLine"] as string ?? "";
                        if (cmd.IndexOf("dex_server.py", StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            try { Process.GetProcessById(Convert.ToInt32(obj["ProcessId"])).Kill(); } catch { }
                        }
                    }
                }
            }
            catch { }

            foreach (string procName in new[] { "DeX One", "scrcpy" })
            {
                try
                {
                    foreach (var p in Process.GetProcessesByName(procName))
                    {
                        try { p.Kill(); } catch { }
                    }
                }
                catch { }
            }

            // Remove shortcuts
            try
            {
                string publicDesktop = Environment.GetFolderPath(Environment.SpecialFolder.CommonDesktopDirectory);
                string desktopLnk = Path.Combine(publicDesktop, "DeX One.lnk");
                if (File.Exists(desktopLnk)) File.Delete(desktopLnk);

                string userDesktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                string userDesktopLnk = Path.Combine(userDesktop, "DeX One.lnk");
                if (File.Exists(userDesktopLnk)) File.Delete(userDesktopLnk);

                string commonPrograms = Environment.GetFolderPath(Environment.SpecialFolder.CommonPrograms);
                string startFolder = Path.Combine(commonPrograms, "DeX One");
                if (Directory.Exists(startFolder)) Directory.Delete(startFolder, true);
            }
            catch { }

            // Remove Uninstall registry key
            try
            {
                Registry.LocalMachine.DeleteSubKeyTree(@"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\DeX One", false);
            }
            catch { }

            // Schedule self-cleanup of install directory
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = "cmd.exe",
                    Arguments = "/c timeout /t 2 /nobreak >nul & rmdir /s /q \"" + appDir + "\"",
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    WindowStyle = ProcessWindowStyle.Hidden
                });
            }
            catch { }

            if (!silent)
            {
                MessageBox.Show(
                    "DeX One has been uninstalled.",
                    "Uninstall DeX One",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Information
                );
            }
        }
    }
}

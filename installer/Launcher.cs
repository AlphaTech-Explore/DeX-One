using System;
using System.Diagnostics;
using System.IO;
using System.Management;
using System.Net;
using System.Threading;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyVersion("1.4.1.0")]
[assembly: AssemblyFileVersion("1.4.1.0")]
[assembly: AssemblyProduct("DeX One")]
[assembly: AssemblyTitle("DeX One")]

namespace DeXOneLauncher
{
    internal static class Program
    {
        [STAThread]
        static void Main()
        {
            string appDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            string serverScript = Path.Combine(appDir, "dex_server.py");

            if (!File.Exists(serverScript))
            {
                MessageBox.Show(
                    "Could not find dex_server.py in:\n" + appDir,
                    "DeX One",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                return;
            }

            KillExistingProcesses();

            string pythonExe = FindPythonExecutable();
            if (string.IsNullOrEmpty(pythonExe))
            {
                DialogResult res = MessageBox.Show(
                    "Python 3.10+ was not found on this system.\n\n" +
                    "Please install Python from https://www.python.org/downloads/ " +
                    "(check 'Add Python to PATH') and try again.\n\n" +
                    "Open Python download page now?",
                    "DeX One - Python Required",
                    MessageBoxButtons.YesNo,
                    MessageBoxIcon.Warning
                );
                if (res == DialogResult.Yes)
                {
                    Process.Start(new ProcessStartInfo("https://www.python.org/downloads/") { UseShellExecute = true });
                }
                return;
            }

            try
            {
                ProcessStartInfo serverPsi = new ProcessStartInfo
                {
                    FileName = pythonExe,
                    Arguments = "\"" + serverScript + "\" 8765",
                    WorkingDirectory = appDir,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    WindowStyle = ProcessWindowStyle.Hidden
                };
                Process.Start(serverPsi);
            }
            catch (Exception ex)
            {
                MessageBox.Show(
                    "Failed to start DeX One server:\n" + ex.Message,
                    "DeX One",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                return;
            }

            WaitForServer("http://127.0.0.1:8765/", 15000);
            LaunchBrowser(appDir);
        }

        static void KillExistingProcesses()
        {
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
                            int pid = Convert.ToInt32(obj["ProcessId"]);
                            try { Process.GetProcessById(pid).Kill(); } catch { }
                        }
                    }
                }
            }
            catch { }

            try
            {
                foreach (var p in Process.GetProcessesByName("scrcpy"))
                {
                    try { p.Kill(); } catch { }
                }
            }
            catch { }
        }

        static string FindPythonExecutable()
        {
            string[] explicitCandidates = new[]
            {
                @"D:\eyeshine-cache\python\cpython-3.12.16-windows-x86_64-none\python.exe",
                @"C:\Program Files\Python312\python.exe",
                @"C:\Program Files\Python311\python.exe",
                @"C:\Program Files\Python310\python.exe",
                @"C:\Python312\python.exe",
                @"C:\Python311\python.exe",
                @"C:\Python310\python.exe"
            };

            foreach (string path in explicitCandidates)
            {
                if (IsValidPython(path)) return path;
            }

            string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string pyPrograms = Path.Combine(localAppData, "Programs", "Python");
            if (Directory.Exists(pyPrograms))
            {
                try
                {
                    foreach (string dir in Directory.GetDirectories(pyPrograms, "Python3*"))
                    {
                        string cand = Path.Combine(dir, "python.exe");
                        if (IsValidPython(cand)) return cand;
                    }
                }
                catch { }
            }

            string fromWhere = RunWhere("python");
            if (!string.IsNullOrEmpty(fromWhere)) return fromWhere;

            string pyLauncher = RunWhere("py");
            if (!string.IsNullOrEmpty(pyLauncher)) return pyLauncher;

            return null;
        }

        static bool IsValidPython(string path)
        {
            try
            {
                if (!File.Exists(path)) return false;
                var info = new FileInfo(path);
                return info.Length > 0;
            }
            catch
            {
                return false;
            }
        }

        static string RunWhere(string exeName)
        {
            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = "where.exe",
                    Arguments = exeName,
                    RedirectStandardOutput = true,
                    UseShellExecute = false,
                    CreateNoWindow = true
                };
                using (var proc = Process.Start(psi))
                {
                    string output = proc.StandardOutput.ReadToEnd();
                    proc.WaitForExit(3000);
                    foreach (string rawLine in output.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries))
                    {
                        string line = rawLine.Trim();
                        if (line.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                        if (IsValidPython(line)) return line;
                    }
                }
            }
            catch { }
            return null;
        }

        static void WaitForServer(string url, int timeoutMs)
        {
            int elapsed = 0;
            while (elapsed < timeoutMs)
            {
                try
                {
                    var req = (HttpWebRequest)WebRequest.Create(url);
                    req.Timeout = 800;
                    req.Method = "GET";
                    using (var resp = (HttpWebResponse)req.GetResponse())
                    {
                        if ((int)resp.StatusCode == 200) return;
                    }
                }
                catch { }

                Thread.Sleep(400);
                elapsed += 400;
            }
        }

        static void LaunchBrowser(string appDir)
        {
            string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string edgeProfile = Path.Combine(localAppData, "DeX One", ".edge_profile");
            Directory.CreateDirectory(edgeProfile);

            string edgeArgs = "--kiosk http://127.0.0.1:8765 --edge-kiosk-type=fullscreen " +
                              "--user-data-dir=\"" + edgeProfile + "\" --no-first-run " +
                              "--disable-features=msVisualSearch,VisualSearch,msVisualSearchHover,msEdgeSidebarV2,EdgeSidebar,msUndersideButton,EdgeShopping,msEdgeShopping,QuickSearchShowMiniMenu,msQuickSearchMiniMenu,Translate " +
                              "--disable-sidebar";

            string[] edgePaths = new[]
            {
                "msedge.exe",
                @"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                @"C:\Program Files\Microsoft\Edge\Application\msedge.exe"
            };

            foreach (string edge in edgePaths)
            {
                try
                {
                    if (edge != "msedge.exe" && !File.Exists(edge)) continue;
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = edge,
                        Arguments = edgeArgs,
                        UseShellExecute = true
                    });
                    return;
                }
                catch { }
            }

            Process.Start(new ProcessStartInfo("http://127.0.0.1:8765") { UseShellExecute = true });
        }
    }
}

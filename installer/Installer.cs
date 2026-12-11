using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Principal;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyVersion("1.4.0.0")]
[assembly: AssemblyFileVersion("1.4.0.0")]
[assembly: AssemblyProduct("DeX One")]
[assembly: AssemblyTitle("DeX One Installer")]

namespace DeXOneInstaller
{
    internal static class Program
    {
        public const string AppName = "DeX One";
        public const string AppVersion = "1.4.0";
        public const string Publisher = "AlphaTech Explore";

        [STAThread]
        static int Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool silent = false;
            string customDir = null;
            for (int i = 0; i < args.Length; i++)
            {
                if (string.Equals(args[i], "/S", StringComparison.OrdinalIgnoreCase))
                    silent = true;
                else if (args[i].StartsWith("/D=", StringComparison.OrdinalIgnoreCase))
                    customDir = args[i].Substring(3).Trim('"');
            }

            if (silent)
            {
                string dir = string.IsNullOrEmpty(customDir) ? GetDefaultInstallDir() : customDir;
                string logPath = Path.Combine(Path.GetTempPath(), "dexone-install.log");
                try
                {
                    File.AppendAllText(logPath, "[" + DateTime.Now.ToString("HH:mm:ss") + "] silent install to " + dir + "\n");
                    PerformInstall(dir, true, true, (pct, msg) =>
                        File.AppendAllText(logPath, "[" + DateTime.Now.ToString("HH:mm:ss") + "] " + pct + "% " + msg + "\n"));
                    File.AppendAllText(logPath, "[" + DateTime.Now.ToString("HH:mm:ss") + "] SUCCESS\n");
                    return 0;
                }
                catch (Exception ex)
                {
                    try { File.AppendAllText(logPath, "[" + DateTime.Now.ToString("HH:mm:ss") + "] FAILED " + ex + "\n"); } catch { }
                    return 1;
                }
            }

            Application.Run(new InstallerForm(customDir));
            return 0;
        }

        public static string GetDefaultInstallDir()
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), AppName);
        }

        public static bool IsAdministrator()
        {
            using (WindowsIdentity identity = WindowsIdentity.GetCurrent())
            {
                WindowsPrincipal principal = new WindowsPrincipal(identity);
                return principal.IsInRole(WindowsBuiltInRole.Administrator);
            }
        }

        public static void PerformInstall(
            string installDir,
            bool createDesktopShortcut,
            bool createStartMenuShortcut,
            Action<int, string> onProgress)
        {
            Action<int, string> report = (pct, msg) =>
            {
                if (onProgress != null) onProgress(pct, msg);
            };

            report(2, "Stopping any running DeX One instances...");
            StopRunningProcesses();

            report(5, "Preparing installation directory...");
            Directory.CreateDirectory(installDir);

            Assembly asm = Assembly.GetExecutingAssembly();
            using (Stream payloadStream = asm.GetManifestResourceStream("DeXOne.payload.zip"))
            {
                if (payloadStream == null)
                    throw new InvalidOperationException("Embedded installation payload is missing.");

                using (ZipArchive archive = new ZipArchive(payloadStream, ZipArchiveMode.Read))
                {
                    int total = archive.Entries.Count;
                    int current = 0;
                    string fullInstallRoot = Path.GetFullPath(installDir).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;

                    foreach (ZipArchiveEntry entry in archive.Entries)
                    {
                        current++;
                        string relPath = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                        string destPath = Path.GetFullPath(Path.Combine(installDir, relPath));

                        if (!destPath.StartsWith(fullInstallRoot, StringComparison.OrdinalIgnoreCase))
                            continue;

                        if (string.IsNullOrEmpty(entry.Name))
                        {
                            Directory.CreateDirectory(destPath);
                            continue;
                        }

                        string parent = Path.GetDirectoryName(destPath);
                        if (!string.IsNullOrEmpty(parent))
                            Directory.CreateDirectory(parent);

                        entry.ExtractToFile(destPath, true);

                        if (current % 3 == 0 || current == total)
                        {
                            int pct = 8 + (int)((current / (double)Math.Max(1, total)) * 80.0);
                            report(pct, "Extracting: " + entry.FullName);
                        }
                    }
                }
            }

            report(90, "Configuring folder permissions...");
            GrantUsersModifyPermission(installDir);

            string launcherExe = Path.Combine(installDir, "DeX One.exe");
            string uninstallerExe = Path.Combine(installDir, "Uninstall DeX One.exe");
            string iconPath = Path.Combine(installDir, "DeX One.ico");

            if (createStartMenuShortcut)
            {
                report(93, "Creating Start Menu shortcuts...");
                string commonPrograms = Environment.GetFolderPath(Environment.SpecialFolder.CommonPrograms);
                string startFolder = Path.Combine(commonPrograms, AppName);
                Directory.CreateDirectory(startFolder);

                CreateShortcut(
                    Path.Combine(startFolder, "DeX One.lnk"),
                    launcherExe,
                    installDir,
                    iconPath,
                    "DeX One - Custom Android DeX / Pixel Desktop Alternative"
                );

                CreateShortcut(
                    Path.Combine(startFolder, "Uninstall DeX One.lnk"),
                    uninstallerExe,
                    installDir,
                    iconPath,
                    "Uninstall DeX One"
                );
            }

            if (createDesktopShortcut)
            {
                report(96, "Creating Desktop shortcut...");
                string publicDesktop = Environment.GetFolderPath(Environment.SpecialFolder.CommonDesktopDirectory);
                CreateShortcut(
                    Path.Combine(publicDesktop, "DeX One.lnk"),
                    launcherExe,
                    installDir,
                    iconPath,
                    "DeX One - Custom Android DeX / Pixel Desktop Alternative"
                );
            }

            report(98, "Registering application in Windows...");
            RegisterUninstaller(installDir, iconPath, uninstallerExe);

            report(100, "Installation complete!");
        }

        static void StopRunningProcesses()
        {
            foreach (string procName in new[] { "DeX One", "scrcpy" })
            {
                try
                {
                    foreach (Process p in Process.GetProcessesByName(procName))
                    {
                        try { p.Kill(); p.WaitForExit(1500); } catch { }
                    }
                }
                catch { }
            }
        }

        static void GrantUsersModifyPermission(string path)
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo
                {
                    FileName = "icacls.exe",
                    Arguments = "\"" + path + "\" /grant *S-1-5-32-545:(OI)(CI)M /T /Q",
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    WindowStyle = ProcessWindowStyle.Hidden
                };
                using (Process p = Process.Start(psi))
                {
                    p.WaitForExit(15000);
                }
            }
            catch { }
        }

        static void CreateShortcut(string shortcutPath, string targetPath, string workingDir, string iconPath, string description)
        {
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType == null) throw new InvalidOperationException("WScript.Shell COM object is unavailable.");

            object shell = Activator.CreateInstance(shellType);
            object shortcut = shellType.InvokeMember(
                "CreateShortcut",
                BindingFlags.InvokeMethod,
                null,
                shell,
                new object[] { shortcutPath }
            );

            Type shortcutType = shortcut.GetType();
            shortcutType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut, new object[] { targetPath });
            shortcutType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut, new object[] { workingDir });
            shortcutType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, shortcut, new object[] { iconPath + ",0" });
            shortcutType.InvokeMember("Description", BindingFlags.SetProperty, null, shortcut, new object[] { description });
            shortcutType.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
        }

        static void RegisterUninstaller(string installDir, string iconPath, string uninstallerExe)
        {
            long totalBytes = 0;
            try
            {
                foreach (string file in Directory.GetFiles(installDir, "*", SearchOption.AllDirectories))
                {
                    totalBytes += new FileInfo(file).Length;
                }
            }
            catch { }

            int estimatedKb = (int)Math.Max(1024, totalBytes / 1024);

            using (RegistryKey key = Registry.LocalMachine.CreateSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\" + AppName))
            {
                if (key == null) return;
                key.SetValue("DisplayName", AppName);
                key.SetValue("DisplayVersion", AppVersion);
                key.SetValue("Publisher", Publisher);
                key.SetValue("DisplayIcon", iconPath);
                key.SetValue("InstallLocation", installDir);
                key.SetValue("UninstallString", "\"" + uninstallerExe + "\"");
                key.SetValue("QuietUninstallString", "\"" + uninstallerExe + "\" /S");
                key.SetValue("EstimatedSize", estimatedKb, RegistryValueKind.DWord);
                key.SetValue("NoModify", 1, RegistryValueKind.DWord);
                key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            }
        }
    }

    internal class InstallerForm : Form
    {
        private TextBox _pathBox;
        private Button _browseBtn;
        private CheckBox _desktopChk;
        private CheckBox _startMenuChk;
        private CheckBox _launchChk;
        private ProgressBar _progressBar;
        private Label _statusLbl;
        private Button _installBtn;
        private Button _cancelBtn;
        private bool _installing;
        private bool _completed;

        public InstallerForm(string initialDir)
        {
            Text = Program.AppName + " Setup";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = true;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(540, 410);
            BackColor = Color.FromArgb(17, 19, 24);
            ForeColor = Color.FromArgb(230, 234, 242);
            Font = new Font("Segoe UI", 9.5f);

            try
            {
                Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            }
            catch { }

            BuildUI(string.IsNullOrEmpty(initialDir) ? Program.GetDefaultInstallDir() : initialDir);
        }

        private void BuildUI(string initialDir)
        {
            // Header banner
            Panel header = new Panel
            {
                Dock = DockStyle.Top,
                Height = 96,
                BackColor = Color.FromArgb(24, 28, 36)
            };

            PictureBox logoBox = new PictureBox
            {
                Location = new Point(24, 18),
                Size = new Size(60, 60),
                SizeMode = PictureBoxSizeMode.Zoom,
                BackColor = Color.Transparent
            };
            try
            {
                using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("DeXOne.logo.png"))
                {
                    if (s != null) logoBox.Image = Image.FromStream(s);
                }
            }
            catch { }

            Label titleLbl = new Label
            {
                Text = "DeX One Setup",
                Font = new Font("Segoe UI Semibold", 17f),
                ForeColor = Color.White,
                Location = new Point(98, 18),
                AutoSize = true
            };

            Label subLbl = new Label
            {
                Text = "Version " + Program.AppVersion + "  •  " + Program.Publisher + (Program.IsAdministrator() ? "  •  Administrator" : ""),
                Font = new Font("Segoe UI", 9f),
                ForeColor = Color.FromArgb(154, 164, 178),
                Location = new Point(100, 52),
                AutoSize = true
            };

            Panel divider = new Panel
            {
                Dock = DockStyle.Bottom,
                Height = 1,
                BackColor = Color.FromArgb(42, 48, 60)
            };

            header.Controls.Add(logoBox);
            header.Controls.Add(titleLbl);
            header.Controls.Add(subLbl);
            header.Controls.Add(divider);
            Controls.Add(header);

            // Install path section
            Label pathLbl = new Label
            {
                Text = "Destination Folder",
                Font = new Font("Segoe UI Semibold", 9.5f),
                ForeColor = Color.FromArgb(220, 226, 236),
                Location = new Point(26, 116),
                AutoSize = true
            };

            _pathBox = new TextBox
            {
                Text = initialDir,
                Location = new Point(26, 142),
                Size = new Size(396, 28),
                BackColor = Color.FromArgb(28, 33, 43),
                ForeColor = Color.White,
                BorderStyle = BorderStyle.FixedSingle
            };

            _browseBtn = new Button
            {
                Text = "Browse...",
                Location = new Point(430, 141),
                Size = new Size(84, 27),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(38, 44, 58),
                ForeColor = Color.White,
                Cursor = Cursors.Hand
            };
            _browseBtn.FlatAppearance.BorderColor = Color.FromArgb(60, 70, 90);
            _browseBtn.Click += (s, e) =>
            {
                using (FolderBrowserDialog dlg = new FolderBrowserDialog())
                {
                    dlg.Description = "Select DeX One installation folder";
                    dlg.SelectedPath = _pathBox.Text;
                    if (dlg.ShowDialog(this) == DialogResult.OK)
                    {
                        string chosen = dlg.SelectedPath;
                        if (!chosen.EndsWith(Program.AppName, StringComparison.OrdinalIgnoreCase))
                            chosen = Path.Combine(chosen, Program.AppName);
                        _pathBox.Text = chosen;
                    }
                }
            };

            // Options
            _desktopChk = new CheckBox
            {
                Text = "Create Desktop shortcut",
                Checked = true,
                Location = new Point(26, 186),
                AutoSize = true,
                ForeColor = Color.FromArgb(220, 226, 236)
            };

            _startMenuChk = new CheckBox
            {
                Text = "Create Start Menu shortcuts",
                Checked = true,
                Location = new Point(26, 214),
                AutoSize = true,
                ForeColor = Color.FromArgb(220, 226, 236)
            };

            _launchChk = new CheckBox
            {
                Text = "Launch DeX One after installation",
                Checked = true,
                Location = new Point(26, 242),
                AutoSize = true,
                ForeColor = Color.FromArgb(220, 226, 236)
            };

            // Progress
            _statusLbl = new Label
            {
                Text = "Ready to install DeX One (~310 MB required).",
                Location = new Point(26, 286),
                Size = new Size(488, 22),
                ForeColor = Color.FromArgb(154, 164, 178),
                AutoEllipsis = true
            };

            _progressBar = new ProgressBar
            {
                Location = new Point(26, 312),
                Size = new Size(488, 18),
                Minimum = 0,
                Maximum = 100,
                Value = 0,
                Style = ProgressBarStyle.Continuous
            };

            // Bottom buttons
            _installBtn = new Button
            {
                Text = "Install",
                Location = new Point(316, 354),
                Size = new Size(96, 34),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(76, 141, 246),
                ForeColor = Color.White,
                Font = new Font("Segoe UI Semibold", 9.5f),
                Cursor = Cursors.Hand
            };
            _installBtn.FlatAppearance.BorderSize = 0;
            _installBtn.Click += OnInstallClick;

            _cancelBtn = new Button
            {
                Text = "Cancel",
                Location = new Point(420, 354),
                Size = new Size(94, 34),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(38, 44, 58),
                ForeColor = Color.White,
                Cursor = Cursors.Hand
            };
            _cancelBtn.FlatAppearance.BorderColor = Color.FromArgb(60, 70, 90);
            _cancelBtn.Click += (s, e) =>
            {
                if (!_installing) Close();
            };

            Controls.AddRange(new Control[]
            {
                pathLbl, _pathBox, _browseBtn,
                _desktopChk, _startMenuChk, _launchChk,
                _statusLbl, _progressBar,
                _installBtn, _cancelBtn
            });
        }

        private void OnInstallClick(object sender, EventArgs e)
        {
            if (_completed)
            {
                if (_launchChk.Checked)
                {
                    string exe = Path.Combine(_pathBox.Text.Trim(), "DeX One.exe");
                    if (File.Exists(exe))
                    {
                        try
                        {
                            Process.Start(new ProcessStartInfo("explorer.exe", "\"" + exe + "\"") { UseShellExecute = true });
                        }
                        catch { }
                    }
                }
                Close();
                return;
            }

            string targetDir = _pathBox.Text.Trim();
            if (string.IsNullOrEmpty(targetDir))
            {
                MessageBox.Show(this, "Please select a valid installation folder.", "DeX One Setup", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            _installing = true;
            _pathBox.Enabled = false;
            _browseBtn.Enabled = false;
            _desktopChk.Enabled = false;
            _startMenuChk.Enabled = false;
            _installBtn.Enabled = false;
            _cancelBtn.Enabled = false;

            bool desktop = _desktopChk.Checked;
            bool startMenu = _startMenuChk.Checked;

            Thread worker = new Thread(() =>
            {
                try
                {
                    Program.PerformInstall(targetDir, desktop, startMenu, (pct, msg) =>
                    {
                        if (IsHandleCreated)
                        {
                            BeginInvoke((Action)(() =>
                            {
                                _progressBar.Value = Math.Max(0, Math.Min(100, pct));
                                _statusLbl.Text = msg;
                            }));
                        }
                    });

                    if (IsHandleCreated)
                    {
                        BeginInvoke((Action)(() =>
                        {
                            _installing = false;
                            _completed = true;
                            _progressBar.Value = 100;
                            _statusLbl.ForeColor = Color.FromArgb(116, 224, 152);
                            _statusLbl.Text = "DeX One has been installed successfully!";
                            _installBtn.Text = "Finish";
                            _installBtn.Enabled = true;
                            _cancelBtn.Visible = false;
                            _installBtn.Location = _cancelBtn.Location;
                        }));
                    }
                }
                catch (Exception ex)
                {
                    if (IsHandleCreated)
                    {
                        BeginInvoke((Action)(() =>
                        {
                            _installing = false;
                            _pathBox.Enabled = true;
                            _browseBtn.Enabled = true;
                            _desktopChk.Enabled = true;
                            _startMenuChk.Enabled = true;
                            _installBtn.Enabled = true;
                            _cancelBtn.Enabled = true;
                            _statusLbl.ForeColor = Color.FromArgb(242, 118, 118);
                            _statusLbl.Text = "Installation failed: " + ex.Message;
                            MessageBox.Show(this, "Installation failed:\n" + ex.Message, "DeX One Setup", MessageBoxButtons.OK, MessageBoxIcon.Error);
                        }));
                    }
                }
            });
            worker.IsBackground = true;
            worker.Start();
        }
    }
}

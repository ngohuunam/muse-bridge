using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

namespace MuseBridgeTray
{
    static class Program
    {
        private static NotifyIcon trayIcon;
        private static ContextMenuStrip contextMenu;
        private static ToolStripMenuItem menuOpenUI;
        private static ToolStripMenuItem menuStartStop;
        private static ToolStripMenuItem menuLogs;
        private static ToolStripMenuItem menuFunnel;
        private static ToolStripMenuItem menuAutostart;
        private static ToolStripMenuItem menuKill;
        private static ToolStripMenuItem menuExit;

        private static string baseDir;
        private static string port = "8931";
        private static string logFile;
        private static string icoPath;
        private static Process serverProcess = null;

        private static string AppName = "muse-bridge";
        private static string DisplayVersion = BuildInfo.Version;
        private static string DisplayName = "Muse Bridge v" + BuildInfo.Version;
        private static System.Windows.Forms.Timer versionTimer;
        private static string RegKey = @"Software\Microsoft\Windows\CurrentVersion\Run";

        [STAThread]
        static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            // Xác định thư mục gốc của dự án
            baseDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            logFile = Path.Combine(baseDir, @"logs\bridge.log");
            icoPath = Path.Combine(baseDir, @"app\static\tray_icon.ico");

            // Đảm bảo thư mục logs tồn tại
            string logsDir = Path.Combine(baseDir, "logs");
            if (!Directory.Exists(logsDir))
            {
                Directory.CreateDirectory(logsDir);
            }

            // Tạo icon khay hệ thống
            trayIcon = new NotifyIcon();
            trayIcon.Text = DisplayName;

            if (File.Exists(icoPath))
            {
                try { trayIcon.Icon = new Icon(icoPath); }
                catch { trayIcon.Icon = SystemIcons.Application; }
            }
            else
            {
                trayIcon.Icon = SystemIcons.Application;
            }

            // Tạo Context Menu
            contextMenu = new ContextMenuStrip();

            menuOpenUI = new ToolStripMenuItem("🌐 Mở Web UI");
            menuOpenUI.Font = new Font(menuOpenUI.Font, FontStyle.Bold);
            menuOpenUI.Click += (s, e) => OpenWebUI();
            contextMenu.Items.Add(menuOpenUI);

            menuStartStop = new ToolStripMenuItem("▶ Start Server");
            menuStartStop.Click += (s, e) => ToggleServer();
            contextMenu.Items.Add(menuStartStop);

            contextMenu.Items.Add(new ToolStripSeparator());

            menuLogs = new ToolStripMenuItem("📋 Xem Log");
            menuLogs.Click += (s, e) => OpenLogs();
            contextMenu.Items.Add(menuLogs);

            menuFunnel = new ToolStripMenuItem("🔗 Funnel /mcp: OFF");
            menuFunnel.Click += (s, e) => ToggleFunnel();
            contextMenu.Items.Add(menuFunnel);

            contextMenu.Items.Add(new ToolStripSeparator());

            menuAutostart = new ToolStripMenuItem("🚀 Khởi động cùng Windows");
            menuAutostart.CheckOnClick = true;
            menuAutostart.Checked = IsAutostartEnabled();
            menuAutostart.Click += (s, e) => ToggleAutostart();
            contextMenu.Items.Add(menuAutostart);

            menuKill = new ToolStripMenuItem("🛑 Kill Switch");
            menuKill.Click += (s, e) => ExecuteKillSwitch();
            contextMenu.Items.Add(menuKill);

            contextMenu.Items.Add(new ToolStripSeparator());

            menuExit = new ToolStripMenuItem("❌ Thoát (Exit)");
            menuExit.Click += (s, e) => ExitApp();
            contextMenu.Items.Add(menuExit);

            // Cập nhật trạng thái menu trước khi mở
            contextMenu.Opening += (s, e) =>
            {
                RefreshServerVersion();
                UpdateMenuState();
            };

            trayIcon.ContextMenuStrip = contextMenu;
            trayIcon.DoubleClick += (s, e) => OpenWebUI();
            trayIcon.Visible = true;

            // Tự khởi chạy server ngầm (worker: không chạm UI)
            ThreadPool.QueueUserWorkItem((state) =>
            {
                if (!IsServerRunning())
                {
                    StartServer();
                }
            });

            // Chạy trên UI thread (trước message loop) để set tooltip an toàn
            RefreshServerVersion();
            StartVersionWatcher();

            // Sau khi server kịp lên: cập nhật lại version + chào 1 lần (UI thread)
            System.Windows.Forms.Timer bootTimer = new System.Windows.Forms.Timer();
            bootTimer.Interval = 2000;
            bootTimer.Tick += (s2, e2) =>
            {
                bootTimer.Stop();
                bootTimer.Dispose();
                RefreshServerVersion();
                UpdateMenuState();
                try
                {
                    trayIcon.ShowBalloonTip(3000, DisplayName,
                        "Muse Bridge đang chạy!\nClick đúp để mở Web UI, chuột phải để mở menu.",
                        ToolTipIcon.Info);
                }
                catch { }
            };
            bootTimer.Start();

            Application.Run();
        }

        private static bool IsServerRunning()
        {
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + port + "/healthz");
                req.Timeout = 1200;
                req.Method = "GET";
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                {
                    return resp.StatusCode == HttpStatusCode.OK;
                }
            }
            catch
            {
                return false;
            }
        }

        private static void ApplyDisplayName()
        {
            DisplayName = string.IsNullOrEmpty(DisplayVersion)
                ? "Muse Bridge"
                : "Muse Bridge v" + DisplayVersion;
            try
            {
                if (trayIcon != null) trayIcon.Text = DisplayName;
            }
            catch { }
        }

        private static void StartVersionWatcher()
        {
            versionTimer = new System.Windows.Forms.Timer();
            versionTimer.Interval = 60000;
            // System.Windows.Forms.Timer.Tick chạy trên UI thread -> cập nhật tooltip an toàn
            versionTimer.Tick += (s, e) => RefreshServerVersion();
            versionTimer.Start();
        }

        private static void RefreshServerVersion()
        {
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + port + "/healthz");
                req.Timeout = 800;
                req.Method = "GET";
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                using (StreamReader reader = new StreamReader(resp.GetResponseStream()))
                {
                    string body = reader.ReadToEnd();
                    Match m = Regex.Match(body, "\"version\"\\s*:\\s*\"([0-9]+\\.[0-9]+\\.[0-9]+)\"");
                    if (m.Success)
                    {
                        DisplayVersion = m.Groups[1].Value;
                        ApplyDisplayName();
                    }
                }
            }
            catch { }
        }

        private static void StartServer()
        {
            try
            {
                if (IsServerRunning()) return;

                string pythonExe = @"C:\Python314\python.exe";
                if (!File.Exists(pythonExe))
                {
                    pythonExe = "python.exe";
                }

                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = pythonExe;
                psi.Arguments = "server.py";
                psi.WorkingDirectory = baseDir;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;

                serverProcess = Process.Start(psi);

                for (int i = 0; i < 30; i++)
                {
                    if (IsServerRunning()) break;
                    Thread.Sleep(100);
                }
            }
            catch (Exception ex)
            {
                trayIcon.ShowBalloonTip(2000, AppName, "Lỗi bật server: " + ex.Message, ToolTipIcon.Error);
            }
        }

        private static void StopServer()
        {
            try
            {
                if (serverProcess != null && !serverProcess.HasExited)
                {
                    serverProcess.Kill();
                    serverProcess = null;
                }
            }
            catch { }

            // Quét netstat để tắt process cổng 8931
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo("netstat", "-ano");
                psi.UseShellExecute = false;
                psi.RedirectStandardOutput = true;
                psi.CreateNoWindow = true;
                Process p = Process.Start(psi);
                string output = p.StandardOutput.ReadToEnd();
                p.WaitForExit();

                foreach (string line in output.Split('\n'))
                {
                    if (line.Contains(":" + port) && line.Contains("LISTENING"))
                    {
                        string[] parts = line.Trim().Split(new char[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                        if (parts.Length > 0)
                        {
                            string pidStr = parts[parts.Length - 1];
                            int pid;
                            if (int.TryParse(pidStr, out pid) && pid > 0)
                            {
                                try
                                {
                                    Process procToKill = Process.GetProcessById(pid);
                                    procToKill.Kill();
                                }
                                catch { }
                            }
                        }
                    }
                }
            }
            catch { }
        }

        private static void ToggleServer()
        {
            if (IsServerRunning())
            {
                StopServer();
                trayIcon.ShowBalloonTip(2000, AppName, "Server đã dừng.", ToolTipIcon.Info);
            }
            else
            {
                StartServer();
                bool ok = IsServerRunning();
                trayIcon.ShowBalloonTip(2000, AppName, ok ? "Server đã khởi chạy." : "Khởi chạy server thất bại!", ToolTipIcon.Info);
            }
            UpdateMenuState();
        }

        private static void OpenWebUI()
        {
            if (!IsServerRunning())
            {
                StartServer();
            }
            Process.Start("http://127.0.0.1:" + port + "/ui");
        }

        private static void OpenLogs()
        {
            if (File.Exists(logFile))
            {
                Process.Start(logFile);
            }
            else
            {
                Process.Start(Path.Combine(baseDir, "logs"));
            }
        }

        private static bool IsFunnelActive()
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo("tailscale", "funnel status");
                psi.UseShellExecute = false;
                psi.RedirectStandardOutput = true;
                psi.CreateNoWindow = true;
                Process p = Process.Start(psi);
                string outStr = p.StandardOutput.ReadToEnd();
                p.WaitForExit();
                return outStr.Contains("/mcp");
            }
            catch { return false; }
        }

        private static void ToggleFunnel()
        {
            bool active = IsFunnelActive();
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = "tailscale";
                if (active)
                {
                    psi.Arguments = "funnel --set-path /mcp off";
                }
                else
                {
                    psi.Arguments = "funnel --bg --set-path /mcp http://127.0.0.1:" + port + "/mcp";
                }
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                Process p = Process.Start(psi);
                p.WaitForExit();

                trayIcon.ShowBalloonTip(2000, AppName, "Tailscale Funnel /mcp: " + (active ? "ĐÃ TẮT" : "ĐÃ BẬT"), ToolTipIcon.Info);
            }
            catch (Exception ex)
            {
                trayIcon.ShowBalloonTip(2000, AppName, "Lỗi Funnel: " + ex.Message, ToolTipIcon.Error);
            }
            UpdateMenuState();
        }

        private static string GetStartupShortcutPath()
        {
            string appData = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
            return Path.Combine(appData, @"Microsoft\Windows\Start Menu\Programs\Startup\Muse Bridge.lnk");
        }

        private static bool IsAutostartEnabled()
        {
            if (File.Exists(GetStartupShortcutPath())) return true;
            try
            {
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(RegKey, false))
                {
                    if (key != null)
                    {
                        object val = key.GetValue(AppName);
                        return val != null;
                    }
                }
            }
            catch { }
            return false;
        }

        private static void SetAutostart(bool enable)
        {
            string exePath = Application.ExecutablePath;
            string lnkPath = GetStartupShortcutPath();

            if (enable)
            {
                // Registry Run
                try
                {
                    using (RegistryKey key = Registry.CurrentUser.OpenSubKey(RegKey, true))
                    {
                        if (key != null) key.SetValue(AppName, "\"" + exePath + "\"");
                    }
                }
                catch { }

                // Shortcut trong Startup folder qua WScript.Shell
                try
                {
                    Type shellType = Type.GetTypeFromProgID("WScript.Shell");
                    if (shellType != null)
                    {
                        dynamic shell = Activator.CreateInstance(shellType);
                        dynamic shortcut = shell.CreateShortcut(lnkPath);
                        shortcut.TargetPath = exePath;
                        shortcut.WorkingDirectory = baseDir;
                        if (File.Exists(icoPath)) shortcut.IconLocation = icoPath + ",0";
                        shortcut.Description = "Muse Bridge Tray Controller";
                        shortcut.Save();
                    }
                }
                catch { }
            }
            else
            {
                // Xoá Registry
                try
                {
                    using (RegistryKey key = Registry.CurrentUser.OpenSubKey(RegKey, true))
                    {
                        if (key != null) key.DeleteValue(AppName, false);
                    }
                }
                catch { }

                // Xoá shortcut
                try
                {
                    if (File.Exists(lnkPath)) File.Delete(lnkPath);
                }
                catch { }
            }
        }

        private static void ToggleAutostart()
        {
            bool current = menuAutostart.Checked;
            SetAutostart(current);
            trayIcon.ShowBalloonTip(2000, AppName, "Tự khởi động cùng Windows: " + (current ? "ĐÃ BẬT" : "ĐÃ TẮT"), ToolTipIcon.Info);
        }

        private static void ExecuteKillSwitch()
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo("tailscale", "funnel --set-path /mcp off");
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                Process.Start(psi);
            }
            catch { }

            StopServer();

            try
            {
                // Xoay token mới bằng python
                ProcessStartInfo psi = new ProcessStartInfo("python.exe", "-c \"import secrets, pathlib; (pathlib.Path('D:/Code/muse-bridge/.env')).write_text(f'MUSE_BRIDGE_TOKEN={secrets.token_hex(32)}\\n')\"");
                psi.WorkingDirectory = baseDir;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                Process.Start(psi);
            }
            catch { }

            trayIcon.ShowBalloonTip(3000, AppName, "Kill Switch kích hoạt!\nFunnel TẮT, server dừng, token đã xoay.", ToolTipIcon.Warning);
            UpdateMenuState();
        }

        private static void UpdateMenuState()
        {
            bool running = IsServerRunning();
            menuStartStop.Text = running ? "⏹ Stop Server" : "▶ Start Server";

            bool funnel = IsFunnelActive();
            menuFunnel.Text = funnel ? "🔗 Funnel /mcp: ON" : "🔗 Funnel /mcp: OFF";

            menuAutostart.Checked = IsAutostartEnabled();
        }

        private static void ExitApp()
        {
            StopServer();
            trayIcon.Visible = false;
            trayIcon.Dispose();
            Application.Exit();
        }
    }
}

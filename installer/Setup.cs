using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;

// Lili (\u7406\u7406) installer: extracts the bundled app to %LOCALAPPDATA%\Lili,
// creates a desktop shortcut, and launches the app.
class Program
{
    [STAThread]
    static void Main()
    {
        try
        {
            string target = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Lili");

            // 覆盖安装：先结束正在运行的旧实例，再删旧目录；删不掉就退回到"解压覆盖"。
            foreach (Process proc in Process.GetProcessesByName("Lili"))
            {
                try { proc.Kill(); proc.WaitForExit(3000); }
                catch { }
            }
            for (int i = 0; i < 5 && Directory.Exists(target); i++)
            {
                try { Directory.Delete(target, true); }
                catch { System.Threading.Thread.Sleep(300); }
            }
            Directory.CreateDirectory(target);

            string zipPath = Path.Combine(Path.GetTempPath(), "Lili_payload.zip");
            using (Stream res = Assembly.GetExecutingAssembly().GetManifestResourceStream("Lili.zip"))
            {
                if (res == null) throw new Exception("Payload resource is missing.");
                using (FileStream fs = File.Create(zipPath))
                {
                    res.CopyTo(fs);
                }
            }

            // 逐项解压并允许覆盖，避免旧文件残留时报"文件已存在"。
            using (ZipArchive archive = ZipFile.OpenRead(zipPath))
            {
                foreach (ZipArchiveEntry entry in archive.Entries)
                {
                    string dest = Path.Combine(target, entry.FullName);
                    if (entry.FullName.EndsWith("/"))
                    {
                        Directory.CreateDirectory(dest);
                        continue;
                    }
                    string dir = Path.GetDirectoryName(dest);
                    if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
                    entry.ExtractToFile(dest, true);
                }
            }
            try { File.Delete(zipPath); }
            catch { }

            string exePath = Path.Combine(target, "Lili.exe");
            CreateShortcut(exePath, target);
            Process.Start(exePath);
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                "Installation failed:\n" + ex.Message,
                "Lili Setup",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }
    }

    static void CreateShortcut(string exePath, string workDir)
    {
        try
        {
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            object shell = Activator.CreateInstance(shellType);
            string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            string linkPath = Path.Combine(desktop, "\u7406\u7406.lnk");
            object lnk = shellType.InvokeMember(
                "CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { linkPath });
            Type lnkType = lnk.GetType();
            lnkType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, lnk, new object[] { exePath });
            lnkType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, lnk, new object[] { workDir });
            // 图标优先用随程序一起解压出来的 app.ico，避免从 exe 取图标时被旧缓存带偏。
            string icoPath = Path.Combine(workDir, "app.ico");
            if (File.Exists(icoPath))
            {
                lnkType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, lnk, new object[] { icoPath + ",0" });
            }
            lnkType.InvokeMember("Description", BindingFlags.SetProperty, null, lnk, new object[] { "Lili" });
            lnkType.InvokeMember("Save", BindingFlags.InvokeMethod, null, lnk, new object[] { });
        }
        catch
        {
            // Shortcut failure should not block installation.
        }
    }
}

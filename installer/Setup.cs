using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;

// MindCompanion installer: extracts the bundled app to %LOCALAPPDATA%\MindCompanion,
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
                "MindCompanion");

            if (Directory.Exists(target))
            {
                try { Directory.Delete(target, true); }
                catch { }
            }
            Directory.CreateDirectory(target);

            string zipPath = Path.Combine(Path.GetTempPath(), "MindCompanion_payload.zip");
            using (Stream res = Assembly.GetExecutingAssembly().GetManifestResourceStream("MindCompanion.zip"))
            {
                if (res == null) throw new Exception("Payload resource is missing.");
                using (FileStream fs = File.Create(zipPath))
                {
                    res.CopyTo(fs);
                }
            }

            ZipFile.ExtractToDirectory(zipPath, target);
            try { File.Delete(zipPath); }
            catch { }

            string exePath = Path.Combine(target, "MindCompanion.exe");
            CreateShortcut(exePath, target);
            Process.Start(exePath);
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                "Installation failed:\n" + ex.Message,
                "MindCompanion Setup",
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
            string linkPath = Path.Combine(desktop, "MindCompanion.lnk");
            object lnk = shellType.InvokeMember(
                "CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { linkPath });
            Type lnkType = lnk.GetType();
            lnkType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, lnk, new object[] { exePath });
            lnkType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, lnk, new object[] { workDir });
            lnkType.InvokeMember("Description", BindingFlags.SetProperty, null, lnk, new object[] { "MindCompanion" });
            lnkType.InvokeMember("Save", BindingFlags.InvokeMethod, null, lnk, new object[] { });
        }
        catch
        {
            // Shortcut failure should not block installation.
        }
    }
}

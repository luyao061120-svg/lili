# Build Lili-Setup.exe with the C# compiler that ships with Windows.
# Usage (from the project root):
#   powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root "dist\Lili"
if (-not (Test-Path (Join-Path $dist "Lili.exe"))) {
    throw "dist\Lili\Lili.exe not found. Run build_desktop.py first."
}

# Use an ASCII staging directory; some Windows packaging tools mishandle non-ASCII paths.
$stage = "C:\Users\Public\lili_setup"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage -Force | Out-Null

# Use a standalone .ico for the desktop shortcut: pulling the icon from the exe
# can keep showing a stale cached icon on some machines.
$icoSrc = Join-Path $root "static\icon.ico"
if (Test-Path $icoSrc) { Copy-Item $icoSrc (Join-Path $dist "app.ico") -Force }

Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = Join-Path $stage "Lili.zip"
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    $dist, $zip, "Optimal", $false, [System.Text.Encoding]::UTF8)

Copy-Item (Join-Path $PSScriptRoot "Setup.cs") (Join-Path $stage "Setup.cs") -Force

$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $csc)) { throw "csc.exe not found: $csc" }

$out = Join-Path $stage "Lili-Setup.exe"
$icon = Join-Path $root "static\icon.ico"
& $csc /nologo /target:winexe "/out:$out" "/resource:$zip,Lili.zip" "/win32icon:$icon" `
    /r:System.Windows.Forms.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll `
    (Join-Path $stage "Setup.cs")
if ($LASTEXITCODE -ne 0) { throw "csc failed with exit code $LASTEXITCODE" }
if (-not (Test-Path $out)) { throw "Installer was not generated." }

$outDir = Join-Path $PSScriptRoot "output"
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
Copy-Item $out (Join-Path $outDir "Lili-Setup.exe") -Force

$sizeMB = [math]::Round((Get-Item (Join-Path $outDir "Lili-Setup.exe")).Length / 1MB, 1)
Write-Output "OK installer\output\Lili-Setup.exe ($sizeMB MB)"

# Build MindCompanion-Setup.exe with the C# compiler that ships with Windows.
# Usage (from the project root):
#   powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root "dist\MindCompanion"
if (-not (Test-Path (Join-Path $dist "MindCompanion.exe"))) {
    throw "dist\MindCompanion\MindCompanion.exe not found. Run build_desktop.py first."
}

# Use an ASCII staging directory; some Windows packaging tools mishandle non-ASCII paths.
$stage = "C:\Users\Public\mc_setup"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage -Force | Out-Null

Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = Join-Path $stage "MindCompanion.zip"
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    $dist, $zip, "Optimal", $false, [System.Text.Encoding]::UTF8)

Copy-Item (Join-Path $PSScriptRoot "Setup.cs") (Join-Path $stage "Setup.cs") -Force

$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $csc)) { throw "csc.exe not found: $csc" }

$out = Join-Path $stage "MindCompanion-Setup.exe"
& $csc /nologo /target:winexe "/out:$out" "/resource:$zip,MindCompanion.zip" `
    /r:System.Windows.Forms.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll `
    (Join-Path $stage "Setup.cs")
if ($LASTEXITCODE -ne 0) { throw "csc failed with exit code $LASTEXITCODE" }
if (-not (Test-Path $out)) { throw "Installer was not generated." }

$outDir = Join-Path $PSScriptRoot "output"
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
Copy-Item $out (Join-Path $outDir "MindCompanion-Setup.exe") -Force

$sizeMB = [math]::Round((Get-Item (Join-Path $outDir "MindCompanion-Setup.exe")).Length / 1MB, 1)
Write-Output "OK installer\output\MindCompanion-Setup.exe ($sizeMB MB)"

$ErrorActionPreference = "Stop"

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$InstallerDir = $PSScriptRoot
$Csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"

if (-not (Test-Path $Csc)) {
    throw "C# compiler not found at $Csc"
}

Write-Host "1. Compiling DeX One.exe..."
& $Csc /nologo /platform:x64 /target:winexe /optimize+ `
    /win32icon:"$RootDir\DeX One.ico" `
    /win32manifest:"$InstallerDir\launcher.manifest" `
    /r:System.Windows.Forms.dll `
    /r:System.Management.dll `
    /out:"$InstallerDir\DeX One.exe" `
    "$InstallerDir\Launcher.cs"
if ($LASTEXITCODE -ne 0) { throw "Failed to compile DeX One.exe" }

Write-Host "2. Compiling Uninstall DeX One.exe..."
& $Csc /nologo /platform:x64 /target:winexe /optimize+ `
    /win32icon:"$RootDir\DeX One.ico" `
    /win32manifest:"$InstallerDir\installer.manifest" `
    /r:System.Windows.Forms.dll `
    /r:System.Management.dll `
    /out:"$InstallerDir\Uninstall DeX One.exe" `
    "$InstallerDir\Uninstaller.cs"
if ($LASTEXITCODE -ne 0) { throw "Failed to compile Uninstall DeX One.exe" }

Write-Host "3. Packaging payload.zip..."
$PayloadZip = Join-Path $InstallerDir "payload.zip"
if (Test-Path $PayloadZip) { Remove-Item $PayloadZip -Force }

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$Archive = [System.IO.Compression.ZipFile]::Open($PayloadZip, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    $RootFiles = @(
        "dex_server.py",
        "display_profile.py",
        "DeX One Launcher.bat",
        "DeX One Launcher.vbs",
        "DeX One.ico",
        "DeX One.png",
        "dex-companion.apk",
        "LICENSE",
        "README.md"
    )

    foreach ($f in $RootFiles) {
        $full = Join-Path $RootDir $f
        if (Test-Path $full) {
            [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                $Archive, $full, $f, [System.IO.Compression.CompressionLevel]::Fastest
            ) | Out-Null
        }
    }

    # Add compiled launcher and uninstaller to root of install dir
    [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
        $Archive, (Join-Path $InstallerDir "DeX One.exe"), "DeX One.exe", [System.IO.Compression.CompressionLevel]::Fastest
    ) | Out-Null
    [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
        $Archive, (Join-Path $InstallerDir "Uninstall DeX One.exe"), "Uninstall DeX One.exe", [System.IO.Compression.CompressionLevel]::Fastest
    ) | Out-Null

    # Add dist and wallpapers directories
    foreach ($dirName in @("dist", "wallpapers")) {
        $dirPath = Join-Path $RootDir $dirName
        if (Test-Path $dirPath) {
            $files = Get-ChildItem -Path $dirPath -Recurse -File
            foreach ($file in $files) {
                if ($file.FullName -match "\\icon_cache\\") { continue }
                $rel = $file.FullName.Substring($RootDir.Length + 1).Replace('\', '/')
                $level = if ($file.Extension -match "\.(mp4|png|jpg|ico)$") {
                    [System.IO.Compression.CompressionLevel]::NoCompression
                } else {
                    [System.IO.Compression.CompressionLevel]::Fastest
                }
                [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                    $Archive, $file.FullName, $rel, $level
                ) | Out-Null
            }
        }
    }
}
finally {
    $Archive.Dispose()
}

$zipMb = [math]::Round((Get-Item $PayloadZip).Length / 1MB, 2)
Write-Host "   payload.zip created ($zipMb MB)"

Write-Host "4. Compiling DeX One Installer.exe..."
$OutInstaller = Join-Path $RootDir "DeX One Installer.exe"
& $Csc /nologo /platform:x64 /target:winexe /optimize+ `
    /win32icon:"$RootDir\DeX One.ico" `
    /win32manifest:"$InstallerDir\installer.manifest" `
    /r:System.Windows.Forms.dll `
    /r:System.Drawing.dll `
    /r:System.IO.Compression.dll `
    /r:System.IO.Compression.FileSystem.dll `
    /resource:"$PayloadZip,DeXOne.payload.zip" `
    /resource:"$RootDir\DeX One.png,DeXOne.logo.png" `
    /out:"$OutInstaller" `
    "$InstallerDir\Installer.cs"
if ($LASTEXITCODE -ne 0) { throw "Failed to compile DeX One Installer.exe" }

$exeMb = [math]::Round((Get-Item $OutInstaller).Length / 1MB, 2)
Write-Host "Done! Built: $OutInstaller ($exeMb MB)"

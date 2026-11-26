# Adds "Uni-Converter" to the Windows right-click > Send to menu.
# Usage:  .\install_sendto.ps1 [path\to\UniConverter.exe]
#         .\install_sendto.ps1 -Uninstall
param(
    [string]$ExePath = "$PSScriptRoot\dist\UniConverter.exe",
    [switch]$Uninstall
)
$ErrorActionPreference = "Stop"
$shortcut = Join-Path ([Environment]::GetFolderPath("SendTo")) "Uni-Converter.lnk"

if ($Uninstall) {
    Remove-Item $shortcut -ErrorAction SilentlyContinue
    Write-Host "Removed the Send to shortcut."
    exit 0
}

if (-not (Test-Path $ExePath)) {
    Write-Error "Can't find $ExePath. Build it first with .\build_exe.ps1, or pass the path to UniConverter.exe."
}

$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($shortcut)
$link.TargetPath = (Resolve-Path $ExePath).Path
$link.Description = "Convert files offline with Uni-Converter"
$link.Save()
Write-Host "Done: right-click any files > Send to > Uni-Converter"

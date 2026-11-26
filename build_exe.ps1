# Builds dist\UniConverter.exe (one file, no console window).
# Run from the project folder with the venv active:  .\build_exe.ps1
# (No $ErrorActionPreference = "Stop": PyInstaller logs to stderr, which
#  Windows PowerShell 5.1 would treat as an error. We check the exit code instead.)

python -m PyInstaller app.py `
    --noconfirm --clean --onefile --windowed `
    --name UniConverter `
    --icon uniconverter\assets\icon.ico `
    --add-data "uniconverter\assets;uniconverter\assets" `
    --collect-all pillow_heif `
    --collect-all pymupdf `
    --collect-submodules pdf2docx `
    --collect-data customtkinter `
    --collect-all tkinterdnd2

if ($LASTEXITCODE -ne 0) { Write-Error "PyInstaller failed (exit code $LASTEXITCODE)"; exit $LASTEXITCODE }
Write-Host "`nBuilt: $(Resolve-Path dist\UniConverter.exe)"

# Builds dist\BetterGM320.exe (single file). Run from the repo root in PowerShell.
$ErrorActionPreference = "Stop"
python -m pip install -r requirements.txt pyinstaller
python tools\make_icon.py
python -m PyInstaller --noconfirm --onefile --windowed `
    --name BetterGM320 `
    --collect-data better_gm320 `
    --icon assets\icon.ico `
    run.pyw
Write-Host "`nBuilt: dist\BetterGM320.exe"

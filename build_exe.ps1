# 打包单文件 Windows exe
# 产物：dist\Planimeter.exe

$ErrorActionPreference = "Stop"

python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name Planimeter `
    --icon "assets\planimeter.ico" `
    --add-data "assets\planimeter.ico;assets" `
    planimeter.py

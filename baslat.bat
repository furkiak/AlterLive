@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Ilk kurulum yapiliyor...
    call kurulum\kur.bat || exit /b 1
)
start "" .venv\Scripts\pythonw.exe -m alterlive

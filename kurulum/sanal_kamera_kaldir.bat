@echo off
rem AlterLive - sanal kamera surucusunu kaldirir (yonetici olarak).
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)
cd /d "%~dp0"
regsvr32 /u /s "unitycapture\UnityCaptureFilter32.dll"
regsvr32 /u /s "unitycapture\UnityCaptureFilter64.dll"
echo Sanal kamera kaldirildi.
pause

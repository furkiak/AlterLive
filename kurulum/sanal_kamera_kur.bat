@echo off
setlocal
rem AlterLive - sanal kamera surucusunu kurar (bir kere, yonetici olarak).
rem Kullanilan surucu: Unity Capture DirectShow filtresi (MIT lisansi, github.com/schellingb/UnityCapture)
rem Kamera, Zoom / Discord / Teams / Meet / OBS gibi tum uygulamalarda "AlterLive Camera" adiyla gorunur.

net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Yonetici izni isteniyor...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"
if not exist unitycapture mkdir unitycapture
set "URL=https://github.com/schellingb/UnityCapture/raw/master/Install"
for %%F in (UnityCaptureFilter32.dll UnityCaptureFilter64.dll) do (
    if not exist "unitycapture\%%F" (
        echo %%F indiriliyor...
        curl.exe -L --fail -o "unitycapture\%%F" "%URL%/%%F" || goto hata
    )
)

regsvr32 /s "unitycapture\UnityCaptureFilter32.dll" "/i:UnityCaptureName=AlterLive Camera" || goto hata
regsvr32 /s "unitycapture\UnityCaptureFilter64.dll" "/i:UnityCaptureName=AlterLive Camera" || goto hata
echo.
echo Sanal kamera kuruldu: "AlterLive Camera"
echo Not: Bu klasoru (kurulum\unitycapture) silme; surucu buradan calisir.
pause
exit /b 0

:hata
echo.
echo HATA: Sanal kamera kurulamadi.
pause
exit /b 1

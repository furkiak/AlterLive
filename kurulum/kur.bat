@echo off
setlocal
rem AlterLive - kurulum: sanal ortam + GPU'ya uygun paketler.
cd /d "%~dp0\.."

where python >nul 2>&1 || (echo Python 3.10-3.12 bulunamadi: https://www.python.org/downloads/ & exit /b 1)
if not exist .venv\Scripts\python.exe (
    echo Sanal ortam olusturuluyor...
    python -m venv .venv || exit /b 1
)
set "PY=.venv\Scripts\python.exe"
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt || exit /b 1

for /f "usebackq delims=" %%G in (`powershell -NoProfile -Command "(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join ';'"`) do set "GPU=%%G"
echo Ekran karti: %GPU%
echo %GPU% | find /i "NVIDIA" >nul
if %errorlevel%==0 (
    echo NVIDIA bulundu: CUDA paketleri kuruluyor...
    %PY% -m pip install onnxruntime-gpu || exit /b 1
    %PY% -m pip install torch --index-url https://download.pytorch.org/whl/cu124 || exit /b 1
    goto bitti
)
echo %GPU% | findstr /i "AMD Radeon Intel Arc" >nul
if %errorlevel%==0 (
    echo AMD/Intel bulundu: DirectML paketleri kuruluyor...
    %PY% -m pip install onnxruntime-directml torch-directml || exit /b 1
    echo %GPU% | findstr /i /r "RX.7[0-9][0-9][0-9] RX.9[0-9][0-9][0-9] R9700" >nul && (
        echo.
        echo Ipucu: AMD RX 7000/9000 kartinda egitimi hizlandirmak icin kurulum\egitim_rocm_kur.bat calistirin.
    )
    goto bitti
)
echo Uygun GPU bulunamadi: CPU paketleri kuruluyor (yavas calisir)...
%PY% -m pip install onnxruntime torch --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple || exit /b 1

:bitti
echo.
echo Kurulum tamam. Modeller ilk acilista indirilir (~2 GB).
echo Sanal kamera icin: kurulum\sanal_kamera_kur.bat (yonetici olarak, bir kez)
echo Sanal mikrofon icin: VB-Audio Virtual Cable  https://vb-audio.com/Cable/
exit /b 0

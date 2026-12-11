@echo off
setlocal
rem AlterLive - AMD ROCm egitim ortami (istege bagli).
rem DirectML ile egitim yavastir; AMD'nin resmi ROCm PyTorch'u RX 7000 / RX 9000 kartlarda cok daha hizlidir.
rem Gereken: AMD Adrenalin 26.2.2 veya daha yeni surucu. Indirme ~4 GB.
rem Python 3.12 proje klasorune (.python) kurulur, sistemdeki Python'a dokunulmaz.
cd /d "%~dp0\.."

if not exist .venv\Scripts\python.exe (echo Once kurulum\kur.bat calistirilmali. & exit /b 1)
set "UV=.venv\Scripts\uv.exe"
if not exist %UV% (.venv\Scripts\python.exe -m pip install uv || exit /b 1)
set "UV_PYTHON_INSTALL_DIR=%CD%\.python"

if not exist .venv-rocm\Scripts\python.exe (
    echo Python 3.12 ve egitim ortami hazirlaniyor...
    %UV% python install 3.12 --no-bin || exit /b 1
    %UV% venv .venv-rocm --python 3.12 --seed || exit /b 1
)
set "PY=.venv-rocm\Scripts\python.exe"
if exist .venv-rocm\alterlive_hazir del .venv-rocm\alterlive_hazir
set "R=https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1"

echo ROCm SDK ve PyTorch kuruluyor (birkac dakika surebilir)...
%UV% pip install --python %PY% ^
  %R%/rocm_sdk_core-7.2.1-py3-none-win_amd64.whl ^
  %R%/rocm_sdk_devel-7.2.1-py3-none-win_amd64.whl ^
  %R%/rocm_sdk_libraries_custom-7.2.1-py3-none-win_amd64.whl ^
  %R%/rocm-7.2.1.tar.gz ^
  %R%/torch-2.9.1%%2Brocm7.2.1-cp312-cp312-win_amd64.whl ^
  %R%/torchaudio-2.9.1%%2Brocm7.2.1-cp312-cp312-win_amd64.whl ^
  %R%/torchvision-0.24.1%%2Brocm7.2.1-cp312-cp312-win_amd64.whl || exit /b 1
%UV% pip install --python %PY% -r requirements-egitim.txt || exit /b 1

%PY% -c "import torch,sys; ok=torch.cuda.is_available(); print('ROCm GPU:', torch.cuda.get_device_name(0) if ok else 'BULUNAMADI'); sys.exit(0 if ok else 1)"
if errorlevel 1 (
    echo.
    echo ROCm ekran kartini goremedi. Surucuyu guncelleyin ^(Adrenalin 26.2.2+^) veya kartiniz desteklenmiyor olabilir.
    echo Egitim DirectML ile calismaya devam eder. Ortami kaldirmak icin .venv-rocm klasorunu silin.
    exit /b 1
)
echo ROCm %DATE% %TIME%> .venv-rocm\alterlive_hazir
echo.
echo Tamam. Egitimler artik otomatik olarak ROCm ortaminda calisir.
exit /b 0

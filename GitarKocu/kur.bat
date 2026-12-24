@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Gitar Kocu - Kurulum
echo.
echo ==========================================
echo    GITAR KOCU - KURULUM
echo ==========================================
echo.

set "PY="
py -3.12 --version >nul 2>&1
if not errorlevel 1 set "PY=py -3.12"
if defined PY goto python_var
python --version 2>nul | findstr /r /c:"Python 3\.1[0-3]\." >nul
if not errorlevel 1 set "PY=python"
if defined PY goto python_var

echo Python bulunamadi. Simdi otomatik kurulacak, biraz surebilir...
echo.
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
if errorlevel 1 goto python_elle
echo.
echo ------------------------------------------
echo Python kuruldu.
echo Bu pencereyi KAPAT ve kur.bat dosyasina TEKRAR cift tikla.
echo ------------------------------------------
pause
exit /b 0

:python_elle
echo.
echo Otomatik kurulum olmadi. Tarayicida Python sayfasi acilacak.
echo "Python 3.12" icin "Windows installer 64-bit" dosyasini indir ve kur.
echo KURULUMUN ILK EKRANINDA "Add python.exe to PATH" kutusunu ISARETLE.
echo Kurulum bitince kur.bat dosyasina tekrar cift tikla.
start https://www.python.org/downloads/windows/
pause
exit /b 1

:python_var
echo Python bulundu:
%PY% --version
echo.
if exist ".venv\Scripts\python.exe" goto paketler
echo Sanal ortam olusturuluyor...
%PY% -m venv .venv
if errorlevel 1 goto hata

:paketler
echo Paketler indiriliyor ve kuruluyor. Internet hizina gore birkac dakika surebilir...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto hata

echo.
echo ------------------------------------------
echo Sarki ayirma modeli icin PyTorch kontrol ediliyor
echo ------------------------------------------
set "GPU=0"
set "TORCH_URL=https://download.pytorch.org/whl/cpu"
where nvidia-smi >nul 2>&1
if errorlevel 1 goto torch_kontrol
set "GPU=1"
set "TORCH_URL=https://download.pytorch.org/whl/cu121"
echo NVIDIA ekran karti bulundu, GPU surumu kurulacak.

:torch_kontrol
".venv\Scripts\python.exe" -c "import os,sys,torch; sys.exit(0 if (torch.cuda.is_available() or os.environ.get('GPU')=='0') else 1)" >nul 2>&1
if not errorlevel 1 goto demucs
echo PyTorch indiriliyor. Yaklasik 2.5 GB, internet hizina gore uzun surebilir...
".venv\Scripts\python.exe" -m pip uninstall -y torch torchaudio >nul 2>&1
".venv\Scripts\python.exe" -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url %TORCH_URL%
if errorlevel 1 goto ayirma_hata

:demucs
echo Demucs sarki ayirma modeli kuruluyor...
".venv\Scripts\python.exe" -m pip install --no-deps demucs==4.0.1
if errorlevel 1 goto ayirma_hata
".venv\Scripts\python.exe" -m pip install dora-search einops julius openunmix pyyaml tqdm
if errorlevel 1 goto ayirma_hata
".venv\Scripts\python.exe" -m pip install lameenc >nul 2>&1
".venv\Scripts\python.exe" -c "import torch, demucs.pretrained, demucs.apply; print('Demucs hazir. GPU:', torch.cuda.is_available())"
if errorlevel 1 goto ayirma_hata
goto nota_model

:ayirma_hata
echo.
echo UYARI: Sarki ayirma paketleri kurulamadi.
echo Uygulama yine calisir, sarkilari "Ayirmadan ekle" ile ekleyebilirsin.
echo Bu pencerenin ekran goruntusunu Claude'a gonder.
pause

:nota_model
echo.
echo ------------------------------------------
echo Nota cikarma modeli kuruluyor (Basic Pitch)
echo ------------------------------------------
".venv\Scripts\python.exe" -m pip install onnxruntime
".venv\Scripts\python.exe" -m pip install --no-deps --ignore-requires-python basic-pitch==0.4.0
".venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, '.'); import onnxruntime; from motor.transkripsiyon import bp_model_yolu; y = bp_model_yolu(); print('Basic Pitch modeli:', y); sys.exit(0 if y else 1)"
if errorlevel 1 echo UYARI: Basic Pitch kurulamadi. Uygulama yedek algilayiciyla calisir, ekran goruntusunu Claude'a gonder.

echo Guitar Pro tab okuyucusu kuruluyor (PyGuitarPro)...
".venv\Scripts\python.exe" -m pip install PyGuitarPro
if errorlevel 1 echo UYARI: PyGuitarPro kurulamadi. .gp3 .gp4 .gp5 dosyalari acilamaz; MusicXML ve .gp yine calisir.

:testler
echo.
echo Testler calistiriliyor...
".venv\Scripts\python.exe" testler\hepsi.py
if errorlevel 1 goto test_hata

echo.
echo Masaustu kisayolu olusturuluyor...
set "GK_DIR=%CD%"
set "GK_IKON=%CD%\arayuz\GitarKocu.ico"
if not exist "%GK_IKON%" set "GK_IKON=%CD%\arayuz\varsayilan.ico"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Gitar Ko'+[char]0xE7+'u.lnk'); $s.TargetPath=$env:GK_DIR+'\.venv\Scripts\pythonw.exe'; $s.Arguments='app.py'; $s.WorkingDirectory=$env:GK_DIR; $s.IconLocation=$env:GK_IKON; $s.Description='Gitar Kocu'; $s.Save()"
if errorlevel 1 echo UYARI: Masaustu kisayolu olusturulamadi. Uygulamayi baslat.bat ile acabilirsin.
echo.
echo ==========================================
echo    KURULUM TAMAM!
echo    Masaustundeki "Gitar Kocu" simgesine cift tikla.
echo    (Simge yoksa: bu klasordeki baslat.bat)
echo ==========================================
pause
exit /b 0

:test_hata
echo.
echo Kurulum bitti ama bir test basarisiz oldu.
echo Bu pencerenin ekran goruntusunu Claude'a gonder.
pause
exit /b 1

:hata
echo.
echo ==========================================
echo    KURULUMDA HATA OLDU
echo    Bu pencerenin ekran goruntusunu Claude'a gonder.
echo ==========================================
pause
exit /b 1

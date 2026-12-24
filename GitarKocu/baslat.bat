@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Gitar Kocu
if exist ".venv\Scripts\python.exe" goto calistir
echo Once kur.bat dosyasina cift tiklayip kurulumu yap.
pause
exit /b 1

:calistir
echo Gitar Kocu aciliyor... Bu siyah pencereyi kapatma, uygulama ile birlikte kapanir.
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto hata
exit /b 0

:hata
echo.
echo Uygulama bir hatayla kapandi.
echo Bu pencerenin ve hata_kaydi.txt dosyasinin ekran goruntusunu Claude'a gonder.
pause
exit /b 1

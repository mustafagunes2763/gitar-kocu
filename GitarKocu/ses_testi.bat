@echo off
cd /d "%~dp0"
echo Ses karti test ediliyor. Uygulama aciksa once KAPAT.
echo.
".venv\Scripts\python.exe" testler\ses_testi.py
echo.
pause

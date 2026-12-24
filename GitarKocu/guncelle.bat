@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Gitar Kocu - Guncelleme
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0guncelle.ps1"
echo.
pause

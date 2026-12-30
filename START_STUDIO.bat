@echo off
setlocal
title Muse AI Personal Studio
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Chua co moi truong Python .venv.
  echo Xem cach cai trong docs\INSTALL_GUIDE.md
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 "backend\run_studio.py"
if errorlevel 1 (
  echo.
  echo Studio dung vi loi. Doc thong bao phia tren.
  pause
)
endlocal

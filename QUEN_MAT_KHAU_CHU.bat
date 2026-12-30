@echo off
rem Dat lai mat khau chu Studio khi quen.
cd /d "%~dp0"
".venv\Scripts\python.exe" backend\tools\reset_owner_password.py
pause

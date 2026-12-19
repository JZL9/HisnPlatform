@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "scripts\launch_extension_demo.py"
) else (
  py -3 "scripts\launch_extension_demo.py"
)
if errorlevel 1 (
  echo.
  pause
)

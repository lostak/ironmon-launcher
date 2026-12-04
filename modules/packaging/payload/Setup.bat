@echo off
setlocal
cd /d "%~dp0"
title Ironmon setup
call :findpy
if not defined PY (
  echo Python 3.11 or newer is needed and wasn't found.
  where winget >nul 2>nul && (
    choice /m "Install Python 3.14 from the Python Software Foundation with winget"
    if not errorlevel 2 winget install -e --id Python.Python.3.14 --scope user --accept-package-agreements
    call :findpy
  )
)
if not defined PY (
  echo Install Python from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^), then run Setup.bat again.
  pause
  exit /b 1
)
"%PY%" -I "%~dp0setup\first_run.py" %*
set RC=%ERRORLEVEL%
echo.
pause
exit /b %RC%

:findpy
set PY=
if exist "%~dp0Python\python.exe" set "PY=%~dp0Python\python.exe"
if defined PY exit /b 0
for /f "delims=" %%P in ('py -3 -c "import sys;print(sys.executable if sys.version_info>=(3,11) else '')" 2^>nul') do set PY=%%P
if defined PY exit /b 0
for /f "delims=" %%P in ('python -c "import sys;print(sys.executable if sys.version_info>=(3,11) else '')" 2^>nul') do set PY=%%P
exit /b 0

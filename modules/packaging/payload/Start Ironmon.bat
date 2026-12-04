@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0setup\installed.json" (
  echo First start: running setup to fetch BizHawk, the tracker and the randomizer.
  echo ^(The full download already includes them and skips this.^)
  call "%~dp0Setup.bat"
  if not exist "%~dp0setup\installed.json" exit /b 1
)
rem the launcher looks for Java on PATH: make the portable copy visible even before Windows refreshes PATH
if exist "%~dp0Java\bin\java.exe" set "PATH=%~dp0Java\bin;%PATH%"
rem Python: the app's own copy (full download) first, else an installed Python 3
set PYW=
if exist "%~dp0Python\pythonw.exe" set "PYW=%~dp0Python\pythonw.exe"
if not defined PYW for /f "delims=" %%P in ('py -3 -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))" 2^>nul') do set PYW=%%P
if not defined PYW for /f "delims=" %%P in ('python -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))" 2^>nul') do set PYW=%%P
if not defined PYW (
  echo Python wasn't found. Run Setup.bat first.
  pause
  exit /b 1
)
rem first start of the full download: a Start menu shortcut with the launcher's icon and taskbar ID
if not exist "%~dp0setup\shortcuts.json" "%PYW%" -I "%~dp0setup\shortcuts.py"
start "" "%PYW%" "%~dp0Launcher\ironmon_launcher.pyw" %*

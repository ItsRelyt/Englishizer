@echo off
setlocal EnableExtensions
title Englishizer

rem Englishizer desktop helper launcher.
rem   * finds a real Python 3 (never the Microsoft Store stub on PATH)
rem   * installs pynput + uiautomation once, then runs fully offline
rem   * starts the helper with pythonw so no console window stays open

set "APP_DIR=%~dp0"
set "CFG_DIR=%USERPROFILE%\Englishizer"
if not exist "%CFG_DIR%" mkdir "%CFG_DIR%" >nul 2>nul

set "DEBUG="
if /I "%~1"=="--debug" set "DEBUG=--debug"
if /I "%~1"=="--console" set "DEBUG=--debug"

rem ---- 1. locate the interpreter -------------------------------------------
set "PY="
if exist "%CFG_DIR%\python.txt" set /p PY=<"%CFG_DIR%\python.txt"
if defined PY if not exist "%PY%" set "PY="

if not defined PY (
  for %%P in (
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
    "C:\Python312\python.exe"
    "C:\Python311\python.exe"
    "C:\Program Files\Python312\python.exe"
  ) do if not defined PY if exist %%~P set "PY=%%~P"
)

if not defined PY (
  for /f "usebackq delims=" %%P in (`py -3 -c "import sys;print(sys.executable)" 2^>nul`) do (
    if not defined PY if exist "%%P" set "PY=%%P"
  )
)

if not defined PY (
  echo.
  echo  Englishizer could not find a real Python 3 installation.
  echo  The "python" on PATH is the Microsoft Store placeholder, which cannot run it.
  echo.
  echo  Fix: install Python 3.12 from https://www.python.org/downloads/ ^(tick "Add to PATH"^)
  echo  or write the full path of python.exe into:
  echo      "%CFG_DIR%\python.txt"
  echo.
  pause
  exit /b 1
)

"%PY%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if errorlevel 1 (
  echo.
  echo  The Python at "%PY%" is not usable ^(needs 3.9 or newer^).
  echo  Write the full path of a working python.exe into "%CFG_DIR%\python.txt".
  echo.
  pause
  exit /b 1
)

for %%F in ("%PY%") do set "PYW=%%~dpFpythonw.exe"
if not exist "%PYW%" set "PYW=%PY%"

rem ---- 2. dependencies: pynput + uiautomation, once -------------------------
"%PY%" -c "import pynput, uiautomation" >nul 2>nul
if errorlevel 1 (
  echo Installing two dependencies once: pynput and uiautomation...
  "%PY%" -m pip install --user "pynput>=1.7" "uiautomation>=2.0"
  if errorlevel 1 (
    echo.
    echo  Could not install them. Connect to the internet once and run the launcher again;
    echo  after that Englishizer runs fully offline and never downloads anything.
    echo.
    pause
    exit /b 1
  )
  "%PY%" -c "import pynput, uiautomation" >nul 2>nul
  if errorlevel 1 (
    echo  Dependencies installed but still not importable. Check the Python install.
    pause
    exit /b 1
  )
)

rem ---- 3. run ---------------------------------------------------------------
pushd "%APP_DIR%"
if defined DEBUG (
  "%PY%" -m englishizer_shell --debug
  popd
  exit /b %errorlevel%
)
start "" "%PYW%" -m englishizer_shell
popd
exit /b 0

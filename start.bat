@echo off
rem CS2-AimAudit launcher (Windows): keeps everything inside this folder,
rem creates the venv, installs packages, downloads the radar images once,
rem builds the web client and starts the app in the browser.
setlocal
cd /d "%~dp0"

rem ---- Portable mode: nothing may be written outside this folder.
rem Python, pip and npm would put files into %TEMP%, %USERPROFILE% and
rem %LOCALAPPDATA%; they are pointed into data\ instead, so deleting this
rem folder is a complete uninstall (only the Python installation itself and
rem your browser's own data stay on the machine). setlocal above keeps these
rem variables private to this window.
set "AIMAUDIT_DATA_DIR=%~dp0data"
for %%D in ("tmp" "home" "cache\pip" "cache\pycache") do if not exist "%AIMAUDIT_DATA_DIR%\%%~D" mkdir "%AIMAUDIT_DATA_DIR%\%%~D"
set "TEMP=%AIMAUDIT_DATA_DIR%\tmp"
set "TMP=%AIMAUDIT_DATA_DIR%\tmp"
set "USERPROFILE=%AIMAUDIT_DATA_DIR%\home"
set "HOME=%AIMAUDIT_DATA_DIR%\home"
set "PIP_CACHE_DIR=%AIMAUDIT_DATA_DIR%\cache\pip"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "PYTHONPYCACHEPREFIX=%AIMAUDIT_DATA_DIR%\cache\pycache"
set "npm_config_cache=%AIMAUDIT_DATA_DIR%\cache\npm"
set "npm_config_update_notifier=false"

echo [1/5] Checking Python 3.13 (the version this project is tested with)...
rem The Python pin (3, 13) / py -3.13 must match ci.yml, README and requirements.txt
rem (tests/test_static.py compares it with ci.yml).
set "PY="
python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 13) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if not defined PY (
    py -3.13 -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 13) else 1)" >nul 2>nul
    if not errorlevel 1 set "PY=py -3.13"
)
if not defined PY goto :no_node
echo.
echo   The web client is not built and Node.js was not found.
echo   Install Node.js 24 LTS from https://nodejs.org/ or run this in a
echo   terminal:  winget install OpenJS.NodeJS.LTS
echo   then start start.bat again.
echo.
pause
exit /b 1

:no_python

rem A .venv left by an older AimAudit may run another Python (not 3.13)
rem or be broken: recreate it with the current Python instead of dying in pip.
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 13) else 1)" >nul 2>nul
    if errorlevel 1 (
        echo   .venv is broken or runs an older Python; recreating it ...
        rmdir /s /q .venv
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo   Creating a virtual environment .venv ...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo.
        echo   Could not create the virtual environment.
        echo   Is Python installed correctly?
        echo.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

echo [2/5] Installing packages, first run takes 1-3 minutes ...
python -m pip install --quiet -r requirements.txt
if errorlevel 1 (
    echo.
    echo   Package installation failed. Check your internet
    echo   connection and run start.bat again.
    echo.
    pause
    exit /b 1
)

rem The Map page draws on the real radars, and the tables / the 2D replay
rem show the weapon and status silhouettes of the CS2 kill feed. Both are
rem Valve's art and never committed here: they are downloaded once into
rem data\radars and data\icons and never again; without internet the app
rem still works (a plain grid, weapon names as text) and this step retries
rem tomorrow. To skip a download for good: set AIMAUDIT_NO_RADARS=1 /
rem AIMAUDIT_NO_ICONS=1 (the Windows setx command makes them permanent).
echo [3/5] Checking the radar images and the weapon icons ...
if not defined AIMAUDIT_NO_RADARS python tools\fetch_radars.py --if-missing
if not defined AIMAUDIT_NO_ICONS python tools\fetch_icons.py --if-missing

rem The interface is a React app in web\: it is built here when Node.js is
rem installed (every start, so a git pull is picked up; it takes a few
rem seconds). A release folder ships web\dist prebuilt and needs no Node.js.
echo [4/5] Building the web client ...
where npm >nul 2>nul
if not errorlevel 1 (
    if not exist "web\node_modules" call npm ci --prefix web --no-audit --no-fund --loglevel=error
    call npm run build --prefix web --silent
    if errorlevel 1 (
        echo.
        echo   The web client build failed, see the messages above.
        echo.
        pause
        exit /b 1
    )
)
if not exist "web\dist\index.html" goto :no_node

echo [5/5] Starting CS2-AimAudit, a browser tab will open ...
echo   Close this window to stop the app.
python -m server --open

echo.
echo CS2-AimAudit stopped.
pause
exit /b 0

:no_node
echo.
echo   The web client is not built and Node.js was not found.
echo   Install Node.js 24 LTS from https://nodejs.org/ or run this in a
echo   terminal:  winget install OpenJS.NodeJS.LTS
echo   then start start.bat again.
echo.
pause
exit /b 1

:no_python
echo.
echo   Python 3.13 was not found. The pinned packages in requirements.txt
echo   are tested on 3.13 only, other versions are not supported.
echo   Install it from https://www.python.org/downloads/ and check
echo   "Add python.exe to PATH" during installation, or run this in a
echo   terminal:  winget install Python.Python.3.13
echo   then start start.bat again.
echo   If Windows opens the Microsoft Store instead, turn off the python.exe
echo   alias: Settings, Apps, Advanced app settings, App execution aliases.
echo.
pause
exit /b 1

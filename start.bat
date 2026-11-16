@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "PORT=%~1"
if "%PORT%"=="" set "PORT=8080"

echo ============================================
echo   RPA Portal - Backend Startup
echo ============================================
echo.

REM ---------------------------------------------------------------- port check
set "PORT_IN_USE="
for /f "tokens=*" %%L in ('netstat -ano ^| findstr ":%PORT%" ^| findstr "LISTENING"') do set "PORT_IN_USE=1"
if defined PORT_IN_USE (
    echo [INFO] Port %PORT% is already in use.
    if /I not "%NO_BROWSER%"=="1" (
        echo [INFO] Opening http://127.0.0.1:%PORT%
        start "" "http://127.0.0.1:%PORT%"
    ) else (
        echo [INFO] Browser auto-open is disabled.
    )
    echo.
    pause
    exit /b 0
)

REM ---------------------------------------------------------------- .env check
if not exist "backend\.env" (
    if exist "backend\.env.example" (
        echo [SETUP] Creating backend\.env from backend\.env.example ...
        copy /y "backend\.env.example" "backend\.env" >nul
    )
)

REM ---------------------------------------------------------------- Python check
set "PY_CMD=python"
where python >nul 2>nul
if errorlevel 1 (
    where py >nul 2>nul
    if errorlevel 1 goto :no_python
    set "PY_CMD=py -3"
)

if not exist ".venv\Scripts\python.exe" (
    echo [SETUP] Python virtual environment not found. Creating .venv ...
    %PY_CMD% -m venv .venv
    if errorlevel 1 goto :setup_failed
)

".venv\Scripts\python.exe" -c "import fastapi, sqlalchemy, httpx, bleach, PIL" >nul 2>nul
if errorlevel 1 (
    echo [SETUP] Installing backend dependencies ...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    if errorlevel 1 goto :setup_failed
    ".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
    if errorlevel 1 goto :setup_failed
)

REM ---------------------------------------------------------------- frontend check
if not exist "frontend\dist\index.html" (
    where npm.cmd >nul 2>nul
    if errorlevel 1 (
        echo [WARN] frontend\dist not found and npm.cmd is not available.
        echo [WARN] The API will start, but the web UI will not be available.
        echo [WARN] Install Node.js, then run: scripts\build.bat
    ) else (
        echo [SETUP] Frontend build not found. Building web UI ...
        pushd frontend
        call npm.cmd install
        if errorlevel 1 goto :build_failed
        call npm.cmd run build
        if errorlevel 1 goto :build_failed
        popd
    )
)

REM ---------------------------------------------------------------- start
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

echo.
echo [OK] Starting RPA Portal ...
echo      Local:  http://127.0.0.1:%PORT%
echo      LAN:    http://YOUR-LAN-IP:%PORT%
echo      Press Ctrl+C to stop.
echo.

if /I not "%NO_BROWSER%"=="1" (
    start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:%PORT%'"
)

cd /d "%~dp0backend"
"%~dp0.venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port %PORT%
set "EXIT_CODE=%ERRORLEVEL%"

echo.
echo [INFO] Backend stopped with exit code %EXIT_CODE%.
pause
exit /b %EXIT_CODE%

REM ---------------------------------------------------------------- errors
:build_failed
popd
echo.
echo [ERROR] Frontend build failed. Please check Node.js/npm output above.
pause
exit /b 1

:no_python
echo.
echo [ERROR] Python was not found on PATH.
echo [ERROR] Install Python 3.12+ and enable "Add Python to PATH", then retry.
pause
exit /b 1

:setup_failed
echo.
echo [ERROR] Backend dependency setup failed. Check the output above.
pause
exit /b 1

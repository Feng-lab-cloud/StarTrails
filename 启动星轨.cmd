@echo off
setlocal EnableExtensions
rem Starrail launcher: fixed working directory, pass-through args, visible errors.
rem Usage: this launcher [--no-browser] [--port 8765] [--data-dir D:\my-data]
cd /d "%~dp0"
if not exist "%~dp0start.py" (
  echo [ERROR] start.py was not found next to this launcher: %~dp0start.py
  echo         Keep this launcher in the Starrail project root.
  pause
  exit /b 1
)
if not exist "%~dp0frontend\dist\index.html" (
  echo [ERROR] Frontend build not found: %~dp0frontend\dist\index.html
  echo         Run: cd frontend, npm install, npm run build. Then try again.
  pause
  exit /b 1
)
where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python was not found on PATH.
  echo         Install Python 3.11+ and enable "Add python.exe to PATH", then try again.
  pause
  exit /b 1
)
set "PYTHONUTF8=1"
python "%~dp0start.py" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo [ERROR] Starrail exited with code %RC%. See the error above.
  echo         Press any key to close this window...
  pause >nul
)
endlocal & exit /b %RC%

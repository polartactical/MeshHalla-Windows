@echo off
setlocal
cd /d "%~dp0"
set "VENV_PY=.venv\Scripts\python.exe"
if not exist "%VENV_PY%" goto repair
"%VENV_PY%" -m meshhalla.preflight
if errorlevel 1 goto repair
"%VENV_PY%" -m meshhalla.app
set "APP_EXIT=%errorlevel%"
if not "%APP_EXIT%"=="0" pause
exit /b %APP_EXIT%

:repair
echo MeshHalla cannot start using the local Python environment.
echo Run setup-windows.bat from this project folder to create or repair it.
pause
exit /b 1

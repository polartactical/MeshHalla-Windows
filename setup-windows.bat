@echo off
setlocal
cd /d "%~dp0"
echo MeshHalla Windows - source setup
where cmake >nul 2>nul || (echo Install CMake 3.22 or newer and add it to PATH. & exit /b 1)
where ctest >nul 2>nul || (echo CTest is missing. Repair your CMake installation. & exit /b 1)

rem Reuse an existing local environment; do not silently replace it.
if exist ".venv\Scripts\python.exe" goto check_environment
if exist ".venv" (
    echo The existing .venv is incomplete. Rename it, then run this script again.
    exit /b 1
)

rem Prefer the Python already on PATH, then try supported launcher versions.
set "PYTHON_CMD="
python -m meshhalla.preflight --interpreter-only >nul 2>nul && set "PYTHON_CMD=python"
if not defined PYTHON_CMD (
    py -3.14 -m meshhalla.preflight --interpreter-only >nul 2>nul && set "PYTHON_CMD=py -3.14"
)
if not defined PYTHON_CMD (
    py -3.13 -m meshhalla.preflight --interpreter-only >nul 2>nul && set "PYTHON_CMD=py -3.13"
)
if not defined PYTHON_CMD (
    py -3.12 -m meshhalla.preflight --interpreter-only >nul 2>nul && set "PYTHON_CMD=py -3.12"
)
if not defined PYTHON_CMD (
    echo No compatible Python found. Install CPython 3.12, 3.13 or 3.14 x64 with Tcl/Tk and pip.
    echo Put python on PATH or install the py launcher, then retry.
    exit /b 1
)

echo Creating local environment using %PYTHON_CMD%...
%PYTHON_CMD% -m venv .venv || exit /b 1

:check_environment
set "VENV_PY=.venv\Scripts\python.exe"
"%VENV_PY%" -m meshhalla.preflight --interpreter-only
if errorlevel 1 (
    echo The local environment is incompatible or broken. Rename .venv and rerun setup.
    exit /b 1
)
"%VENV_PY%" -m pip install -r requirements.txt || exit /b 1
"%VENV_PY%" -m meshhalla.preflight --dependencies-only || exit /b 1
cmake -S . -B build -A x64 || exit /b 1
cmake --build build --config Release || exit /b 1
ctest --test-dir build -C Release --output-on-failure || exit /b 1
"%VENV_PY%" -m meshhalla.preflight || exit /b 1
"%VENV_PY%" -m unittest discover -s tests -v || exit /b 1
echo.
echo Setup complete. Run start-windows.bat.
exit /b 0

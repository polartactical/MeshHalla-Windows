@echo off
setlocal
cd /d "%~dp0"
echo MeshHalla Windows - source setup
where py >nul 2>nul || (echo Install Python 3.12 x64, including Tcl/Tk and the py launcher. & exit /b 1)
where cmake >nul 2>nul || (echo Install CMake 3.22 or newer and add it to PATH. & exit /b 1)
py -3.12 -c "import struct, tkinter; assert struct.calcsize('P') == 8" || exit /b 1
if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv || exit /b 1
.venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
cmake -S . -B build -A x64 || exit /b 1
cmake --build build --config Release || exit /b 1
ctest --test-dir build -C Release --output-on-failure || exit /b 1
.venv\Scripts\python.exe -m unittest discover -s tests -v || exit /b 1
echo.
echo Setup complete. Run start-windows.bat.
exit /b 0

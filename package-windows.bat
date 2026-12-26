@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run setup-windows.bat first.
    exit /b 1
)
.venv\Scripts\python.exe -m meshhalla.preflight || exit /b 1
if not exist "build\Release\meshhalla_core.dll" (
    echo Run setup-windows.bat first.
    exit /b 1
)
.venv\Scripts\python.exe -m pip install "pyinstaller>=6,<7" || exit /b 1
.venv\Scripts\python.exe -c "from meshhalla.branding import write_icon; write_icon('build/meshhalla.ico')" || exit /b 1
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed --name MeshHalla --icon "build\meshhalla.ico" ^
 --add-binary "build\Release\meshhalla_core.dll;." ^
 --add-data "LICENSE;." --add-data "UPSTREAM_NOTICES.md;." --add-data "CREDITS-UPSTREAM.md;." ^
 --collect-submodules bleak --collect-submodules pmtiles ^
 run.py || exit /b 1
echo Output: dist\MeshHalla\MeshHalla.exe
echo Keep the whole dist\MeshHalla directory together. Test on Windows before distributing.

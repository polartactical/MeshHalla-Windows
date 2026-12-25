# Contributor validation
- GNU 14.2.0, Linux x64, C++20: CMake 3.31.10 configure, build, and CTest passed.
- Upstream native fake-radio suite: 60 assertions passed (RADIO TESTS OK).
- Desktop Python suite: 11 tests passed using the CMake-built shared library and pmtiles 3.8.1.
- Python source compilation succeeded.
- PMTiles integration generated a tiny synthetic raster archive with the same Writer API as Map Creator, and read it through the desktop pack reader.
- No Windows machine, working GUI display, physical BLE adapters, Windows MSVC toolchain or radio were available to validate the Stage 1 Windows runtime. The Windows setup script, GUI appearance, physical-radio functionality, PyInstaller package and actual Map Creator regional archives are not owner-validated.

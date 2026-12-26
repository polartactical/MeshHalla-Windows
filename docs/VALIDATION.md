# Contributor validation
- GNU 14.2.0, Linux x64, C++20: CMake 3.31.10 configure, build, and CTest passed.
- Upstream native fake-radio suite: 60 assertions passed (RADIO TESTS OK).
- Desktop Python suite: 11 tests passed using the CMake-built shared library and pmtiles 3.8.1.
- Python source compilation succeeded.
- PMTiles integration generated a tiny synthetic raster archive with the same Writer API as Map Creator, and read it through the desktop pack reader.
- No Windows machine, working GUI display, physical BLE adapters, Windows MSVC toolchain or radio were available to validate the Stage 1 Windows runtime. The Windows setup script, GUI appearance, physical-radio functionality, PyInstaller package and actual Map Creator regional archives were not owner-validated at the time of that initial contributor test.


## Owner feedback — 0.1.0 preview (2026-12-26)
- Initial startup could not import Bleak from the interpreter running the GUI. The owner reported
  CPython 3.14 with all requirements installed globally and no project-local .venv.
- A subsequent screenshot showed a connected real radio, reported battery, three known/located nodes,
  BLE-subscription status and a rendered regional offline raster PMTiles map.
- The screenshot confirms those observations only; live packet reception, bidirectional messaging,
  complete radio lifecycle testing and packaged EXE acceptance remain to be tested.

## 0.1.1 preview setup patch
- Setup detects an existing supported local environment or selects Windows x64 CPython 3.12 through
  3.14. Preflight checks the actual interpreter, all runtime imports (including WinRT) and native DLL.
- GNU C++20 native recompilation and all 60 fake-radio assertions passed. All 17 Python tests passed,
  including the original PMTiles integration test and six new environment-check tests with mocked
  Windows imports. Python source compilation passed.
- A Windows CI matrix is configured for 3.12 and 3.14; actual Windows execution remains pending.

## 0.1.2 preview branding and checkbuttons
- The sidebar mark and runtime window icons are drawn from the Android MH emblem geometry and
  palette. Packaging generates a multi-resolution ICO from that same renderer.
- The dark checkbox indicator has separate selected, unselected, alternate and disabled images;
  the existing ttk focus/label layout and variable/command bindings are retained.
- Linux C++20 recompilation and 60 native fake-radio assertions passed. Python suite: 22 passed,
  one display-dependent Tk check skipped (23 total); Python source compilation passed.
- Actual Windows visual rendering at 100% and 150% DPI, checkbox mouse/keyboard behavior and
  the packaged Explorer icon remain owner acceptance items.

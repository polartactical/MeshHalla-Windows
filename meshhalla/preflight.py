"""Offline Windows environment checks shared by the setup, launch and packaging scripts."""
import argparse
import importlib
import platform
import sys
import sysconfig
from pathlib import Path

from .core import Core, library_path

SUPPORTED_MIN = (3, 12)
SUPPORTED_MAX = (3, 14)
RUNTIME_MODULES = (
    "bleak",
    "bleak.backends.winrt.client",
    "bleak.backends.winrt.scanner",
    "PIL.Image",
    "PIL.ImageTk",
    "pmtiles.reader",
)


def interpreter_problem(version, platform_tag, implementation):
    minor = tuple(version[:2])
    if implementation != "CPython" or not SUPPORTED_MIN <= minor <= SUPPORTED_MAX:
        return "Use CPython 3.12, 3.13 or 3.14."
    if platform_tag.lower() != "win-amd64":
        return "Use the Windows x64 (AMD64) Python build, matching the companion DLL."
    return None


def import_problems(modules, importer=importlib.import_module):
    problems = []
    for name in modules:
        try:
            importer(name)
        except Exception as exc:
            problems.append(f"{name}: {type(exc).__name__}: {exc}")
    return problems


def check_native(factory=Core):
    try:
        core = factory("0" * 64)
        core.close()
    except Exception as exc:
        return f"Native companion DLL: {type(exc).__name__}: {exc}"
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--interpreter-only", action="store_true",
                       help="Check the Windows Python build and standard library before creating a venv.")
    phase.add_argument("--dependencies-only", action="store_true",
                       help="Also check runtime imports, but do not require a compiled DLL yet.")
    args = parser.parse_args(argv)

    print(f"Python: {sys.version.split()[0]} ({sysconfig.get_platform()})")
    print(f"Interpreter: {sys.executable}")
    problem = interpreter_problem(sys.version_info, sysconfig.get_platform(),
                                  platform.python_implementation())
    if problem:
        print(problem, file=sys.stderr)
        return 1

    problems = import_problems(("tkinter", "venv", "ctypes", "sqlite3"))
    if problems:
        print("Python standard-library components unavailable:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("Repair Python (include Tcl/Tk and pip).", file=sys.stderr)
        return 1
    if args.interpreter_only:
        return 0

    problems = import_problems(RUNTIME_MODULES)
    if problems:
        print("Runtime dependency check failed:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print(f'Repair with: "{sys.executable}" -m pip install -r requirements.txt',
              file=sys.stderr)
        return 1
    print("BLE, WinRT, Pillow and PMTiles imports OK.")
    if args.dependencies_only:
        return 0

    problem = check_native()
    if problem:
        print(problem, file=sys.stderr)
        print("Run setup-windows.bat to rebuild the x64 companion DLL.",
              file=sys.stderr)
        return 1
    print(f"Native companion loaded: {Path(library_path()).name}")
    print("MeshHalla preflight OK. No Bluetooth connection was attempted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

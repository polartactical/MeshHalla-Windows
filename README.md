# MeshHalla Windows
**0.1.2-preview — source release, local Windows build required.**

A separate desktop companion for MeshCore radios, based on the portable radio engine from
[MeshHalla Android 0.5.0](https://github.com/polartactical/MeshHalla).
Offline basemaps come from the separately maintained
[MeshHalla Map Creator](https://github.com/polartactical/MeshHalla-MapCreator).

## Quick start (Windows 10/11 x64)

Install:
- CPython 3.12–3.14 x64 (include pip and Tcl/Tk; Python on PATH or the optional py launcher).
- Visual Studio 2022 or compatible Visual Studio Build Tools with **Desktop development with C++**,
  MSVC x64 compiler, and a Windows SDK.
- CMake 3.22+ on PATH.

Extract the project to a local folder (not inside the Android repository).
Run `setup-windows.bat` from Command Prompt or PowerShell. It first checks and reuses an existing
compatible `.venv`, or prefers the compatible `python` already on PATH and falls back to the
`py` launcher (3.14, 3.13, then 3.12). It creates a private Python environment, installs
Bleak/Pillow/PMTiles, checks their imports (including Windows WinRT), builds the native DLL,
and runs native and Python tests. It does not install Python or change your global Python installation.

Run `start-windows.bat`. Before launching the GUI, it checks the same environment, imports and
native DLL. No Android SDK, Java, Gradle or Android Studio is needed.

To build in a terminal instead:

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m meshhalla.preflight --dependencies-only
cmake -S . -B build -A x64
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
.venv\Scripts\python.exe -m meshhalla.preflight
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe -m meshhalla.app
```

Optional: `package-windows.bat` attempts an unsigned PyInstaller one-directory build.
Distribute the entire `dist\MeshHalla\` directory, not just its EXE. Test the bundle on a
clean Windows machine with Bluetooth first. Packaging was not exercised on the contributor host.
These scripts assume an x64 Visual Studio CMake generator and Python interpreter.
The Windows sidebar and title-bar icons use the Android MeshHalla MH mesh emblem. Packaging
generates a multi-resolution Windows .ico from the same mark; selected checkbuttons have a
high-contrast white tick on a dark background across all pages.

### Troubleshooting Python environments

If Scan BLE reports `No module named 'bleak'`, the interpreter running the GUI does not have
the necessary dependency. A successful global `pip install` does not install into a different
virtual environment or repair an existing frozen EXE. Use `setup-windows.bat`, then
`start-windows.bat`. To inspect the exact local interpreter and verify all imports and the DLL:

```bat
.venv\Scripts\python.exe -m meshhalla.preflight
```

If `.venv` is absent, run setup to create it. If it is incomplete, moved or incompatible, close
MeshHalla, rename that environment and rerun setup. This does not remove the separate local
message archive or settings. For an already-built DLL and an intentionally global Python installation,
`python -m pip install -r requirements.txt` followed by `python -m meshhalla.app` uses the same Python
interpreter; the project-local environment remains recommended. If using an EXE, rebuild the package
from a healthy environment; installing dependencies after packaging cannot modify that EXE.

## First run

1. Open **Mesh → Simulation**. This runs the real native protocol engine against an in-process
   fictional radio; there is no Bluetooth connection, network call or RF transmission. Sample
   contacts, locations, messages and received packets are synthetic.
2. Explore **Map**, **My nodes**, **Feed**, **Status** and send a test message in a demo conversation.
3. Disconnect the simulation. On Windows, turn Bluetooth on and disconnect any phone app that
   is currently using the companion radio.
4. Open **Mesh → Scan BLE**. Select the intended radio from the candidate dropdown. NUS-advertising
   radios appear first; custom names can appear without NUS advertisements.
5. Click **Connect**. Windows may prompt for the radio's existing pairing PIN. The app does not
   change the PIN, firmware or RF settings. If pairing already works, uncheck "Pair if needed"
   to try connecting without an explicit pairing operation. If pairing fails, use Windows Bluetooth
   settings to pair the device normally and retry.
6. Wait until the companion handshake completes, the radio identity is verified, and the contact/
   channel list is read. Send on an existing channel or open a unique companion contact in My nodes.

The client collects queued messages from the radio inbox. Disconnect your Android app first;
do not assume it will later retrieve messages already collected by Windows.

## Included in this preview

| Page | Functionality |
|---|---|
| Map | Live radio-reported coordinates; distinct node, repeater, room-server and sensor markers; local favorites; pan, zoom, fit; optional latest flooded advert route with unresolved segments omitted; offline raster PMTiles |
| Mesh | BLE scan, pair/connect, service verification, disconnect; direct/channel messaging, native delivery state, 150-byte UTF-8 limit; simulation |
| My nodes | Known contacts and received full-key adverts; position, role, last observed advert, search, local favorite and watched filters; watches are bookmarks, not quiet-node alarms |
| Feed | Current/last link's latest 80 receive observations, packet type, reported routing, hop count, RSSI/SNR summaries and CSV export |
| Status | Radio identity, firmware, battery and reported RF parameters; explicit one-shot direct/flood advert requests; redacted JSON diagnostics |
| Settings | Local data location, history behavior, map and protocol provenance |

### Map behavior

The initial map is a local geographic grid: it does not invent a basemap and it never uses an online tile server.
Click **Open PMTiles** and select a trusted raster PMTiles v3 archive produced by MeshHalla Map Creator.
PNG/JPEG/WebP raster packs with uncompressed tile data, uncompressed or gzip directories and metadata,
256 or 512 px tiles, and a file size up to 2 GiB are supported. One pack at a time; the app reads the
existing file locally and never modifies it. No network fallback outside coverage. If the zoom level is
outside the archive range or the tile is absent, the radio-only grid appears. Close the pack before
moving/deleting it on Windows. Vector PMTiles and MBTiles are not supported in this preview.

Contact and advert positions are reported by other radios, not independently verified. RSSI and SNR
describe the last received RF hop. Optional path lines show the latest **observed flooded advert** only;
adjacent known points are joined only when a hop hash uniquely maps to a repeater. No inferred missing
segments, RF coverage prediction, or direct-route reconstruction. Geographic distance is approximate, not
line-of-sight clearance or route length. Online mapping is a later increment.

### Messaging and local data

- Live commands use the exact portable companion engine, one link and one serialized command stream.
  GATT writes require write-with-response. A successful BLE write is not proof of mesh delivery.
- Outgoing text requires a synced radio and configured channel identity or unique full peer identity;
  missing/ambiguous targets are rejected. A 150-byte limit includes all UTF-8 bytes.
- Explicit disconnect/cancel invalidates callbacks and queued actions. No automatic reconnect,
  transmission retry, RF setting writes, or clock setting occurs. After uncertainty, reconnect manually.
- Data is stored in `%LOCALAPPDATA%\MeshHallaWindows\`. The SQLite history retains up to 20,000
  message rows and retrieves up to 500 saved rows for a verified current conversation; live transcript
  retention follows the native engine. Entries are scoped to the radio public key and full verified
  peer or salted channel identity + slot. Simulation messages are never archived. Replay across
  reconnects can produce duplicate history rows; exact cross-link replay deduplication and browsing
  all radio archives offline are deferred.
- History is **not encrypted at rest**, and the app stores local preferences/favorite/watch keys.
  Never share your data directory without review. For a full local reset, close the app and delete
  that directory. Exports omit message content, names, keys, channel names and coordinates.
- Favorites in this preview are a desktop-local overlay; a radio-reported favorite remains visible
  because this build does not change the radio contact table.
- History and the last snapshot remain readable on manual disconnect until another link starts.
  Demo snapshots are explicitly labeled.
- A normal shutdown closes the link and SQLite; unexpected termination may lose recent changes.

## Architecture

```text
Tkinter desktop UI
    |  typed action queue / snapshots
    v
Dedicated asyncio worker
    |-- WinRT BLE via Bleak (NUS TX notify / RX write)
    |-- In-process demo radio (synthetic frames)
    |-- Local SQLite archive (verified per-radio identity)
    v
ctypes C ABI -> meshhalla_core.dll
    -> original MeshHalla / MESHTop st::Companion
```

### Status and limits

This is a **first Windows preview**, not Android feature parity and not a signed installer.
It intentionally defers online vector mapping, persistent traffic analytics, radio configuration writes,
channel management, full-key contact administration, watch quiet timers, and Android archive import.
The Android and Map Creator repos are unchanged.

Contributor validation: Linux x64 C++20 shared-library compilation; upstream native fake-radio
suite (60 checks); Python unit/integration suite (11 tests including fake-radio transport lifecycle,
message acceptance, identity fencing, packet parsing, archives, and PMTiles writer/reader).
No physical radio, Windows Bluetooth adapter, MSVC build, Windows GUI rendering, installer or
signed executable was tested in the contributor environment. Run the Windows acceptance checklist before a release.

See [Windows acceptance checklist](docs/WINDOWS_ACCEPTANCE.md), [source provenance](docs/SOURCE_PROVENANCE.md),
[upstream notices](UPSTREAM_NOTICES.md), and [MIT license](LICENSE).

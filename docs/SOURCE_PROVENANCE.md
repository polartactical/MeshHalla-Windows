# Windows source provenance

- Desktop source base: [MeshHalla Android, commit 61a79f69bf8e11553375a80bf760b2c16a658203](https://github.com/polartactical/MeshHalla/commit/61a79f69bf8e11553375a80bf760b2c16a658203).
- Preserve the Android repository and Map Creator as independently versioned projects.
- The files in `native/upstream/core/` come from Android's portable C++ protocol implementation.
  All original blobs were checked against the retrieved Git tree before editing; the sole intentional
  change in that directory is a conditional MSVC compatibility mapping for `strcasecmp` and
  `strncasecmp` in companion.cpp. No byte-level protocol changes were made.
- `tests/native/` contains the unchanged Android host allocator and fake-radio regression suite.
- `native/bridge.cpp` adapts Android's JNI bridge into a platform-neutral C ABI, preserving native
  JSON snapshot structure, UTF-8 handling, identity scoping, and channel-secret hashing.
  The desktop bridge doesn't expose advanced radio/admin configuration commands, disables implicit
  clock changes and checks verified ready state before sending.
- Original upstream: [HamRadioDude/MESHTop](https://github.com/HamRadioDude/MESHTop), MIT.
  Android imported an owner-supplied source snapshot with no Git metadata. Keep upstream license
  and credit files in distributions.
- Direct dependencies: Python and Tcl/Tk, Bleak (MIT), Python PMTiles (BSD-3-Clause), Pillow
  (HPND-style license), Microsoft C++ runtime, and optional PyInstaller (GPL with bootloader exception).
  Verify actual installed dependency license notices and runtime redistribution conditions before
  packaging a public binary. The original credits mention components not compiled in this preview.
- Bleak API reference: https://bleak.readthedocs.io/en/stable/api/client.html
- WinRT threading reference: https://bleak.readthedocs.io/en/stable/backends/windows.html

Repository-ready source only. No Android application package, credentials, database, map archive
or local machine configuration is included.


## Shared product branding (0.1.2)
The desktop MH mesh emblem is rendered from the original Android
[ic_meshhalla_badge.xml](https://github.com/polartactical/MeshHalla/blob/61a79f69bf8e11553375a80bf760b2c16a658203/app/src/main/res/drawable/ic_meshhalla_badge.xml)
vector geometry and palette. The local Pillow renderer in `meshhalla/branding.py` creates the
sidebar mark, window icons and (during optional packaging) a multi-resolution Windows ICO.
No external image downloads, font glyphs, or prebuilt binary icon assets are needed.

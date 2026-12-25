# Upstream notices and licence integration

This Android project imports the portable MeshCore companion protocol implementation from the user-supplied MESHTop source snapshot. The imported project code is covered by the upstream MIT licence; retain `LICENSE` and `CREDITS-UPSTREAM.md` with source and binary distributions.

Imported upstream files are under `app/src/main/cpp/upstream/core/`. No LVGL, ESP32 firmware, Noto Color Emoji bitmap/font artwork, or CoreScope source code is compiled into this Android app. The upstream credits inventory is retained for attribution and future asset review.

Upstream repository: https://github.com/HamRadioDude/MESHTop
Source snapshot: user-provided `MESHTop-main.zip`; the archive contains no Git metadata, so its commit SHA is unknown.

## Windows preview

The imported companion files are relocated to `native/upstream/core/` and the JNI bridge is adapted
to C ABI in `native/bridge.cpp`. The original copyright and MIT license remain with this source.
The desktop preview does not compile Android, LVGL, embedded firmware or CoreScope.
See `docs/SOURCE_PROVENANCE.md` for the exact Android source commit and modifications.

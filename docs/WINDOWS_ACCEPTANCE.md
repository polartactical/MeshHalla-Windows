# MeshHalla Windows 0.1.2-preview — owner acceptance

Use Windows 10/11 x64. Test on a non-critical radio and use the radio's existing permitted configuration.
Do not change RF settings or use production emergency communications for initial tests.

## Build and desktop

- [ ] Run setup-windows.bat on the installed Windows x64 Python (including 3.14); verify a new
  .venv is created, the preflight succeeds, CMake chooses MSVC x64, and all tests pass.
- [ ] Rerun setup and confirm the compatible local environment is reused rather than replaced.
- [ ] Run start-windows.bat. Confirm the preflight prints the actual interpreter and checks Bleak,
  WinRT, Pillow, PMTiles and native DLL loading before opening the UI.
- [ ] Start at 100% and 150% display scaling. Verify all six pages at 1330×820 and 960×660.
- [ ] Confirm the sidebar and Windows title bar show the same MH/mesh mark as Android. If packaging,
  verify the executable icon in Explorer as well.
- [ ] Toggle each map role filter, Favorites, last flooded advert path, and Mesh's Pair if needed.
  Check that an enabled selected box shows a white check mark, that deselection removes the mark,
  and that keyboard Space and mouse activation still toggle the underlying setting. Check both
  display scaling settings.
- [ ] Run Simulation; check clear simulation marking and no radio connected. Confirm five sample peer contacts;
  located count includes own radio. Inspect repeater/room/node categories, favorite/watch filters, map selection.
- [ ] Open a simulated direct or channel chat, send multilingual text, test 150 valid UTF-8 bytes and 151 rejected.
  Verify status changes, demo receive feed, CSV/JSON exports, simulated direct and flood advert actions.
- [ ] Load a small actual raster pack created with MeshHalla Map Creator. Verify geographic marker alignment,
  pan/zoom, attribution, blank outside coverage and return to the radio-only grid.
- [ ] Confirm a corrupt/vector pack produces a readable error without losing access to the map.
- [ ] Close and reopen the UI; verify preferences, but no demo message history.

## Hardware validation (in progress)

Suggested bench: IS-DGS-XIAO and IS-DGS on compatible MeshCore firmware, with the Android companion
disconnected. Use the radios' existing authorized, matching frequency and channel configuration.

- [ ] Scan; select the correct device even if using a custom name. Complete pairing if needed.
- [ ] Confirm NUS service, handshake, radio name, contacts, channels, battery and RF settings on Status.
- [ ] Transmit a disposable direct message both ways. Check received text and direct receipt status.
- [ ] Transmit a disposable channel message both ways. "Radio accepted" is not remote delivery.
- [ ] Send a direct and flood advert explicitly, check the request result and feed observations.
- [ ] Receive a known coordinate advert and confirm the marker is geographically placed without requiring
  a direct route or a resolved repeater hop. A contact without GPS remains in My nodes.
- [ ] Disconnect and reconnect; switch radio. Verify no stale send target, no automatic resend, and
  histories scoped to each verified identity. Turn radio power off during idle and a disposable send.
- [ ] Cancel scanning and connecting; turn Bluetooth off/on; ensure re-scan/reconnect works explicitly.
- [ ] Export CSV and JSON; check that identifiers, coordinates, private channel keys and chat text are absent.
- [ ] Open radio-only map with Wi-Fi off and Bluetooth on; open a local PMTiles pack and check it still works.
- [ ] Exit during a live link and confirm the OS/radio disconnects promptly.
- [ ] Optional package-windows.bat: test the complete dist/MeshHalla directory on a clean x64 system
  with no Python/compiler installed, review actual bundled licenses, and sign before wider distribution.

If you hit a build error, provide the CMake/MSVC error text. If radio sync fails, share the redacted
diagnostics plus connection-stage text, firmware version and whether Windows pairing succeeded.
Never share private channel keys or the full history database.

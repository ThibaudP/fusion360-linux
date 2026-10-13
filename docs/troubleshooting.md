# Troubleshooting

Known issues and their fixes when running Autodesk Fusion 360 on Linux through Proton.

---

## "You need Microsoft WebView2 component"

**Root cause:** The WebView2 runtime is not installed in the Proton prefix.

**Fix:** Run `./setup-fusion.sh` which downloads and installs the WebView2 bootstrapper automatically through Proton. Or download [Evergreen Bootstrapper](https://go.microsoft.com/fwlink/p/?LinkId=2124703) and run it manually:
```
STEAM_COMPAT_DATA_PATH="$HOME/.fusion360-proton2" \
STEAM_COMPAT_CLIENT_INSTALL_PATH="$HOME/.local/share/Steam" \
~/.local/share/Steam/compatibilitytools.d/GE-Proton*/proton run \
  /path/to/MicrosoftEdgeWebview2Setup.exe /silent /install
```

---

## Sign-in opens `file:///.../authorize` in Firefox instead of the real Autodesk login page

**Root cause:** KDE Plasma's `kde-open` falls back to `kioexec` which downloads the URL content as a local file rather than opening the actual URL.

**Fix:** The listener reads the system default browser for every request and launches its desktop entry through GIO. Run `./install.sh --bridge-only` to update the bridge.

---

## Sign-in waits and KDE asks which application should open the callback

The browser must return an `adsk:` or `adskidmgr:` link to the Linux callback handler. An older installer placed its desktop entry in a subdirectory and quoted its executable. Some versions of `xdg-utils` fail to resolve that combination and fall back to an unrelated handler, even when GIO reports the correct association.

Run `./install.sh --bridge-only`. The updated installer creates `fusion360-callback-handler.desktop` directly in the user applications directory, registers both schemes, refreshes the desktop cache, and checks that GIO and `xdg-mime` agree. It removes its obsolete subdirectory entry and preserves unrelated applications.

Cancel any application chooser already open, then start a fresh login and use the browser's “Open Fusion” link. A successful association only verifies routing: if Autodesk still waits after the callback arrives, inspect the callback delivery and Identity Services logs.

---

## "Intel Vulkan ICD flag is enabled, but one of the Intel ICD files was not found"

**Root cause:** The launcher checks for Fedora-style ICD filenames (`intel_icd.x86_64.json`, `intel_icd.i686.json`) but Ubuntu and other distros use `intel_icd.json`.

**Fix:** Our patched `launcher-functions.sh` checks both naming conventions. Use the version from this repository.

---

## Browser listener logs Wayland errors or fails silently

**Root cause:** The `env -i` call in the listener stripped `WAYLAND_DISPLAY` and other KDE session variables, causing the browser and protocol handler to fail.

**Fix:** Our patched listener passes `WAYLAND_DISPLAY`, `KDE_SESSION_VERSION=6`, and `DBUS_SESSION_BUS_ADDRESS` through the environment.

---

## Fusion crashes with status 1 on restart

**Root cause:** A wineserver lock from a prior Fusion process that was killed or exited uncleanly.

**Fix:** Run `make kill` or `pkill -f wineserver` before restarting. The `launch-fusion.sh` script includes the nuclear kill script for cleanup.

---

## "Compiling shaders" at startup

**Root cause:** DXVK is compiling DirectX shaders to Vulkan SPIR-V on first run.

**Fix:** This is normal. Shaders are cached to disk in `~/.fusion360-proton2/pfx/drive_c/users/steamuser/AppData/Local/nvidia/DXVK/`. Subsequent launches are faster.

---

## Sign-in click does nothing, no browser opens

**Root cause:** `xdg-open` blocks the browser listener's main loop until Firefox exits. If Firefox is called synchronously, the listener never returns to process further requests.

**Fix:** Our patched listener launches the browser with `&` + `disown` so the listener continues running.

---

## Fusion installer never finishes / shows "Finish" button

**Root cause:** The webdeploy installer downloads packages and shows a "Finish" button in the installer GUI. Some users expect it to auto-close.

**Fix:** Click "Finish" in the installer GUI window. It appears as "Autodesk Application Installer" in the taskbar.

---

## `kfmclient: not found` error from xdg-open

**Root cause:** KDE Plasma 6 replaced `kfmclient` with `kioclient5`. `xdg-open` falls back to `kfmclient` when `KDE_SESSION_VERSION` is unset.

**Fix:** Our patched listener passes `KDE_SESSION_VERSION=6` in the environment.

---

## Sign-in opens the wrong browser

Older installs saved a browser executable in a `CHROME` setting. The current bridge queries the desktop's default browser for every link, so changing your system default takes effect immediately.

Close Fusion and run `./install.sh --repair` to update an older installation and remove the obsolete setting.

---

## "Failed to register WineBrowser" warning

**Root cause:** The Wine registry key for the browser bridge already exists or Proton is not fully initialized.

**Fix:** This warning is non-fatal. If sign-in works, ignore it. If not, delete the Proton prefix and re-run Phase 2.

---

## `wine: Call ... to unimplemented function icuuc.dll.??0Locale@icu_77@@QEAA@XZ, aborting`

**Root cause:** Fusion bundles real ICU 77 DLLs next to `Fusion360.exe`, but
`NODEJS/node.exe` (the Autodesk Assistant / FremontJs runtime) and the embedded
WebView2 resolve `icuuc.dll` to Wine's 32 KB stub, which has no `icu_77`
symbols.  The process aborts; `node.exe` dies silently at startup and the
WebView2 renderer crash later shows up as a hang → native crash in the Neutron
core (`nsplatform10` / `cer` stack on the main thread).

**Fix:** See "ICU 77 Native DLL Override" in the README — copy the real
`icuuc.dll` / `third_party_icu_icui18n.dll` from the Fusion production
directory into the prefix `system32/`, and keep `FUSION_FIX_ICU77=1` (default)
so the launcher forces `icuuc,icuin,icudt=n,b`.

---

## Fusion freezes ~1 min after launch, then UI appears after ~50 min (assistant)

**Root cause:** The saved window layout
(`.../Neutron Platform/Options/<user-hash>/NULastDisplayedLayout.xml`) contains
the Autodesk Assistant dock panels (`AAPalette`/`AAHostWindow` and
`ChatPalette`/`ChatSupport`).  Fusion recreates them at startup and the
embedded assistant host blocks the UI thread until it times out (~50 min) —
the log goes silent after `[ADP] PanelCreateAssistant` while LaunchDarkly
stream retries fail.

**Fix:** Strip the two assistant `<Area>` blocks from
`NULastDisplayedLayout.xml` (it is UTF-16 LE — convert to UTF-8, edit, convert
back, or regenerate by deleting the file).  Back the file up first.  Fusion
still logs `PanelCreateAssistant` but no longer hangs on it.

---

## `fusion-toolwindow-fixer.exe` processes accumulate (hundreds), then Fusion hangs

**Root cause:** `start_toolwindow_fixer()` spawns two Wine instances per call
but only records one PID; the health monitor (`daemon_health_check`, every 30 s)
restarts the daemon whenever the pidfile PID is dead, and each stale
`launch-fusion.sh` instance runs its own monitor.  Multiple launches or a
dying fixer turns into a respawn loop — hundreds of Wine processes, CPU
saturation, then Hang Detection → crash.

**Fix (workaround):** Set `FUSION_ENABLE_TOOLWINDOW_FIXER=0` in
`~/.config/fusion360-linux/config` to disable the z-order daemon.  The
"always on top" panel bug returns, but no process leak.  Also ensure only one
`launch-fusion.sh` is running before launching.

---

## Assistant scripts fail: `RuntimeError: 2 : InternalValidationError` on `SketchLines.addByTwoPoints`

**Root cause:** The script used the **legacy, undocumented Point2D overload**.
`SketchLines.addByTwoPoints(start, end)` (see the docstring in the bundled
`adsk/fusion.py`) documents **SketchPoint or Point3D** as the only input
types.  The Point2D form comes from old tutorials; the C++ binding still
*attempts* the Point2D → AcGePoint3D coercion, and that conversion path is
broken, so it fails on the first call with

```
RuntimeError: 2 : InternalValidationError :
Xl::Fusion::SketchCurves::getAcGePoint3D(startPoint, acStartPoint, &pStartPoint)
```

This is not a regression of the documented API — the **Point3D** (and
`SketchPoint`) inputs work fine.  (The error type is misleading: an
unsupported type should raise `TypeError`, not an internal validation
error — minor API hygiene issue.)

**Fix (workaround):** Use the documented input types.  Convert `Point2D` →
`Point3D` before calling `addByTwoPoints`:

```python
def p2d(x, y):
    return adsk.core.Point3D.create(x, y, 0.0)

lines.addByTwoPoints(p2d(0.0, 0.0), p2d(2.54, 0.0))
```

The unhandled script error can also destabilize the MCP/scripting thread
(crash stack `nsmcp10`/`nafusion10`/`v8`) — see the ICU 77 entry above; keep
`FUSION_FIX_ICU77=1` so the script-execution helpers don't abort on top of
the API error.

---

## Intermittent stutter while orbiting or zooming

Check Help > Support and Diagnostics > Graphics Diagnostic to confirm that Fusion uses the hardware GPU. Try Fusion's Performance graphics preset to reduce viewport effects.

Older launchers used comma-separated `DXVK_CONFIG` options and `1` for a boolean. DXVK expects semicolon-separated options and named boolean values, so those settings were not applied correctly. The updated launcher fixes both and removes the unsupported `dxgi.numBackBuffers` option. Close Fusion and run `./install.sh --repair` to update; the graphics environment takes effect on the next launch.

Shader compilation can also cause intermittent stutter, especially when new shaders are first used. For a diagnostic launch, `DXVK_HUD=compiler,frametimes launch-fusion` displays compiler activity and frame timing. This distinguishes compilation from persistent rendering load; it does not guarantee that all stutter disappears after warm-up.

See the [DXVK configuration and shader compilation documentation](https://github.com/doitsujin/dxvk#configuration) and [Autodesk's performance guidance](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/How-to-optimize-settings-in-Fusion-360-for-performance.html).

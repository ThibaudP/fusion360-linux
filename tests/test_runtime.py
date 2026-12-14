"""Offline regressions for graphics selection and launcher process cleanup."""

from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="fusion-runtime-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def run_bash(self, script):
        setup = '''
set -euo pipefail
XDG_DATA_HOME="$1/data"; XDG_CONFIG_HOME="$1/config"
XDG_CACHE_HOME="$1/cache"; XDG_BIN_HOME="$1/bin"
FUSION_TEMP_DIR="$1/temp"
source "$2/src/runtime/launcher-functions.sh"
FUSION_PID_DIR="$1/pids"
'''
        return subprocess.run(
            ["bash", "-c", setup + script, "test", str(self.root), str(REPO)],
            capture_output=True, text=True, timeout=15,
        )

    def test_legacy_intel_flag_does_not_hide_non_intel_gpu(self):
        result = self.run_bash('''
has_intel_gpu() { return 1; }
FUSION_USE_INTEL_VK_ICD=1
unset VK_ICD_FILENAMES
apply_launch_environment
[[ -z "${VK_ICD_FILENAMES:-}" ]]
[[ "$WINEDLLOVERRIDES" == 'bcp47langs=;winhttp=b;icuuc,icuin,icudt=n,b' ]]
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_dxvk_options_are_individually_parseable_on_single_core(self):
        result = self.run_bash('''
nproc() { echo 1; }
apply_launch_environment
printf '%s' "$DXVK_CONFIG"
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        options = dict(option.split("=", 1) for option in result.stdout.split(";"))
        self.assertEqual(int(options["dxgi.syncInterval"]), 0)
        self.assertEqual(options["dxvk.tearFree"].lower(), "true")
        self.assertEqual(int(options["dxvk.numCompilerThreads"]), 1)
        self.assertNotIn("dxgi.numBackBuffers", options)

    def test_default_driver_selection_preserves_user_override(self):
        result = self.run_bash('''
[[ "$FUSION_USE_INTEL_VK_ICD" == 0 ]]
VK_ICD_FILENAMES=/custom/driver.json
apply_launch_environment
[[ "$VK_ICD_FILENAMES" == /custom/driver.json ]]
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_window_fixer_is_started_once_in_fusion_prefix(self):
        wine = self.root / "wine"
        wine.write_text('''#!/usr/bin/env bash
printf '%s\\n' "$WINEPREFIX" >> "$TEST_LAUNCH_LOG"
exec sleep 120
''')
        wine.chmod(0o755)
        (self.root / "fixer.exe").touch()
        (self.root / "fixer.exe").chmod(0o755)
        result = self.run_bash('''
PROTON="$1/proton"; STEAM_COMPAT_DATA_PATH="$1/prefix"
FUSION_TOOLWINDOW_FIXER="$1/fixer.exe"
export TEST_LAUNCH_LOG="$1/launches"
proton_wine_bin() { echo "$1" >/dev/null; echo "$TEST_WINE"; }
TEST_WINE="$1/wine"
trap stop_all_daemons EXIT
start_toolwindow_fixer
start_toolwindow_fixer
daemon_check_running toolwindow-fixer
for ((i=0; i<100; i++)); do
  [[ -f "$TEST_LAUNCH_LOG" ]] && break
  sleep 0.01
done
[[ "$(cat "$TEST_LAUNCH_LOG")" == "$STEAM_COMPAT_DATA_PATH/pfx" ]]
[[ "$(wc -l < "$TEST_LAUNCH_LOG")" == 1 ]]
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_cleanup_stops_monitor_before_helpers(self):
        result = self.run_bash('''
sleep 120 &
HEALTH_MONITOR_PID=$!
TEST_MONITOR_PID="$HEALTH_MONITOR_PID"
stop_all_daemons() { ! kill -0 "$TEST_MONITOR_PID" 2>/dev/null; }
kill_fusion_processes() { :; }
daemon_cleanup_all_pids() { :; }
clear_bridge_temp_files() { :; }
cleanup
[[ -z "$HEALTH_MONITOR_PID" ]]
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_icu_libraries_are_installed_with_originals_backed_up(self):
        result = self.run_bash('''
FUSION_DIR="$1/fusion"; STEAM_COMPAT_DATA_PATH="$1/prefix"
system32="$STEAM_COMPAT_DATA_PATH/pfx/drive_c/windows/system32"
mkdir -p "$FUSION_DIR" "$system32"
printf 'native-icu' > "$FUSION_DIR/icuuc.dll"
printf 'native-i18n' > "$FUSION_DIR/third_party_icu_icui18n.dll"
printf 'wine-stub' > "$system32/icuuc.dll"
install_fusion_icu_dlls
install_fusion_icu_dlls
cmp "$FUSION_DIR/icuuc.dll" "$system32/icuuc.dll"
cmp "$FUSION_DIR/third_party_icu_icui18n.dll" "$system32/icuin.dll"
[[ "$(cat "$system32/icuuc.dll.fusion360-backup")" == wine-stub ]]
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_icu_libraries_replace_proton_symlinks(self):
        result = self.run_bash('''
FUSION_DIR="$1/fusion"; STEAM_COMPAT_DATA_PATH="$1/prefix"
system32="$STEAM_COMPAT_DATA_PATH/pfx/drive_c/windows/system32"
proton_dll="$1/proton/lib/wine/x86_64-windows/icuuc.dll"
mkdir -p "$FUSION_DIR" "$system32" "$(dirname "$proton_dll")"
printf 'native-icu' > "$FUSION_DIR/icuuc.dll"
printf 'native-i18n' > "$FUSION_DIR/third_party_icu_icui18n.dll"
printf 'wine-stub' > "$proton_dll"
chmod a-w "$proton_dll"
ln -s "$proton_dll" "$system32/icuuc.dll"
install_fusion_icu_dlls
[[ ! -L "$system32/icuuc.dll" ]]
cmp "$FUSION_DIR/icuuc.dll" "$system32/icuuc.dll"
[[ "$(cat "$proton_dll")" == wine-stub ]]
[[ "$(cat "$system32/icuuc.dll.fusion360-backup")" == wine-stub ]]
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_login_links_follow_default_changes_and_accept_quick_handoff(self):
        bins = self.root / "mock-bin"
        bins.mkdir()
        calls = self.root / "browser-calls"
        gio = bins / "gio"
        gio.write_text("#!/bin/bash\nprintf '%s\\n' \"$@\" >> " + shlex.quote(str(calls)) + "\n")
        gio.chmod(0o755)
        result = self.run_bash('''
source "$2/src/runtime/browser-functions.sh"
PATH="$1/mock-bin:$PATH"
TEST_DEFAULT_FILE="$1/default-browser"
xdg-settings() { cat "$TEST_DEFAULT_FILE"; }
LOG_FILE="$1/browser.log"; BROWSER_PROCESSED_DIR="$1/processed"
log_message() { printf '%s\\n' "$*" >> "$LOG_FILE"; }
mkdir -p "$BROWSER_PROCESSED_DIR" "$XDG_DATA_HOME/applications"
touch "$XDG_DATA_HOME/applications/first.desktop" "$XDG_DATA_HOME/applications/second.desktop"
CHROME=/stale/saved/browser
printf 'first.desktop' > "$TEST_DEFAULT_FILE"
printf 'https://example.invalid/first' > "$1/first.request"
open_browser_url "$1/first.request"
printf 'second.desktop' > "$TEST_DEFAULT_FILE"
printf 'https://example.invalid/second' > "$1/second.request"
open_browser_url "$1/second.request"
[[ -f "$BROWSER_PROCESSED_DIR/first.request" && -f "$BROWSER_PROCESSED_DIR/second.request" ]]
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls.read_text().splitlines(), [
            "launch", str(self.root / "data/applications/first.desktop"),
            "https://example.invalid/first",
            "launch", str(self.root / "data/applications/second.desktop"),
            "https://example.invalid/second",
        ])

    def test_repair_accepts_an_already_stopped_wineserver(self):
        server = self.root / "bundle/files/bin/wineserver"
        server.parent.mkdir(parents=True)
        server.write_text('#!/bin/bash\n[[ "$1" != -k ]]\n')
        server.chmod(0o755)
        result = self.run_bash('''
SCRIPT_DIR="$2"; PFX_DIR="$1/prefix"; COMPAT_DIR="$1/bundle"
F360_DATA_DIR="$1/runtime"; MODE=--repair; TEST_ROOT="$1"
mkdir -p "$PFX_DIR/pfx"
touch "$PFX_DIR/pfx/user.reg"
find_proton() { echo "$TEST_ROOT/bundle/proton"; }
proton_wine_bin() { echo "$TEST_ROOT/bundle/files/bin/wine"; }
run_step() { source "$SCRIPT_DIR/src/install/27-stop-runtime.sh"; }
run_step
''')
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()

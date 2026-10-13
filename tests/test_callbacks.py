"""Callback routing tests use synthetic codes and isolated directories."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]


class CallbackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="fusion-callback-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_handler_queues_single_slash_uri_without_desktop_environment(self):
        uri = "adskidmgr:/login?code=synthetic-code&state=synthetic-state"
        queue = self.root / "requests"
        log = self.root / "handler.log"
        result = subprocess.run(
            [str(REPO / "src/runtime/fusion-callback-handler.sh"), uri],
            env={"PATH": os.defpath, "BRIDGE_CALLBACK_REQUEST_DIR": str(queue),
                 "CALLBACK_HANDLER_LOG": str(log)},
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        requests = list(queue.glob("*.request"))
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].read_text(), uri + "\n")
        self.assertEqual(requests[0].stat().st_mode & 0o777, 0o600)
        self.assertFalse(list(queue.glob("*.partial")))
        self.assertNotIn("synthetic-code", log.read_text())

    def run_bash(self, script):
        setup = '''
set -euo pipefail
XDG_DATA_HOME="$1/data"; XDG_CONFIG_HOME="$1/config"
XDG_CACHE_HOME="$1/cache"; XDG_BIN_HOME="$1/bin"
FUSION_TEMP_DIR="$1/temp"
source "$2/share/load.sh"
'''
        return subprocess.run(
            ["bash", "-c", setup + script, "test", str(self.root), str(REPO)],
            capture_output=True, text=True, timeout=15,
        )

    def test_existing_desktop_entry_reasserts_portable_id(self):
        result = self.run_bash('''
F360_APPS_DIR="$XDG_DATA_HOME/applications/fusion360-linux"
CALLBACK_HANDLER="$1/handler.sh"; TEST_CALLS="$1/calls"
xdg-mime() { printf '%s|%s|%s\\n' "$@" >> "$TEST_CALLS"; }
gio() { :; }
default_protocol_handler() { echo fusion360-callback-handler.desktop; }
update-desktop-database() { :; }; refresh_desktop_database() { :; }
install_callback_protocol_handlers
install_callback_protocol_handlers
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = [
            "default|fusion360-callback-handler.desktop|x-scheme-handler/adsk",
            "default|fusion360-callback-handler.desktop|x-scheme-handler/adskidmgr",
        ]
        self.assertEqual((self.root / "calls").read_text().splitlines(), expected * 2)

    def test_real_xdg_mime_resolves_handler_on_kde_with_spaces_in_path(self):
        result = self.run_bash('''
export XDG_DATA_HOME XDG_CONFIG_HOME XDG_CACHE_HOME
export XDG_DATA_DIRS="$1/system-data" XDG_CONFIG_DIRS="$1/system-config"
export XDG_CURRENT_DESKTOP=KDE KDE_SESSION_VERSION=6
CALLBACK_HANDLER="$1/handler with spaces.sh"
printf '#!/bin/bash\\nexit 0\\n' > "$CALLBACK_HANDLER"
chmod +x "$CALLBACK_HANDLER"
# Reproduce the pre-existing broken handler competing in the MIME cache.
mkdir -p "$FUSION_APPS_DIR"
printf '[Desktop Entry]\\nType=Application\\nName=Old handler\\nExec=/bin/false %%u\\nMimeType=x-scheme-handler/adskidmgr;\\n' > "$XDG_DATA_HOME/applications/adskidmgr-opener.desktop"
touch "$FUSION_APPS_DIR/fusion360-callback-handler.desktop"
refresh_desktop_database() { :; }
install_callback_protocol_handlers
[[ ! -f "$FUSION_APPS_DIR/fusion360-callback-handler.desktop" ]]
for scheme in adsk adskidmgr; do
  [[ "$(xdg-mime query default "x-scheme-handler/$scheme")" == fusion360-callback-handler.desktop ]]
  [[ "$(default_protocol_handler "$scheme")" == fusion360-callback-handler.desktop ]]
done
desktop-file-validate "$FUSION_CALLBACK_DESKTOP"
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_diagnostics_reject_disagreeing_desktop_resolvers(self):
        result = self.run_bash('''
xdg-mime() { echo old-broken.desktop; }
gio() { echo 'Default application for x-scheme-handler/adskidmgr: fusion360-callback-handler.desktop'; }
if default_protocol_handler adskidmgr; then exit 90; fi
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_registration_fails_when_desktop_association_is_still_broken(self):
        result = self.run_bash('''
CALLBACK_HANDLER="$1/handler.sh"
xdg-mime() { :; }; gio() { :; }
update-desktop-database() { :; }; refresh_desktop_database() { :; }
default_protocol_handler() { return 1; }
if install_callback_protocol_handlers; then exit 90; fi
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_callback_failure_is_retained_and_next_request_still_delivers(self):
        proton = self.root / "proton"
        proton.write_text('''#!/bin/bash
[[ "$PROTON_NO_SECCOMP" == 1 ]] || exit 99
case "$3" in *code=fail*) exit 7 ;; *) exit 0 ;; esac
''')
        proton.chmod(0o755)
        result = self.run_bash('''
source "$2/src/runtime/callback-functions.sh"
FUSION_ROOT="$1/production"; PROTON="$1/proton"
STEAM_COMPAT_DATA_PATH="$1/prefix"; STEAM_COMPAT_CLIENT_INSTALL_PATH="$1/steam"
CALLBACK_REQUEST_DIR="$1/requests"; CALLBACK_PROCESSED_DIR="$1/processed"
LOG_FILE="$1/listener.log"
mkdir -p "$FUSION_ROOT/build/Autodesk Identity Manager" "$CALLBACK_REQUEST_DIR"
touch "$FUSION_ROOT/build/Fusion360.exe" "$FUSION_ROOT/build/Autodesk Identity Manager/AdskIdentityManager.exe"
printf 'adskidmgr:/login?code=fail' > "$CALLBACK_REQUEST_DIR/first.request"
printf 'adskidmgr:/login?code=success' > "$CALLBACK_REQUEST_DIR/second.request"
for file in "$CALLBACK_REQUEST_DIR"/*.request; do
  send_callback_to_identity_manager "$file" || :
done
[[ -f "$CALLBACK_REQUEST_DIR/failed/first.request" ]]
[[ -f "$CALLBACK_PROCESSED_DIR/second.request" ]]
[[ ! -f "$CALLBACK_PROCESSED_DIR/first.request" ]]
grep -q 'callback_status=7' "$LOG_FILE"
grep -q 'callback_status=0' "$LOG_FILE"
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_identity_manager_does_not_claim_delivery(self):
        result = self.run_bash('''
source "$2/src/runtime/callback-functions.sh"
FUSION_ROOT="$1/production"; STEAM_COMPAT_DATA_PATH="$1/prefix"
CALLBACK_REQUEST_DIR="$1/requests"; CALLBACK_PROCESSED_DIR="$1/processed"
LOG_FILE="$1/listener.log"
mkdir -p "$FUSION_ROOT" "$CALLBACK_REQUEST_DIR"
printf 'adskidmgr:/login?code=synthetic' > "$CALLBACK_REQUEST_DIR/missing.request"
if send_callback_to_identity_manager "$CALLBACK_REQUEST_DIR/missing.request"; then
  exit 90
fi
[[ -f "$CALLBACK_REQUEST_DIR/failed/missing.request" ]]
[[ ! -f "$CALLBACK_PROCESSED_DIR/missing.request" ]]
''')
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()

"""Offline installer regressions. Run with: python3 -m unittest discover -s tests -v"""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="fusion-installer-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def run_bash(self, script, *args):
        return subprocess.run(
            ["bash", "-c", "set -euo pipefail\n" + script, "test", *map(str, args)],
            capture_output=True, text=True,
        )

    def executable(self, path, body):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/usr/bin/env bash\n" + body)
        path.chmod(0o755)

    def test_dependency_modes_resolve_fedora_packages(self):
        install = self.root / "src/install"
        (install / "distro").mkdir(parents=True)
        shutil.copy(REPO / "install.sh", self.root / "install.sh")
        shutil.copy(REPO / "src/install/distro/fedora.txt", install / "distro/fedora.txt")
        (install / "00-common.sh").write_text('''
log_info() { :; }
detect_distro() { echo fedora; }
distro_install_cmd() { echo "dnf install -y"; }
pre_flight() { :; }
''')
        (install / "10-deps.sh").write_text('''
[[ "$INSTALL_CMD" == "sudo dnf install -y" ]]
[[ " $PKGS " == *" python3-tkinter "* ]]
[[ " $PKGS " == *" ImageMagick "* ]]
''')
        for step in ("20-ge-proton.sh", "25-install-to-location.sh", "30-prefix.sh"):
            (install / step).write_text(":\n")
        for mode in ("--deps-only", "--prefix-only"):
            with self.subTest(mode=mode):
                result = subprocess.run(
                    ["bash", str(self.root / "install.sh"), mode],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_arch_packages_exist_under_arch_names(self):
        pkgs = (REPO / "src/install/distro/arch.txt").read_text().split()
        self.assertIn("tk", pkgs)
        self.assertNotIn("python3-tk", pkgs)

    def test_dependencies_use_askpass_only_when_configured(self):
        for askpass in ("", "/example/askpass"):
            with self.subTest(askpass=askpass):
                result = self.run_bash('''
SUDO_ASKPASS="$1"
INSTALL_CMD="sudo dnf install -y"; PKGS="example-package"
log_info() { :; }
sudo() { printf '%s\\n' "$@"; }
source "$2/src/install/10-deps.sh"
''', askpass, REPO)
                self.assertEqual(result.returncode, 0, result.stderr)
                expected = ["dnf", "install", "-y", "example-package"]
                if askpass:
                    expected.insert(0, "-A")
                self.assertEqual(result.stdout.splitlines(), expected)

    def prefix_step(self, boot_body, initialized=False):
        pfx = self.root / "prefix"
        if initialized:
            (pfx / "pfx").mkdir(parents=True)
            (pfx / "pfx/user.reg").touch()
        bundle = self.root / "bundle"
        self.executable(bundle / "proton", boot_body)
        for name in ("wine", "wineserver"):
            self.executable(bundle / "files/bin" / name, "exit 0\n")
        self.executable(self.root / "bin/winetricks", '''
[[ "$WINEPREFIX" == "$EXPECTED_PFX/pfx" ]] || exit 30
[[ "$WINE" == "$EXPECTED_BUNDLE/files/bin/wine" ]] || exit 31
[[ "$WINESERVER" == "$EXPECTED_BUNDLE/files/bin/wineserver" ]] || exit 32
touch "$CHECK_MARKER"
''')
        return self.run_bash('''
export PATH="$1/bin:$PATH" EXPECTED_PFX="$1/prefix" EXPECTED_BUNDLE="$1/bundle"
export CHECK_MARKER="$1/checked"
PFX_DIR="$EXPECTED_PFX"; COMPAT_DIR="$EXPECTED_BUNDLE"
find_proton() { echo "$EXPECTED_BUNDLE/proton"; }
proton_wine_bin() { echo "$EXPECTED_BUNDLE/files/bin/wine"; }
log_info() { echo "$*"; }; log_fail() { echo "$*" >&2; }
run_step() { source "$2/src/install/30-prefix.sh"; }
run_step "$@"
''', self.root, REPO)

    def test_winetricks_uses_proton_prefix_and_binaries(self):
        result = self.prefix_step("exit 0\n", initialized=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.root / "checked").exists())

    def test_wineboot_failure_stops_prefix_setup(self):
        result = self.prefix_step("exit 1\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Prefix initialized.", result.stdout)
        self.assertFalse((self.root / "checked").exists())

    def test_wineboot_success_without_a_prefix_is_rejected(self):
        result = self.prefix_step("exit 0\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("did not create the prefix", result.stderr)
        self.assertFalse((self.root / "checked").exists())

    def test_installed_doctor_can_load_modules_through_symlink(self):
        result = self.run_bash('''
SCRIPT_DIR="$2"
XDG_DATA_HOME="$1/data"
F360_DATA_DIR="$XDG_DATA_HOME/fusion360-linux"
F360_APPS_DIR="$XDG_DATA_HOME/applications/fusion360-linux"
F360_BIN_DIR="$1/bin"
log_info() { :; }
source "$SCRIPT_DIR/src/install/25-install-to-location.sh"
''', self.root, REPO)
        self.assertEqual(result.returncode, 0, result.stderr)
        doctor_dir = self.root / "data/fusion360-linux/src/doctor"
        self.assertTrue((doctor_dir / "30-proton.sh").is_file())
        # Keep this path-resolution test independent of host diagnostic results.
        for module in doctor_dir.glob("[0-9][0-9]-*.sh"):
            module.write_text(":\n")
        (doctor_dir / "00-common.sh").write_text('''
parse_args() { :; }
print_banner() { :; }
warn() { exit 90; }
print_summary() { echo modules-loaded; }
''')
        for entry in (self.root / "bin/fusion-doctor", doctor_dir.parents[1] / "doctor.sh"):
            with self.subTest(entry=entry.name):
                result = subprocess.run([str(entry), "--quick"], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("modules-loaded", result.stdout)

    def test_generated_config_keeps_last_default(self):
        result = self.run_bash('''
SCRIPT_DIR="$2"; COMPAT_DIR="$1/bundle"; PFX_DIR="$1/prefix"
F360_CONFIG_DIR="$1/config"; F360_CONFIG_FILE="$F360_CONFIG_DIR/config"
F360_DATA_DIR="$1/data"
find_proton() { echo "$COMPAT_DIR/proton"; }
config_quote() { printf '%q' "$1"; }
log_info() { :; }; log_fail() { echo "$*" >&2; }
run_step() { source "$SCRIPT_DIR/src/install/37-config.sh"; }
run_step
source "$F360_CONFIG_FILE"
[[ "$FUSION_OVERLAY_SIZE_TOLERANCE_PERCENT" == 25 ]]
printf 'CHROME=/old/browser\\nCUSTOM_SETTING=keep\\n' >> "$F360_CONFIG_FILE"
run_step
! grep -q '^CHROME=' "$F360_CONFIG_FILE"
grep -q '^CUSTOM_SETTING=keep$' "$F360_CONFIG_FILE"
''', self.root, REPO)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_filetype_step_creates_callback_desktop_entry(self):
        result = self.run_bash('''
SCRIPT_DIR="$2"; PFX_DIR="$1/prefix"; COMPAT_DIR="$1/bundle"
XDG_DATA_HOME="$1/data"; XDG_CONFIG_HOME="$1/config"
export XDG_DATA_HOME XDG_CONFIG_HOME
F360_DATA_DIR="$XDG_DATA_HOME/fusion360-linux"
F360_APPS_DIR="$XDG_DATA_HOME/applications/fusion360-linux"
FUSION_APPS_DIR="$F360_APPS_DIR"
FUSION_CALLBACK_DESKTOP="$XDG_DATA_HOME/applications/fusion360-callback-handler.desktop"
mkdir -p "$XDG_DATA_HOME/mime/packages" "$PFX_DIR/pfx"
touch "$XDG_DATA_HOME/mime/packages/fusion360.xml"
log_info() { :; }; log_warn() { :; }
find_proton() { echo "$COMPAT_DIR/proton"; }
proton_wine_bin() { echo "$COMPAT_DIR/files/bin/wine"; }
xdg-mime() { :; }; update-mime-database() { :; }
gio() { :; }
default_protocol_handler() { echo fusion360-callback-handler.desktop; }
update-desktop-database() { :; }; refresh_desktop_database() { :; }
source "$SCRIPT_DIR/share/browser-bridge.fn"
source "$SCRIPT_DIR/share/desktop.fn"
default_protocol_handler() { echo fusion360-callback-handler.desktop; }
refresh_desktop_database() { :; }
run_step() { source "$SCRIPT_DIR/src/install/45-filetypes.sh"; }
run_step
grep -qF 'Exec=/usr/bin/env "'"$F360_DATA_DIR/runtime-scripts/fusion-callback-handler.sh"'" %u' \
  "$FUSION_CALLBACK_DESKTOP"
''', self.root, REPO)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()

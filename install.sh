#!/usr/bin/env bash
# install.sh — Install Fusion360 on Linux.
# Thin wrapper over src/install/*.sh (numbered steps).
# Sets up cleanup traps to kill installer on Ctrl+C or unexpected exit.
#
# Usage:
#   ./install.sh                                         # full install
#   ./install.sh --deps-only                             # step 1 only
#   ./install.sh --ge-proton-only                        # step 2 only
#   ./install.sh --prefix-only                           # step 3 only
#   ./install.sh --repair [--launch]                      # update an existing install
#   ./install.sh --bridge-only                           # repair sign-in relay without closing Fusion
#   ./install.sh --uninstall                            # interactive selective uninstall
#   ./install.sh --kill                                  # stop Fusion and its helpers
#   ./install.sh --installer-path /path/to/downloader.exe  # step 5 with local file

set -euo pipefail 2>/dev/null || set -euo

if [[ $EUID -eq 0 ]]; then
  cat >&2 <<EOF
ERROR: Do not run install.sh as root.
  Run it as a normal user — the script will use sudo when needed.
EOF
  exit 1
fi
LOCK_DIR="$(mktemp -d -t fusion360-install.XXXX)"
_this_file="${BASH_SOURCE[0]:-$0}"
SCRIPT_DIR="$(cd "$(dirname "$_this_file")" && pwd)"
MODE="${1:-}"
INSTALLER_PATH_OVERRIDE=""

if [[ "${1:-}" == "--installer-path" ]]; then
  INSTALLER_PATH_OVERRIDE="${2:-}"
  [[ -n "$INSTALLER_PATH_OVERRIDE" ]] || { echo "Usage: ./install.sh --installer-path /path/to/exe"; exit 1; }
  MODE="--run-installer"
fi

source "$SCRIPT_DIR/src/install/00-common.sh"


# Trap — kill Fusion processes on Ctrl+C, clean up lock file on exit
trap 'kill_fusion_processes 2>/dev/null || true; rm -rf "$LOCK_DIR" 2>/dev/null || true; exit 1' INT TERM
trap 'rm -rf "$LOCK_DIR"' EXIT
run_step() {
  source "$SCRIPT_DIR/src/install/$1"
}

case "$MODE" in
  --bridge-only)
    load_config "$F360_CONFIG_FILE"
    run_step 25-install-to-location.sh
    install_callback_protocol_handlers
    restart_browser_listener
    log_pass "Sign-in bridge updated; Fusion is still running."
    exit 0
    ;;
  --kill)
    run_step 27-stop-runtime.sh
    log_pass "Fusion 360 and its runtime stopped."
    exit 0
    ;;
  --repair)
    run_step 27-stop-runtime.sh
    run_step 25-install-to-location.sh
    run_step 37-config.sh
    log_pass "Installed runtime updated."
    if [[ "${2:-}" == "--launch" ]]; then
      exec "$F360_DATA_DIR/launch-fusion.sh"
    fi
    exit 0
    ;;
  --deps-only)
    log_info " Detecting operating system..."
    distro="$(detect_distro)"
    INSTALL_CMD="sudo $(distro_install_cmd "$distro")"
    distro_file="$SCRIPT_DIR/src/install/distro/${distro}.txt"
    if [[ ! -f "$distro_file" ]]; then distro_file="$SCRIPT_DIR/src/install/distro/generic.txt"; fi
    PKGS=$(tr '\n' ' ' < "$distro_file" 2>/dev/null | sed 's/ *$//')
    run_step 10-deps.sh
    exit 0
    ;;
  --ge-proton-only)
    run_step 20-ge-proton.sh
    exit 0
    ;;
  --prefix-only)
    log_info " Detecting operating system..."
    distro="$(detect_distro)"
    INSTALL_CMD="sudo $(distro_install_cmd "$distro")"
    distro_file="$SCRIPT_DIR/src/install/distro/${distro}.txt"
    if [[ ! -f "$distro_file" ]]; then distro_file="$SCRIPT_DIR/src/install/distro/generic.txt"; fi
    PKGS=$(tr '\n' ' ' < "$distro_file" 2>/dev/null | sed 's/ *$//')
    log_info " Distro: $distro -- using: $INSTALL_CMD"
    pre_flight
    run_step 10-deps.sh
    run_step 20-ge-proton.sh
    run_step 25-install-to-location.sh
    run_step 30-prefix.sh
    exit 0
    ;;
  --uninstall)
    source "$SCRIPT_DIR/src/runtime/uninstall-select.sh"
    exit 0
    ;;
  --run-installer)
    run_step 40-fusion-installer.sh
    exit 0
    ;;
esac

log_step "Step 1/13: Preflight checks"
run_step 05-preflight.sh
echo ""

log_step "Step 2/13: System dependencies"
run_step 10-deps.sh
echo ""

log_step "Step 3/13: GE-Proton"
run_step 20-ge-proton.sh
echo ""

log_step "Step 4/13: Install to system"
run_step 25-install-to-location.sh
echo ""

log_step "Step 5/13: Proton prefix"
run_step 30-prefix.sh
echo ""

log_step "Step 6/13: WebView2"
run_step 35-webview2.sh
echo ""

log_step "Step 7/13: Config"
run_step 37-config.sh
echo ""

log_step "Step 8/13: Display DPI"
run_step 38-dpi.sh
echo ""

log_step "Step 9/13: Windows Version"
run_step 39-windows-version.sh
echo ""

log_step "Step 10/13: Fusion Installer"
run_step 40-fusion-installer.sh
echo ""

log_step "Step 11/13: LaunchDarkly streaming fix"
run_step 42-ld-streaming-fix.sh
echo ""

log_step "Step 12/13: File type associations"
run_step 45-filetypes.sh
echo ""

log_step "Step 13/13: Health check"
if [[ -x "$SCRIPT_DIR/src/doctor/doctor.sh" ]]; then
  "$SCRIPT_DIR/src/doctor/doctor.sh" --quick || true
fi
echo ""


log_pass "Fusion 360 installation complete."

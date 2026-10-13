# Stop legacy launcher monitors and helpers before updating an existing install.
# Do not use the broad Wine/Proton kill switch: other apps may be using Wine.
[[ -f "$PFX_DIR/pfx/user.reg" ]] || {
  log_fail " No existing Fusion prefix found. Run the full installer first."
  return 1
}
if [[ "${MODE:-}" != --kill ]] && pgrep -u "$(id -u)" -x Fusion360.exe >/dev/null; then
  log_fail " Close Fusion 360 before repairing the installed runtime."
  return 1
fi

local proc pid uid arg normalized_arg
local -a argv
uid="$(id -u)"
for proc in /proc/[0-9]*/cmdline; do
  [[ -r "$proc" ]] || continue
  [[ "$(stat -c '%u' "$proc" 2>/dev/null)" == "$uid" ]] || continue
  argv=()
  mapfile -d '' -t argv < "$proc" 2>/dev/null || continue
  for arg in "${argv[@]}"; do
    normalized_arg="${arg//\\//}"
    if [[ "$arg" == "$F360_DATA_DIR/launch-fusion.sh" ||
          "$arg" == "$SCRIPT_DIR/src/bin/launch-fusion.sh" ||
          "$arg" == "$F360_DATA_DIR/runtime-scripts/fusion-browser-listener.sh" ||
          "$arg" == "$SCRIPT_DIR/src/runtime/fusion-browser-listener.sh" ||
          "${normalized_arg##*/}" == fusion-toolwindow-fixer.exe ]]; then
      pid="${proc%/cmdline}"; pid="${pid##*/}"
      [[ "$pid" != "$$" ]] || continue
      kill "$pid" 2>/dev/null || true
      log_info " Stopped old Fusion runtime process $pid."
      break
    fi
  done
done

local proton wine_bin
proton="$(find_proton "$COMPAT_DIR")"
[[ -n "$proton" ]] || { log_fail " GE-Proton not found."; return 1; }
wine_bin="$(proton_wine_bin "$proton")"
# wineserver returns 1 when the prefix is already stopped.
WINEPREFIX="$PFX_DIR/pfx" "$(dirname "$wine_bin")/wineserver" -k || true
timeout 30s env WINEPREFIX="$PFX_DIR/pfx" "$(dirname "$wine_bin")/wineserver" -w

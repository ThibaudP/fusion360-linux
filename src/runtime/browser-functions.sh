# Build a clean environment for browser launches — preserves only what
# browsers actually need under Wayland/X11, strips the rest.
_browser_env() {
  printf "HOME=%s\n" "$HOME"
  printf "USER=%s\n" "${USER:-$(id -un)}"
  printf "DISPLAY=%s\n" "${DISPLAY:-:0}"
  printf "WAYLAND_DISPLAY=%s\n" "${WAYLAND_DISPLAY:-}"
  printf "XAUTHORITY=%s\n" "${XAUTHORITY:-$HOME/.Xauthority}"
  printf "DBUS_SESSION_BUS_ADDRESS=%s\n" "${DBUS_SESSION_BUS_ADDRESS:-}"
  printf "XDG_CURRENT_DESKTOP=%s\n" "${XDG_CURRENT_DESKTOP:-}"
  printf "XDG_SESSION_TYPE=%s\n" "${XDG_SESSION_TYPE:-}"
  printf "XDG_RUNTIME_DIR=%s\n" "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
  printf "XDG_DATA_HOME=%s\n" "${XDG_DATA_HOME:-$HOME/.local/share}"
  printf "XDG_DATA_DIRS=%s\n" "${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
  printf "XDG_CONFIG_HOME=%s\n" "${XDG_CONFIG_HOME:-$HOME/.config}"
  printf "KDE_SESSION_VERSION=%s\n" "${KDE_SESSION_VERSION:-}"
  printf "LANG=%s\n" "${LANG:-en_US.UTF-8}"
  printf "PATH=%s\n" "/usr/local/bin:/usr/bin:/bin"
  printf "LIBGL_ALWAYS_SOFTWARE=%s\n" "${LIBGL_ALWAYS_SOFTWARE:-}"
}

_try_open() {
  local label="$1" bin="$2" url="$3"
  shift 3
  {
    echo "--- attempt: $label ---"
    echo "bin=$bin"
  } >> "$LOG_FILE" 2>&1
  local -a browser_environment
  mapfile -t browser_environment < <(_browser_env)
  env -i "${browser_environment[@]}" "$bin" "$@" "$url" >> "$LOG_FILE" 2>&1 &
  local pid=$!
  disown 2>/dev/null || true
  sleep 0.5
  if kill -0 "$pid" 2>/dev/null; then
    log_message "  $label OK (pid=$pid)"
    return 0
  fi
  if wait "$pid" 2>/dev/null; then
    log_message "  $label accepted the URL"
    return 0
  fi
  log_message "  $label FAILED"
  return 1
}

open_browser_url() {
  local request_file="$1"
  local url
  local processed_file

  url="$(cat "$request_file")"
  processed_file="$BROWSER_PROCESSED_DIR/$(basename "$request_file")"

  {
    echo "============================================================"
    echo "timestamp=$(date -Is)"
    echo "type=browser"
    echo "request_file=$request_file"
    echo "url_len=${#url}"
    printf 'url=%q\n' "$url"
    echo "url_first300=${url:0:300}"
    echo "url_last300=${url: -300}"
  } >> "$LOG_FILE" 2>&1

  cd "$HOME" || { log_message "ERROR: cd $HOME failed"; mv "$request_file" "$processed_file"; return 1; }

  # Re-read the system choice for every link; a running listener must notice
  # default-browser changes. GIO handles desktop Exec quoting and field codes.
  local desktop desktop_file bin
  desktop="$(xdg-settings get default-web-browser 2>/dev/null || true)"
  [[ -n "$desktop" ]] || desktop="$(xdg-mime query default x-scheme-handler/https 2>/dev/null || true)"
  desktop_file="$(find_browser_desktop_file "$desktop" || true)"
  if [[ -n "$desktop_file" ]] && bin="$(command -v gio)"; then
    _try_open "system default: $desktop" "$bin" "$url" launch "$desktop_file" && {
      mv "$request_file" "$processed_file"; return 0;
    }
  fi
  if [[ -n "$desktop" ]] && bin="$(command -v gtk-launch)"; then
    _try_open "system default: $desktop" "$bin" "$url" "$desktop" && {
      mv "$request_file" "$processed_file"; return 0;
    }
  fi
  if bin="$(command -v xdg-open)"; then
    _try_open "system default via xdg-open" "$bin" "$url" && {
      mv "$request_file" "$processed_file"; return 0;
    }
  fi

  # ── All attempts exhausted ───────────────────────────────────────
  {
    echo "--- ALL BROWSER ATTEMPTS FAILED ---"
    echo "url=$url"
    echo "default_browser=$desktop"
    echo "xdg-open=$(command -v xdg-open 2>/dev/null || echo 'not found')"
    echo "PATH=$PATH"
  } >> "$LOG_FILE" 2>&1
  log_message "ERROR: no browser could open the URL"
  mv "$request_file" "$processed_file"
  return 1
}

#!/usr/bin/env bash
# fusion-browser-listener.sh: Fusion 360 browser bridge Linux-side listener.
set -euo pipefail

RUNTIME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_share_dir="$RUNTIME_DIR/../share"
[[ -d "$_share_dir" ]] || _share_dir="$RUNTIME_DIR/../../share"
source "$_share_dir/load.sh"
unset _share_dir

CONFIG_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/fusion360-linux/config"

BROWSER_REQUEST_DIR="/tmp/fusion360-browser-requests"
BROWSER_PROCESSED_DIR="/tmp/fusion360-browser-processed"
CALLBACK_REQUEST_DIR="/tmp/fusion360-callback-requests"
CALLBACK_PROCESSED_DIR="/tmp/fusion360-callback-processed"
LOG_FILE="/tmp/fusion-browser-listener.log"

if [[ -f "$CONFIG_FILE" ]]; then
  source "$CONFIG_FILE"
fi

mkdir -p "$BROWSER_REQUEST_DIR"
mkdir -p "$BROWSER_PROCESSED_DIR"
mkdir -p "$CALLBACK_REQUEST_DIR"
mkdir -p "$CALLBACK_PROCESSED_DIR"

log_message() {
  printf "%s\n" "$*" >> "$LOG_FILE"
}

source "$RUNTIME_DIR/browser-functions.sh"

source "$RUNTIME_DIR/callback-functions.sh"

process_browser_requests() {
  local request_file

  for request_file in "$BROWSER_REQUEST_DIR"/*.request; do
    [[ -e "$request_file" ]] || continue
    open_browser_url "$request_file" || log_message "Browser request failed: $(basename "$request_file")"
  done
}

process_callback_requests() {
  local request_file

  for request_file in "$CALLBACK_REQUEST_DIR"/*.request; do
    [[ -e "$request_file" ]] || continue
    send_callback_to_identity_manager "$request_file" || log_message "Callback delivery failed: $(basename "$request_file")"
  done
}

log_message "fusion-browser-listener.sh started at $(date -Is)"
log_message "watching $BROWSER_REQUEST_DIR"
log_message "watching $CALLBACK_REQUEST_DIR"

while true; do
  process_browser_requests
  process_callback_requests
  sleep 0.2
done

#!/usr/bin/env bash
# Queue Autodesk browser callbacks for the Linux-side listener.
set -euo pipefail
umask 077

CALLBACK_DIR="${BRIDGE_CALLBACK_REQUEST_DIR:-/tmp/fusion360-callback-requests}"
LOG_FILE="${CALLBACK_HANDLER_LOG:-/tmp/fusion-callback-handler.log}"
mkdir -p "$CALLBACK_DIR" "$(dirname "$LOG_FILE")"
chmod 0700 "$CALLBACK_DIR"

if [[ $# -lt 1 ]]; then
  echo "no callback url received" >> "$LOG_FILE"
  exit 1
fi
case "$1" in
  adsk:*|adskidmgr:*) ;;
  *) echo "unsupported callback scheme" >> "$LOG_FILE"; exit 1 ;;
esac

# Do not require desktop-specific environment variables or log auth codes.
{
  echo "timestamp=$(date -Is)"
  echo "callback_scheme=${1%%:*}"
  echo "callback_length=${#1}"
  echo "KDE_SESSION_VERSION=${KDE_SESSION_VERSION:-}"
  echo "WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-}"
  echo "DISPLAY=${DISPLAY:-}"
} >> "$LOG_FILE"

request_name="$(date +%s.%N).$$"
partial_file="$CALLBACK_DIR/$request_name.partial"
request_file="$CALLBACK_DIR/$request_name.request"
printf '%s\n' "$1" > "$partial_file"
mv "$partial_file" "$request_file"
echo "wrote_callback_request=$request_file" >> "$LOG_FILE"

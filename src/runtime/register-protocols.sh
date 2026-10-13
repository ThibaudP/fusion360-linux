#!/usr/bin/env bash
# Register adsk:// and adskidmgr:// with the same IDs used by the launcher.
set -euo pipefail
RUNTIME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_share_dir="$RUNTIME_DIR/../share"
[[ -d "$_share_dir" ]] || _share_dir="$RUNTIME_DIR/../../share"
source "$_share_dir/load.sh"
unset _share_dir
CALLBACK_HANDLER="$RUNTIME_DIR/fusion-callback-handler.sh"
install_callback_protocol_handlers
log_pass "Autodesk callback protocols registered."

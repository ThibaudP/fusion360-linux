find_fusion_executable() {
  find "$FUSION_ROOT" -maxdepth 2 -name Fusion360.exe -print 2>/dev/null | sort | tail -n 1
}

find_identity_manager_executable() {
  local fusion_executable
  local fusion_directory
  local identity_manager_executable

  fusion_executable="$(find_fusion_executable)"
  [[ -n "$fusion_executable" ]] || return 1

  fusion_directory="$(dirname "$fusion_executable")"

  identity_manager_executable="$(find "$fusion_directory" -maxdepth 4 -iname "AdskIdentityManager.exe" -print 2>/dev/null | sort | head -n 1)"

  if [[ -z "$identity_manager_executable" ]]; then
    identity_manager_executable="$(find "$STEAM_COMPAT_DATA_PATH/pfx/drive_c" -iname "AdskIdentityManager.exe" -print 2>/dev/null | sort | head -n 1)"
  fi

  [[ -n "$identity_manager_executable" ]] || return 1
  printf "%s" "$identity_manager_executable"
}

send_callback_to_identity_manager() {
  local request_file="$1"
  local callback_url
  local processed_file
  local identity_manager_executable
  local callback_status

  callback_url="$(cat "$request_file")"
  processed_file="$CALLBACK_PROCESSED_DIR/$(basename "$request_file")"

  {
    echo "============================================================"
    echo "timestamp=$(date -Is)"
    echo "type=callback"
    echo "request_file=$request_file"
    echo "callback_scheme=${callback_url%%:*}"
  } >> "$LOG_FILE" 2>&1

  identity_manager_executable="$(find_identity_manager_executable || true)"
  local failed_dir="${CALLBACK_FAILED_DIR:-$CALLBACK_REQUEST_DIR/failed}"
  mkdir -p "$failed_dir" "$CALLBACK_PROCESSED_DIR"
  chmod 0700 "$failed_dir" "$CALLBACK_PROCESSED_DIR"

  if [[ -z "$identity_manager_executable" ]]; then
    echo "identity_manager_executable=NOT_FOUND" >> "$LOG_FILE"
    echo "============================================================" >> "$LOG_FILE"
    echo >> "$LOG_FILE"
    mv "$request_file" "$failed_dir/$(basename "$request_file")"
    return 1
  fi

  {
    echo "identity_manager_executable=$identity_manager_executable"
  } >> "$LOG_FILE" 2>&1

  export PROTON_USE_WINED3D=0
  export PROTON_USE_XALIA=0
  export DXVK_ASYNC=1
  export NO_AT_BRIDGE=1
  export PROTON_NO_SECCOMP=1
  export WINEDLLOVERRIDES="bcp47langs=;icuuc,icuin,icudt=n,b"
  export WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS="--no-sandbox"
  export STEAM_COMPAT_DATA_PATH
  export STEAM_COMPAT_CLIENT_INSTALL_PATH

  if "$PROTON" run "$identity_manager_executable" "$callback_url" >> "$LOG_FILE" 2>&1; then
    callback_status=0
  else
    callback_status=$?
  fi

  {
    echo "callback_status=$callback_status"
    echo "processed_file=$processed_file"
    echo "============================================================"
    echo
  } >> "$LOG_FILE" 2>&1

  if (( callback_status == 0 )); then
    mv "$request_file" "$processed_file"
  else
    mv "$request_file" "$failed_dir/$(basename "$request_file")"
    return "$callback_status"
  fi
}

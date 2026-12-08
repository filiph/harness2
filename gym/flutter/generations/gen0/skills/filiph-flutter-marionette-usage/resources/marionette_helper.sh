#!/usr/bin/env bash
# marionette_helper.sh — Agent automation helper for Flutter Marionette workflows
#
# Usage:
#   ./marionette_helper.sh snapshot <appId> <output_png_path>
#   ./marionette_helper.sh wait-tap <appId> <key> [delay_seconds]
#   ./marionette_helper.sh fill-field <appId> <key> <text>

set -euo pipefail

cmd="${1:-}"

case "$cmd" in
  snapshot)
    app_id="${2:?Missing appId}"
    out_path="${3:?Missing output path}"
    mkdir -p "$(dirname "$out_path")"
    marionette take-screenshots -i "$app_id" -o "$out_path" --no-open
    echo "--- Interactive Elements ---"
    marionette get-interactive-elements -i "$app_id"
    ;;
  wait-tap)
    app_id="${2:?Missing appId}"
    target_key="${3:?Missing target key}"
    delay="${4:-1}"
    sleep "$delay"
    marionette tap -i "$app_id" --key "$target_key"
    ;;
  fill-field)
    app_id="${2:?Missing appId}"
    target_key="${3:?Missing target key}"
    text="${4:?Missing text}"
    marionette enter-text -i "$app_id" --key "$target_key" --text "$text"
    ;;
  *)
    echo "Usage: $0 {snapshot <appId> <out.png> | wait-tap <appId> <key> [delay] | fill-field <appId> <key> <text>}"
    exit 1
    ;;
esac

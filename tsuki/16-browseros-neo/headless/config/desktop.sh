#!/usr/bin/env bash
set -euo pipefail

# Keep the upstream supervisor and policies, except for its minimal browser UI.
# The image has no environment switch for the bookmark bar and GTK buttons.
entrypoint=/usr/local/bin/neo-entrypoint
desktop=/run/neo-desktop.sh
sed -e '/^apply_minimal_ui$/d' \
    -e '/^[[:space:]]*--disable-browseros-features=/d' \
    "$entrypoint" > "$desktop"
exec bash "$desktop" "$@"

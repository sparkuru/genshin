#!/usr/bin/env bash
set -Eeuo pipefail

main() {
    local root
    root=$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")
    command -v python3 >/dev/null || {
        printf 'Install Python 3.9+ to bootstrap NeoHive.\n' >&2
        exit 1
    }
    export PATH="$PATH:$HOME/.local/bin"
    exec python3 "$root/bootstrap.py" "$@"
}

main "$@"

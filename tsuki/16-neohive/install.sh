#!/usr/bin/env bash
set -Eeuo pipefail

main() {
    local root
    root=$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")
    exec bash "$root/bootstrap.sh" install "$@"
}

main "$@"

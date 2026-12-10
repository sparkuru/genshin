#!/usr/bin/env bash
set -Eeuo pipefail

main() {
	local script_dir
	case "${BASH_SOURCE[0]}" in
	*/*) script_dir=${BASH_SOURCE[0]%/*} ;;
	*) script_dir=. ;;
	esac
	script_dir=$(cd -- "$script_dir" && pwd -P)

	command -v python3 >/dev/null 2>&1 || {
		printf 'Error: required command not found: python3\n' >&2
		return 1
	}

	exec python3 "$script_dir/sync_config.py" "$@"
}

main "$@"

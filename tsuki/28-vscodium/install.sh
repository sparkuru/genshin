#!/usr/bin/env bash
set -euo pipefail

main() {
	local here driver action=install arg
	local -a args=()
	here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
	case $(uname -s) in
	Linux) driver=unix-vscodium.sh ;;
	Darwin) driver=mac-vscodium.sh ;;
	*)
		printf 'Use windows-vscodium.ps1 on Windows.\n' >&2
		return 1
		;;
	esac
	for arg in "$@"; do
		case $arg in
		--uninstall) action=remove ;;
		-h | --help)
			printf 'Usage: ./install.sh [--archive FILE | --uninstall] [OPTIONS]\n'
			exec bash "$here/$driver" --help
			;;
		*) args+=("$arg") ;;
		esac
	done
	exec bash "$here/$driver" "$action" ${args[@]+"${args[@]}"}
}
main "$@"

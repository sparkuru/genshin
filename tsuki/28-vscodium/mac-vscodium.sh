#!/usr/bin/env bash
set -Eeuo pipefail

readonly SCRIPT_NAME=${0##*/}
readonly STYLE_RESET=$'\033[0m'
readonly STYLE_SUCCESS=$'\033[0;32m'
readonly STYLE_WARNING=$'\033[1;33m'
readonly STYLE_ERROR=$'\033[1;31m'

work_dir=''
staged_file=''
backup_dir=''
force=false

print_line() {
	local stream=$1 style=$2 message=$3
	if [[ -t "$stream" && -z ${NO_COLOR:-} ]]; then
		printf '%s%s%s\n' "$style" "$message" "$STYLE_RESET" >&"$stream"
	else
		printf '%s\n' "$message" >&"$stream"
	fi
}

die() {
	print_line 2 "$STYLE_ERROR" "Error: $*"
	exit 1
}

warn() {
	print_line 2 "$STYLE_WARNING" "Warning: $*"
}

usage() {
	cat >&2 <<EOF
Usage: $SCRIPT_NAME local sync [settings|keybindings|extensions] [options]
       $SCRIPT_NAME repo sync [settings|keybindings|extensions] [options]

Copy configuration and synchronize extensions between this repository and macOS.
Omit the target to synchronize all three. Additional installed extensions remain.

Options:
  --force                Back up and replace differing configuration files
  --user-dir DIR         VSCodium User directory
  --extensions-dir DIR   VSCodium extensions directory
  --codium-bin FILE      VSCodium CLI (also configurable with CODIUM_BIN)
  -h, --help             Show this help
EOF
}

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

cleanup() {
	if [[ -n "$staged_file" && -f "$staged_file" ]]; then
		rm -f -- "$staged_file" || warn "could not remove temporary file: $staged_file"
	fi
	if [[ -n "$work_dir" && -d "$work_dir" ]]; then
		rm -f -- "$work_dir/requested.txt" "$work_dir/installed-before.txt" \
			"$work_dir/installed-after.txt" "$work_dir/export.txt" || warn "could not clean temporary files: $work_dir"
		rmdir -- "$work_dir" || warn "could not remove temporary directory: $work_dir"
	fi
}

find_codium() {
	if [[ -z "$codium_bin" ]]; then
		if [[ -x /Applications/VSCodium.app/Contents/Resources/app/bin/codium ]]; then
			codium_bin=/Applications/VSCodium.app/Contents/Resources/app/bin/codium
		elif [[ -x "$HOME/Applications/VSCodium.app/Contents/Resources/app/bin/codium" ]]; then
			codium_bin="$HOME/Applications/VSCodium.app/Contents/Resources/app/bin/codium"
		else
			codium_bin=codium
		fi
	fi
	if [[ "$codium_bin" == */* ]]; then
		[[ -x "$codium_bin" && ! -d "$codium_bin" ]] || die "VSCodium CLI not executable: $codium_bin"
	else
		codium_bin=$(command -v "$codium_bin") || die "VSCodium CLI not found; use --codium-bin or CODIUM_BIN"
	fi
	[[ ! -e "$extensions_dir" || -d "$extensions_dir" ]] || die "extensions path is not a directory: $extensions_dir"
}

run_codium() (
	unset VSCODE_IPC_HOOK_CLI
	"$codium_bin" --extensions-dir "$extensions_dir" "$@"
)

preflight_file() {
	local source_path=$1 target_path=$2
	[[ -f "$source_path" ]] || die "configuration file not found: $source_path"
	[[ ! -d "$target_path" ]] || die "configuration target is a directory: $target_path"
	if [[ -e "$target_path" || -L "$target_path" ]]; then
		if [[ ! -L "$target_path" ]] && cmp -s -- "$source_path" "$target_path"; then
			return 0
		fi
		[[ "$force" == true ]] || die "target already exists: $target_path (use --force to back up and replace it)"
	fi
}

backup_file() {
	local target_path=$1 backup_path
	[[ -e "$target_path" || -L "$target_path" ]] || return 0
	if [[ -z "$backup_dir" ]]; then
		backup_dir=$(mktemp -d "${TMPDIR:-/tmp}/vscodium-backup.XXXXXXXX")
	fi
	backup_path="$backup_dir/${target_path##*/}"
	cp -Pp -- "$target_path" "$backup_path"
	printf 'Backup: %s\n' "$backup_path"
}

sync_file() {
	local source_path=$1 target_path=$2 target_dir
	preflight_file "$source_path" "$target_path"
	if [[ ! -L "$target_path" ]] && cmp -s -- "$source_path" "$target_path"; then
		printf 'Unchanged: %s\n' "$target_path"
		return 0
	fi
	target_dir=${target_path%/*}
	staged_file=$(mktemp "$target_dir/.vscodium-sync.XXXXXXXX")
	cp -Lp -- "$source_path" "$staged_file"
	backup_file "$target_path"
	mv -f -- "$staged_file" "$target_path"
	staged_file=''
	print_line 1 "$STYLE_SUCCESS" "Synchronized: $target_path"
}

prepare_extensions() {
	local extension_id
	find_codium
	work_dir=$(mktemp -d "${TMPDIR:-/tmp}/vscodium-mac.XXXXXXXX")
	run_codium --list-extensions >"$work_dir/installed-before.txt" || die 'could not list installed extensions'
	if [[ "$direction" == repo ]]; then
		LC_ALL=C sort -fu "$work_dir/installed-before.txt" >"$work_dir/export.txt"
		preflight_file "$work_dir/export.txt" "$config_dir/extensions.txt"
		return 0
	fi
	[[ -f "$config_dir/extensions.txt" ]] || die "extension list not found: $config_dir/extensions.txt"
	: >"$work_dir/requested.txt"
	while IFS= read -r extension_id || [[ -n "$extension_id" ]]; do
		extension_id=${extension_id%$'\r'}
		[[ -z "$extension_id" || "$extension_id" == \#* ]] && continue
		[[ "$extension_id" =~ ^[A-Za-z0-9_-]+\.[A-Za-z0-9_.-]+$ ]] || die "invalid extension ID: $extension_id"
		if ! grep -Fxiq -- "$extension_id" "$work_dir/requested.txt"; then
			printf '%s\n' "$extension_id" >>"$work_dir/requested.txt"
		fi
	done <"$config_dir/extensions.txt"
}

sync_extensions() {
	local extension_id install_error=false missing=0 requested=0 existing=0
	local -a install_args=()
	if [[ "$direction" == repo ]]; then
		sync_file "$work_dir/export.txt" "$config_dir/extensions.txt"
		return 0
	fi
	while IFS= read -r extension_id; do
		if grep -Fxiq -- "$extension_id" "$work_dir/installed-before.txt"; then
			existing=$((existing + 1))
			continue
		fi
		install_args+=(--install-extension "$extension_id")
		requested=$((requested + 1))
	done <"$work_dir/requested.txt"
	if [[ "$requested" -gt 0 ]]; then
		printf 'Installing %s missing extensions...\n' "$requested"
		if ! run_codium "${install_args[@]}"; then
			warn 'one or more extension installations failed; checking the result'
			install_error=true
		fi
	fi
	run_codium --list-extensions >"$work_dir/installed-after.txt" || die 'could not verify installed extensions'
	while IFS= read -r extension_id; do
		if ! grep -Fxiq -- "$extension_id" "$work_dir/installed-after.txt"; then
			warn "extension is not installed: $extension_id"
			missing=$((missing + 1))
		fi
	done <"$work_dir/requested.txt"
	printf 'Extensions: %s already installed, %s requested for installation, %s missing\n' "$existing" "$requested" "$missing"
	[[ "$install_error" == false && "$missing" -eq 0 ]] || return 1
}

main() {
	local direction target name source_path target_path config_dir codium_bin user_dir extensions_dir
	local command
	if [[ $# -eq 0 ]]; then
		usage
		return 1
	fi
	case "$1" in
	-h | --help | help) usage; return 0 ;;
	local | repo) direction=$1; shift ;;
	*) die "unknown direction: $1" ;;
	esac
	[[ ${1:-} == sync ]] || die "expected '$direction sync'"
	shift
	target=all
	case "${1:-}" in
	settings | keybindings | extensions) target=$1; shift ;;
	esac
	user_dir="$HOME/Library/Application Support/VSCodium/User"
	extensions_dir="$HOME/.vscode-oss/extensions"
	codium_bin=${CODIUM_BIN:-}
	while [[ $# -gt 0 ]]; do
		case "$1" in
		--force) force=true; shift ;;
		--user-dir | --extensions-dir | --codium-bin)
			[[ $# -ge 2 && -n "$2" && "$2" != --* ]] || die "$1 requires a value"
			case "$1" in
			--user-dir) user_dir=$2 ;;
			--extensions-dir) extensions_dir=$2 ;;
			--codium-bin) codium_bin=$2 ;;
			esac
			shift 2
			;;
		-h | --help) usage; return 0 ;;
		*) die "unknown argument: $1" ;;
		esac
	done
	for command in uname dirname mkdir mktemp cp mv rm rmdir cmp grep sort; do
		require_command "$command"
	done
	[[ $(uname -s) == Darwin ]] || die 'this script supports macOS only'
	config_dir=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)/config
	[[ -d "$config_dir" ]] || die "configuration directory not found: $config_dir"
	trap cleanup EXIT
	for name in settings keybindings; do
		[[ "$target" == all || "$target" == "$name" ]] || continue
		source_path="$config_dir/$name.json"
		target_path="$user_dir/$name.json"
		if [[ "$direction" == repo ]]; then
			source_path="$user_dir/$name.json"
			target_path="$config_dir/$name.json"
		fi
		preflight_file "$source_path" "$target_path"
	done
	if [[ "$target" == all || "$target" == extensions ]]; then
		prepare_extensions
	fi
	if [[ "$direction" == local && "$target" != extensions ]]; then
		mkdir -p -- "$user_dir"
	fi
	for name in settings keybindings; do
		[[ "$target" == all || "$target" == "$name" ]] || continue
		source_path="$config_dir/$name.json"
		target_path="$user_dir/$name.json"
		if [[ "$direction" == repo ]]; then
			source_path="$user_dir/$name.json"
			target_path="$config_dir/$name.json"
		fi
		sync_file "$source_path" "$target_path"
	done
	if [[ "$target" == all || "$target" == extensions ]]; then
		sync_extensions
	fi
}

main "$@"

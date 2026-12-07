#!/usr/bin/env bash
set -Eeuo pipefail

readonly SCRIPT_NAME="${0##*/}"
# Keep machine-specific variables here; source assignments for them are skipped.
readonly -a UNSYNCED_VARIABLES=(
	OPENCODE_API_KEY
	OPENAI_API_KEY
)
readonly STYLE_RESET=$'\033[0m'
readonly STYLE_TITLE=$'\033[1;36m'
readonly STYLE_INFO=$'\033[0;36m'
readonly STYLE_SUCCESS=$'\033[0;32m'
readonly STYLE_WARNING=$'\033[1;33m'
readonly STYLE_ERROR=$'\033[1;31m'

temp_dir=""
staged_path=""

color_text() {
	local style=$1 text=$2
	if [[ -n "${NO_COLOR:-}" || ! -t 1 ]]; then
		printf '%s' "$text"
	else
		printf '%s%s%s' "$style" "$text" "$STYLE_RESET"
	fi
}

print_colored_line() {
	color_text "$1" "$2"
	printf '\n'
}

print_opencode_status() {
	local version_dir=$1 command_name command_path version
	local found_cli=false unverified_path=""
	local version_pattern='(^|[[:space:]])([vV]?2([.][0-9]+){1,2}([-+][[:alnum:].+-]+)?)([[:space:]]|$)'
	local any_version_pattern='(^|[[:space:]])[vV]?[0-9]+[.][0-9]+'

	mkdir -p -- "$version_dir/config" "$version_dir/data" "$version_dir/cache" "$version_dir/state"
	for command_name in opencode2 opencode; do
		command_path=$(type -P "$command_name") || continue
		found_cli=true
		if ! version=$(XDG_CONFIG_HOME="$version_dir/config" \
			XDG_DATA_HOME="$version_dir/data" \
			XDG_CACHE_HOME="$version_dir/cache" \
			XDG_STATE_HOME="$version_dir/state" \
			"$command_path" --version 2>/dev/null); then
			[[ -n "$unverified_path" ]] || unverified_path=$command_path
			continue
		fi
		if [[ "$version" =~ $version_pattern ]]; then
			print_colored_line "$STYLE_SUCCESS" "OpenCode 2 detected: $command_path (${BASH_REMATCH[2]})"
			return 0
		fi
		if [[ ! "$version" =~ $any_version_pattern && -z "$unverified_path" ]]; then
			unverified_path=$command_path
		fi
	done

	if [[ -n "$unverified_path" ]]; then
		print_colored_line "$STYLE_WARNING" "OpenCode found at $unverified_path, but its version could not be verified."
	elif [[ "$found_cli" == true ]]; then
		print_colored_line "$STYLE_WARNING" 'OpenCode 2 not found on PATH; another OpenCode version is installed.'
	else
		print_colored_line "$STYLE_WARNING" 'OpenCode 2 not found on PATH.'
	fi
}

print_setup_notice() {
	print_colored_line "$STYLE_TITLE" 'Setup requirements:'
	cat <<'SETUP'
In OpenCode Console, open Keys and create a service account API key with
Inference only permission for a workspace subscribed to Go:
https://opencode.ai/console
SETUP
	print_colored_line "$STYLE_INFO" "Save the key as OPENCODE_API_KEY in $1 before syncing."
}

usage() {
	print_colored_line "$STYLE_TITLE" "Usage: $SCRIPT_NAME [--dry-run] [--target-file PATH]" >&2
	cat >&2 <<'USAGE'

Sync agent-envs to ~/.config/.agent-envs, replacing shared configuration and
preserving machine-local single-line assignments listed in UNSYNCED_VARIABLES
at the top of this script (including OPENCODE_API_KEY). Source assignments for
these variables are excluded. The current process environment is not copied.

  --dry-run          Show the planned change without writing files.
  --target-file PATH Override the destination with an absolute file path.
  --help, -h         Show this help.

Local assignments are loaded before shared configuration so it can use them.
OPENCODE_API_KEY supplies ANTHROPIC_AUTH_TOKEN for Claude Code.
Use a Console service account key; OpenCode V2 OAuth login is not an API key.
Other local code and settings are replaced. Changed destinations are backed up
before writing; the resulting file has mode 600. Multiline credentials are not supported.
USAGE
	print_setup_notice "${HOME:?HOME is not set}/.config/.agent-envs" >&2
}

die() {
	print_colored_line "$STYLE_ERROR" "Error: $*" >&2
	exit 1
}

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

cleanup() {
	[[ -z "$staged_path" || ! -f "$staged_path" ]] || rm -f -- "$staged_path"
	case "$temp_dir" in
	"${TMPDIR:-/tmp}"/agent-envs-sync.*)
		[[ ! -d "$temp_dir" ]] || rm -rf -- "$temp_dir"
		;;
	esac
}

select_env_lines() {
	local input_path=$1 output_path=$2 mode=$3 preserved_names=$4
	awk -v preserved_names="$preserved_names" -v mode="$mode" '
        BEGIN {
            count = split(preserved_names, names, ",")
            for (i = 1; i <= count; i++) preserve[names[i]] = 1
        }
        {
            line = $0
            sub(/^[ \t]*/, "", line)
            sub(/^export[ \t]+/, "", line)
            name = ""
            if (line ~ /^[A-Za-z_][A-Za-z0-9_]*=/) {
                name = line
                sub(/=.*/, "", name)
            }
            if (mode == "all") {
                if (name != "") print
                next
            }
            if (mode == "shared") {
                if (!(name in preserve)) print
                next
            }
            if (!(name in preserve)) next
            if ($0 ~ /\\$/) {
                printf "Error: multiline local assignment for %s is unsupported\n", name > "/dev/stderr"
                exit 1
            }
            print
        }
    ' "$input_path" >"$output_path"
}

main() {
	local dry_run=false preserved_names="" variable_name
	for variable_name in "${UNSYNCED_VARIABLES[@]}"; do
		[[ "$variable_name" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || die "invalid name in UNSYNCED_VARIABLES"
		preserved_names+="${preserved_names:+,}$variable_name"
	done
	local target_path="${HOME:?HOME is not set}/.config/.agent-envs"
	while [[ $# -gt 0 ]]; do
		case "$1" in
		--dry-run) dry_run=true ;;
		--target-file)
			[[ $# -ge 2 && -n "$2" ]] || die "--target-file requires a path"
			target_path=$2
			shift
			;;
		--help | -h)
			usage
			return 0
			;;
		*) die "unknown option: $1 (see --help)" ;;
		esac
		shift
	done

	local command_name
	for command_name in awk bash cat chmod cmp cp dirname mkdir mktemp mv rm; do
		require_command "$command_name"
	done
	local script_dir source_path target_dir
	script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
	source_path="$script_dir/agent-envs"
	[[ -f "$source_path" ]] || die "source file not found: $source_path"
	[[ "$target_path" == /* && "$target_path" != */ ]] || die "target must be an absolute file path"
	[[ ! -e "$target_path" || -f "$target_path" ]] || die "target is not a regular file: $target_path"
	[[ ! -L "$target_path" || -f "$target_path" ]] || die "target is a broken symlink: $target_path"
	[[ ! "$source_path" -ef "$target_path" ]] || die "target must differ from the source file"
	# Syntax checks must not echo credential-bearing source lines on failure.
	bash -n "$source_path" 2>/dev/null || die "source shell syntax is invalid"
	umask 077
	temp_dir=$(mktemp -d "${TMPDIR:-/tmp}/agent-envs-sync.XXXXXXXXXX")
	trap cleanup EXIT
	print_opencode_status "$temp_dir"
	print_setup_notice "$target_path"
	: >"$temp_dir/local-envs"
	if [[ -f "$target_path" ]]; then
		select_env_lines "$target_path" "$temp_dir/local-envs" all "$preserved_names"
	fi
	select_env_lines "$temp_dir/local-envs" "$temp_dir/local-credentials" local "$preserved_names"
	bash -n "$temp_dir/local-credentials" 2>/dev/null || die "local credentials must use complete single-line assignments"
	select_env_lines "$source_path" "$temp_dir/shared-envs" shared "$preserved_names"
	: >"$temp_dir/agent-envs"
	if [[ -s "$temp_dir/local-credentials" ]]; then
		cat -- "$temp_dir/local-credentials" >>"$temp_dir/agent-envs"
		printf '\n' >>"$temp_dir/agent-envs"
	fi
	cat -- "$temp_dir/shared-envs" >>"$temp_dir/agent-envs"
	bash -n "$temp_dir/agent-envs" 2>/dev/null || die "merged shell syntax is invalid"
	if [[ -f "$target_path" && ! -L "$target_path" ]] && cmp -s -- "$temp_dir/agent-envs" "$target_path"; then
		[[ "$dry_run" == true ]] || chmod 600 -- "$target_path"
		print_colored_line "$STYLE_SUCCESS" 'Agent environment configuration is already synced.'
		return 0
	fi
	print_colored_line "$STYLE_INFO" "Sync shared configuration and preserve local credentials: $target_path"
	[[ "$dry_run" != true ]] || return 0

	target_dir=$(dirname -- "$target_path")
	mkdir -p -- "$target_dir"
	local backup_path
	if [[ -f "$target_path" ]]; then
		backup_path=$(mktemp "${TMPDIR:-/tmp}/${target_path##*/}.backup.XXXXXXXXXX")
		cp -- "$target_path" "$backup_path"
		chmod 600 -- "$backup_path"
		print_colored_line "$STYLE_INFO" "Backup: $backup_path"
	fi
	staged_path=$(mktemp "$target_dir/.agent-envs-sync.XXXXXXXXXX")
	cp -- "$temp_dir/agent-envs" "$staged_path"
	chmod 600 -- "$staged_path"
	mv -f -- "$staged_path" "$target_path"
	staged_path=""
	print_colored_line "$STYLE_SUCCESS" "Synced agent environment configuration to $target_path"
}

main "$@"

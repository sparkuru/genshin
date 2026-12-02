#!/usr/bin/env bash
set -Eeuo pipefail

readonly SCRIPT_NAME="${0##*/}"
readonly STYLE_RESET=$'\033[0m'
readonly STYLE_SUCCESS=$'\033[0;32m'
readonly STYLE_ERROR=$'\033[1;31m'
readonly STYLE_TITLE=$'\033[1;36m'

temp_dir=""
cli_stage=""

cleanup() {
	case "$cli_stage" in
	*/.opencode-cli-stage.*)
		[[ ! -e "$cli_stage" && ! -L "$cli_stage" ]] || rm -f -- "$cli_stage"
		;;
	esac
	case "$temp_dir" in
	"${TMPDIR:-/tmp}"/opencode-sync.*)
		[[ ! -d "$temp_dir" ]] || rm -rf -- "$temp_dir"
		;;
	esac
}

color_text() {
	local style=$1
	local text=$2

	if [[ -n "${NO_COLOR:-}" || ! -t 1 ]]; then
		printf '%s' "$text"
	else
		printf '%s%s%s' "$style" "$text" "$STYLE_RESET"
	fi
}

usage() {
	printf '%s\n' "$(color_text "$STYLE_TITLE" "Usage: $SCRIPT_NAME [--force] [--dry-run] [--only-cli] [--target-dir DIR]")" >&2
	cat >&2 <<'USAGE'

Copy repository-owned opencode.jsonc and tui.json, merge managed settings from
sync.config.json into cli.json, and link AGENTS.md and agents/sub_agent.md
into the global OpenCode configuration directory.

  --force           Back up and replace conflicting whole-file targets.
  --dry-run         Show planned changes without writing files.
  --only-cli        Sync only the OpenCode 2.x CLI keybindings.
  --target-dir DIR  Override ${XDG_CONFIG_HOME:-$HOME/.config}/opencode.
  --help, -h        Show this help.

Existing opencode.json, tui.jsonc, other agents, plugins, dependency files,
skills, credentials, and runtime data are left in place. OpenCode 2.x uses
cli.json for terminal settings; project-local tui.json files do not apply.
The CLI merge preserves unrelated settings and automatically backs up changes.
Whole-file conflicts require --force and are backed up before replacement.
USAGE
}

die() {
	printf '%s\n' "$(color_text "$STYLE_ERROR" "Error: $*")" >&2
	exit 1
}

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

is_current() {
	local source_path=$1
	local target_path=$2
	if [[ "$source_path" == "$script_dir/"*.json* ]]; then
		[[ -f "$target_path" && ! -L "$target_path" ]] && cmp -s -- "$source_path" "$target_path"
	else
		[[ -L "$target_path" && "$(readlink -- "$target_path")" == "$source_path" ]]
	fi
}

cli_matches_snapshot() {
	local target_path=$1
	[[ -f "$target_path" && ! -L "$target_path" ]] && cmp -s -- "$target_path" "$temp_dir/cli.snapshot"
}

main() {
	local force=false dry_run=false only_cli=false
	local script_dir target_dir
	target_dir="${XDG_CONFIG_HOME:-${HOME:?HOME is not set}/.config}/opencode"

	while [[ $# -gt 0 ]]; do
		case "$1" in
		--force) force=true ;;
		--dry-run) dry_run=true ;;
		--only-cli) only_cli=true ;;
		--target-dir)
			[[ $# -ge 2 && -n "$2" ]] || die "--target-dir requires a directory"
			target_dir=$2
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
	for command_name in cat cmp cp dirname jq ln mkdir mktemp mv readlink rm; do
		require_command "$command_name"
	done
	script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
	[[ "$target_dir" == /* && "$target_dir" != / ]] || die "target directory must be an absolute path other than /"
	[[ ! -e "$target_dir" || -d "$target_dir" ]] || die "target is not a directory: $target_dir"
	if [[ -d "$target_dir" ]]; then
		target_dir=$(cd -- "$target_dir" && pwd -P)
	fi
	[[ "$target_dir" != "$script_dir" ]] || die "target directory must differ from the source directory"
	if [[ "$only_cli" != true ]]; then
		[[ ! -e "$target_dir/agents" || -d "$target_dir/agents" ]] || die "agents target is not a directory"
		[[ ! -L "$target_dir/agents" ]] || die "refusing to write through an agents directory symlink"
	fi

	local -a source_paths=(
		"$script_dir/opencode.jsonc"
		"$script_dir/tui.json"
		"$script_dir/agents.md"
		"$script_dir/agents/sub_agent.md"
		"$script_dir/sync.config.json"
	)
	local -a target_names=(opencode.jsonc tui.json AGENTS.md agents/sub_agent.md cli.json)
	if [[ "$only_cli" == true ]]; then
		source_paths=("$script_dir/sync.config.json")
		target_names=(cli.json)
	fi
	local -a pending_indices=()
	local index source_path target_path
	local conflicts=false backup_required=false cli_pending=false cli_exists=false

	[[ -f "$script_dir/sync.config.json" ]] || die "CLI configuration source not found"
	[[ ! -d "$target_dir/cli.json" ]] || die "managed target is a directory: $target_dir/cli.json"
	[[ ! -L "$target_dir/cli.json" ]] || die "refusing to replace a CLI configuration symlink"
	umask 077
	temp_dir=$(mktemp -d "${TMPDIR:-/tmp}/opencode-sync.XXXXXXXXXX")
	trap cleanup EXIT
	if [[ -f "$target_dir/cli.json" ]]; then
		cli_exists=true
		cp -p -- "$target_dir/cli.json" "$temp_dir/cli.snapshot"
		jq -S -s 'if length == 1 then .[0] else error("expected one JSON document") end' "$temp_dir/cli.snapshot" >"$temp_dir/cli.previous.json" || die "invalid CLI configuration: $target_dir/cli.json"
	else
		printf '{}\n' >"$temp_dir/cli.previous.json"
	fi
	jq -S --argjson exists "$cli_exists" --slurpfile manifest "$script_dir/sync.config.json" '
		def merge($base; $managed):
		  reduce ($managed | keys_unsorted[]) as $key ($base;
		    if ($managed[$key] | type) == "object" and ($managed[$key] | length) > 0 then
		      if .[$key] != null and (.[$key] | type) != "object" then error("managed object conflicts with existing value: " + $key)
		      else .[$key] = merge((.[$key] // {}); $managed[$key]) end
		    else .[$key] = $managed[$key] end);
		if ($manifest | length) != 1 or ($manifest[0].profiles["cli.json"].defaults | type) != "object" or ($manifest[0].profiles["cli.json"].managed | type) != "object" then error("invalid CLI profile") else . end
		| if type != "object" then error("CLI configuration must be an object") else . end
		| $manifest[0].profiles["cli.json"] as $profile
		| (if $exists then . else $profile.defaults end) as $initial
		| merge($initial; $profile.managed)
	' "$temp_dir/cli.previous.json" >"$temp_dir/cli.json" || die "cannot merge CLI keybindings"

	for index in "${!source_paths[@]}"; do
		source_path=${source_paths[$index]}
		target_path="$target_dir/${target_names[$index]}"
		[[ -f "$source_path" ]] || die "source file not found: $source_path"
		[[ ! -d "$target_path" ]] || die "managed target is a directory: $target_path"
		[[ ! -e "$target_path" || -f "$target_path" || -L "$target_path" ]] || die "unsupported managed target: $target_path"
		if [[ "${target_names[$index]}" == cli.json && -f "$target_path" && ! -L "$target_path" ]] && cmp -s -- "$temp_dir/cli.previous.json" "$temp_dir/cli.json"; then
			continue
		fi
		if [[ "${target_names[$index]}" != cli.json ]] && is_current "$source_path" "$target_path"; then
			continue
		fi
		pending_indices+=("$index")
		if [[ "${target_names[$index]}" == cli.json ]]; then
			cli_pending=true
		fi
		if [[ -e "$target_path" || -L "$target_path" ]]; then
			backup_required=true
			if [[ "${target_names[$index]}" == cli.json ]]; then
				printf 'Update managed settings (backup first): %s\n' "$target_path"
			else
				conflicts=true
				printf 'Replace (backup first): %s\n' "$target_path"
			fi
		else
			printf 'Create: %s\n' "$target_path"
		fi
	done

	if [[ "$dry_run" == true ]]; then
		return 0
	fi
	[[ "$conflicts" != true || "$force" == true ]] || die "managed files conflict; rerun with --force to back them up and replace them"
	if [[ ${#pending_indices[@]} -eq 0 ]]; then
		printf '%s\n' "$(color_text "$STYLE_SUCCESS" 'OpenCode configuration is already synced.')"
		return 0
	fi
	if [[ "$cli_pending" == true && "$cli_exists" == true ]]; then
		cli_matches_snapshot "$target_dir/cli.json" || die "CLI configuration changed during sync"
	elif [[ "$cli_pending" == true ]]; then
		[[ ! -e "$target_dir/cli.json" && ! -L "$target_dir/cli.json" ]] || die "CLI configuration appeared during sync"
	fi

	mkdir -p -- "$target_dir"
	if [[ "$only_cli" != true ]]; then
		mkdir -p -- "$target_dir/agents"
	fi
	local backup_dir=""
	if [[ "$backup_required" == true ]]; then
		backup_dir=$(mktemp -d "$target_dir/.opencode-sync-backup.XXXXXXXXXX")
		if [[ "$only_cli" != true ]]; then
			mkdir -- "$backup_dir/agents"
		fi
		for index in "${pending_indices[@]}"; do
			target_path="$target_dir/${target_names[$index]}"
			if [[ -e "$target_path" || -L "$target_path" ]]; then
				cp -Pp -- "$target_path" "$backup_dir/${target_names[$index]}"
			fi
		done
		printf 'Backup: %s\n' "$backup_dir"
	fi

	for index in "${pending_indices[@]}"; do
		source_path=${source_paths[$index]}
		target_path="$target_dir/${target_names[$index]}"
		if [[ "${target_names[$index]}" == cli.json ]]; then
			cli_stage=$(mktemp "$target_dir/.opencode-cli-stage.XXXXXXXXXX")
			if [[ "$cli_exists" == true ]]; then
				cp -p -- "$temp_dir/cli.snapshot" "$cli_stage"
			fi
			cat -- "$temp_dir/cli.json" >"$cli_stage"
			if [[ "$cli_exists" == true ]]; then
				cli_matches_snapshot "$target_path" || die "CLI configuration changed during sync"
			else
				[[ ! -e "$target_path" && ! -L "$target_path" ]] || die "CLI configuration appeared during sync"
			fi
			mv -f -- "$cli_stage" "$target_path"
			cli_stage=""
		elif [[ "$source_path" == "$script_dir/"*.json* ]]; then
			# Replace the path rather than following an existing symlink.
			cp -- "$source_path" "$temp_dir/${target_names[$index]}"
			mv -f -- "$temp_dir/${target_names[$index]}" "$target_path"
		else
			ln -sfn -- "$source_path" "$target_path"
		fi
	done
	printf '%s\n' "$(color_text "$STYLE_SUCCESS" "Synced OpenCode configuration to $target_dir")"
}

main "$@"

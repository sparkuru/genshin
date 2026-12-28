#!/usr/bin/env bash
set -Eeuo pipefail

# Standalone installer UI. See spec/installer/DESIGN.md.
ui_init() {
	ui_accent='' ui_strong='' ui_muted='' ui_green='' ui_yellow='' ui_red='' ui_reset=''
	ui_menu=false ui_compact=false
	local rows cols
	if [[ -t 1 ]] && read -r rows cols < <(stty size 2>/dev/null); then
		if ((cols > 0 && cols < 56)); then ui_compact=true; fi
		if ((cols >= 32 && rows >= 6)); then ui_menu=true; fi
	fi
	if [[ ! -t 0 || ! -t 1 || ${TERM:-dumb} == dumb || ${NO_COLOR+x} ]]; then
		ui_menu=false
		return 0
	fi
	ui_accent=$'\e[36m' ui_strong=$'\e[1m' ui_muted=$'\e[2m' ui_reset=$'\e[0m'
	ui_green=$'\e[32m' ui_yellow=$'\e[33m' ui_red=$'\e[31m'
}
ui_title() { printf '\n%s%s%s %s·%s %s%s%s\n' "$ui_accent" "$1" "$ui_reset" "$ui_muted" "$ui_reset" "$ui_strong" "$2" "$ui_reset"; }
ui_heading() { printf '\n%s%s%s\n' "$ui_strong" "$1" "$ui_reset"; }
ui_row() {
	local value=$2
	case $value in "$HOME"/*) value=\~"/${value#"$HOME"/}" ;; esac
	if "$ui_compact"; then
		printf '  %s%s%s\n    %s\n' "${3-$ui_accent}" "$1" "$ui_reset" "$value"
	else
		printf '  %s%-17s%s  %s\n' "${3-$ui_accent}" "$1" "$ui_reset" "$value"
	fi
}
ui_change() {
	local tone=$ui_accent
	case $1 in
	replace | remove) tone=$ui_yellow ;;
	keep) tone=$ui_muted ;;
	esac
	ui_row "$1 $2" "$3" "$tone"
}
ui_ok() { printf '%s✓%s %s\n' "$ui_green" "$ui_reset" "$*"; }
ui_diag() {
	local color=$1 end=$ui_reset
	if [[ ! -t 2 ]]; then color='' end=''; fi
	printf '%s%s%s %s\n' "$color" "$2" "$end" "$3" >&2
}
ui_warn() { ui_diag "$ui_yellow" '!' "$*"; }
ui_error() { ui_diag "$ui_red" '✗' "$*"; }
ui_cancel() {
	ui_diag "$ui_muted" '○' 'Cancelled'
	exit 1
}
ui_ask() {
	printf '%s%s%s %s%s%s ' "$ui_strong" "$1" "$ui_reset" "$ui_accent" "$2" "$ui_reset"
	IFS= read -r ui_answer || {
		ui_error 'Input required. Use --yes for unattended operation.'
		exit 1
	}
	if [[ ! -t 0 ]]; then printf '\n'; fi
}
ui_confirm() {
	printf '\n'
	if [[ $1 != true ]]; then
		ui_ask 'Confirm changes?' '[y/N]'
		case $ui_answer in y | Y | [Yy][Ee][Ss]) ;; *) ui_cancel ;; esac
	fi
}
ui_location() {
	local slug=$1 exact=$2 parent=$3 fallback=$4 yes_mode=$5 removing=$6
	local choice=1 key seq dir
	if [[ -n $exact && -n $parent ]]; then
		ui_error 'Choose either --path or --dir.'
		exit 2
	fi
	if [[ -z $exact && -z $parent ]]; then
		if [[ $yes_mode != true && $removing != true && -t 0 && -t 1 ]]; then
			printf '  Install into <directory>/%s\n' "$slug"
			ui_ask '  Parent directory' "[Enter for $fallback]"
			parent=$ui_answer
		fi
		if [[ ! $parent ]]; then exact=$fallback; fi
	fi
	dir=${exact:-$parent}
	if [[ ! $dir || $dir =~ [[:cntrl:]] ]]; then
		ui_error 'Invalid directory.'
		exit 2
	fi
	case $dir in '~') dir=$HOME ;; \~/*) dir=$HOME/${dir:2} ;; /*) ;; *) dir=$PWD/$dir ;; esac
	while [[ $dir != / && ($dir == */ || $dir == */.) ]]; do
		dir=${dir%/.}
		dir=${dir%/}
	done
	ui_root=${dir:-/}
	if [[ ! $exact ]]; then
		ui_root=${dir%/}/$slug
		if [[ ${dir##*/} == "$slug" && $yes_mode != true && $removing != true ]]; then
			ui_heading 'Install location'
			printf '  The directory already ends in %s. Choose the final location.\n\n' "$slug"
			printf '  %s1.%s %s %s(default)%s\n  %s2.%s %s\n' "$ui_accent" "$ui_reset" "$dir" "$ui_muted" "$ui_reset" "$ui_accent" "$ui_reset" "$ui_root"
			if "$ui_menu"; then
				printf '\n  %s↑↓ move   Enter accept   Esc cancel%s\n' "$ui_muted" "$ui_reset"
				while :; do
					if [[ $choice == 1 ]]; then
						printf '\r  %s❯ 1 Direct%s   2 Nested ' "$ui_accent" "$ui_reset"
					else
						printf '\r    1 Direct %s❯ 2 Nested%s' "$ui_accent" "$ui_reset"
					fi
					IFS= read -rsn1 key || {
						printf '\n'
						ui_cancel
					}
					case $key in
					'') break ;;
					1 | 2) choice=$key ;;
					$'\e')
						IFS= read -rsn2 -t 1 seq || {
							printf '\n'
							ui_cancel
						}
						case $seq in '[A' | '[B' | OA | OB) choice=$((3 - choice)) ;; *) ui_cancel ;; esac
						;;
					*) ui_cancel ;;
					esac
				done
				printf '\n'
			else
				ui_ask '  Choice' '[1/2, default 1]'
				case $ui_answer in '' | 1) ;; 2) choice=2 ;; *)
					ui_error 'Choose 1 or 2.'
					exit 2
					;;
				esac
			fi
			if [[ $choice == 1 ]]; then ui_root=$dir; fi
		fi
	fi
	if [[ $ui_root == / || $ui_root == "$HOME" ]]; then
		ui_error 'Unsafe installation directory.'
		exit 1
	fi
}
# End standalone installer UI.

usage() {
	ui_title VSCodium help
	ui_heading Usage
	ui_row install '--archive FILE [--path DIR | --dir PARENT] [--force] [--yes]'
	ui_row remove '[--path DIR | --dir PARENT] [--yes]'
	ui_row 'local sync' '[settings|keybindings|extensions]   Repository -> local'
	ui_row 'repo sync' '[settings|keybindings|extensions]   Local -> repository'
	ui_row 'update extensions' '[--check] [--extensions-dir DIR]'
}

# Keep command state and EXIT traps local to each invocation.
install_application() (
set -Eeuo pipefail

archive_path=''
install_dir=''
parent_dir=''
yes=false
force=false
uninstall=false
tmp_dir=''
new_cmd=false
new_app=false
committed=false

usage() {
	ui_title VSCodium help
	ui_heading Usage
	ui_row install '--archive FILE [--path DIR | --dir PARENT] [--force] [--yes]'
	ui_row remove '[--path DIR | --dir PARENT] [--yes]'
	ui_heading Options
	ui_row '--archive FILE' 'Trusted VSCodium Linux tar.gz package'
	ui_row '--path DIR' 'Exact installation directory'
	ui_row '--dir PARENT' 'Append vscodium to this directory'
	ui_row '--force' 'Replace a verified installation'
	ui_row '--yes' 'Skip prompts and use --dir literally as a parent'
}

die() { ui_error "$*"; exit 1; }

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

# shellcheck disable=SC2317 # Invoked indirectly by the EXIT trap in this subshell.
cleanup() {
	if [[ -n "$tmp_dir" && -d "$tmp_dir" ]]; then
		if ! "$committed"; then
			if "$new_cmd" && is_managed_link "$HOME/.local/bin/codium" "$install_dir/bin/codium"; then
				unlink "$HOME/.local/bin/codium" || ui_warn 'Check the codium command link.'
			fi
			if "$new_app"; then
				mv -T -- "$install_dir" "$tmp_dir/failed" || { ui_warn "Recovery files kept in $tmp_dir"; return 1; }
			fi
			if [[ -d $tmp_dir/old ]]; then
				mv -T -- "$tmp_dir/old" "$install_dir" || { ui_warn "Recovery files kept in $tmp_dir"; return 1; }
			fi
		fi
		rm -rf -- "$tmp_dir"
	fi
}

parse_arguments() {
	while [[ $# -gt 0 ]]; do
		case "$1" in
		--archive)
			[[ $# -ge 2 ]] || die '--archive requires a file'
			[[ -z "$archive_path" ]] || die '--archive may only be specified once'
			archive_path=$2
			shift 2
			;;
		--path | --dir)
			[[ $# -ge 2 && -n $2 && $2 != -* && -z $install_dir && -z $parent_dir ]] || { ui_error 'Specify one location with a value.'; exit 2; }
			if [[ $1 == --path ]]; then install_dir=$2; else parent_dir=$2; fi
			shift 2
			;;
		--yes) yes=true; shift ;;
		--force)
			force=true
			shift
			;;
		--uninstall)
			uninstall=true
			shift
			;;
		--help | -h)
			usage
			exit 0
			;;
		*)
			die "unknown argument: $1"
			;;
		esac
	done

	[[ "$uninstall" == false || "$force" == false ]] || die '--force cannot be used with --uninstall'
	[[ "$uninstall" == true || -n "$archive_path" ]] || die 'an archive is required; pass --archive <archive.tar.gz>'
}

resolve_paths() {
	local action=install linked
	if "$uninstall"; then action=uninstall; fi
	ui_title VSCodium "$action"
	if [[ -z $install_dir && -z $parent_dir && -L $HOME/.local/bin/codium ]]; then
		linked=$(readlink -- "$HOME/.local/bin/codium")
		if [[ $linked == /*/bin/codium && -x ${linked%/bin/codium}/codium ]]; then install_dir=${linked%/bin/codium}; fi
	fi
	ui_location vscodium "$install_dir" "$parent_dir" "$HOME/cargo/bin/vscodium" "$yes" "$uninstall"
	install_dir=$(realpath -ms -- "$ui_root")
	[[ $(realpath -m -- "$install_dir") == "$install_dir" ]] || die "Use a physical installation path."
	[[ $install_dir != / && $install_dir != "$HOME" && ! -L $install_dir ]] || die 'Unsafe installation directory'
	if [[ -n $archive_path && $archive_path != /* ]]; then archive_path=$PWD/$archive_path; fi
}

is_managed_link() {
	local bin_link=$1
	local executable=$2

	[[ -L "$bin_link" ]] && [[ "$(readlink -- "$bin_link")" == "$executable" ]]
}

is_managed_desktop_entry() {
	local file=$1 executable=$2 icon=$install_dir/resources/app/resources/linux/code.png
	[[ -f $file && ! -L $file ]] || return 1
	[[ -f $icon ]] || icon=vscodium
	cmp -s "$file" <(write_desktop_entry /dev/stdout "$executable" "$icon")
}

write_desktop_entry() {
	local desktop_file=$1
	local executable=$2
	local icon=$3
	if [[ $executable == *' '* ]]; then executable="\"$executable\""; fi

	cat >"$desktop_file" <<EOF
[Desktop Entry]
Name=VSCodium
Comment=Code editing. Redefined.
GenericName=Text Editor
Exec=$executable %F
Icon=$icon
Type=Application
Terminal=false
Categories=Utility;TextEditor;Development;IDE;
MimeType=text/plain;inode/directory;
StartupWMClass=VSCodium
X-VSCodium-Installed-By=unix-vscodium.sh
EOF
}

plan_vscodium() {
	local bin_link=$1 desktop_file=$2
	program_action=create
	link_action=create
	desktop_action=create
	if [[ -e $install_dir || -L $install_dir ]]; then
		[[ -d $install_dir && ! -L $install_dir ]] || die "Not an application directory: $install_dir"
		if [[ -n $(ls -A -- "$install_dir") ]]; then
			[[ -x $install_dir/codium && -x $install_dir/bin/codium ]] || die "Unmanaged directory: $install_dir"
			if ! grep -qsFx vscodium-v1 "$install_dir/.vscodium-install"; then
				if ! is_managed_link "$bin_link" "$install_dir/bin/codium" ||
					! grep -qsE '^X-VSCodium-Installed-By=(unix|install)-vscodium.sh$' "$desktop_file"; then
					die "Cannot verify VSCodium ownership: $install_dir"
				fi
			fi
			[[ ! -e $install_dir/data && ! -L $install_dir/data ]] || die "Move portable user data aside first: $install_dir/data"
			program_action=replace
		fi
	fi
	if "$uninstall"; then
		[[ $program_action == replace ]] || die "VSCodium not found: $install_dir"
		program_action=remove
		link_action=keep
		desktop_action=keep
	else
		[[ -f $archive_path ]] || die "Archive not found: $archive_path"
		[[ $program_action == create || $force == true ]] || die 'Use --force to replace this installation.'
	fi
	if [[ -e $bin_link || -L $bin_link ]]; then
		if is_managed_link "$bin_link" "$install_dir/bin/codium"; then
			link_action=keep
			if "$uninstall"; then link_action=remove; fi
		elif ! "$uninstall"; then
			die "Existing command belongs to another installation: $bin_link"
		fi
	fi
	if [[ -e $desktop_file || -L $desktop_file ]]; then
		if is_managed_desktop_entry "$desktop_file" "$install_dir/codium"; then
			desktop_action=$program_action
		else
			desktop_action=keep
		fi
	fi
}

review_vscodium() {
	local bin_link=$1 desktop_file=$2 plan
	plan_vscodium "$bin_link" "$desktop_file"
	plan="$program_action $link_action $desktop_action"
	ui_heading Changes
	if ! "$uninstall"; then ui_row Archive "$archive_path"; fi
	ui_change "$program_action" program "$install_dir"
	ui_change "$link_action" command "$bin_link"
	ui_change "$desktop_action" desktop "$desktop_file"
	ui_change keep data 'Settings and extensions'
	ui_confirm "$yes"
	plan_vscodium "$bin_link" "$desktop_file"
	[[ $plan == "$program_action $link_action $desktop_action" ]] || die 'Installation changed. Review it again.'
}

uninstall_vscodium() {
	local bin_link=$1 desktop_file=$2
	if [[ $link_action == remove ]]; then rm -- "$bin_link"; fi
	if [[ $desktop_action == remove ]]; then rm -- "$desktop_file"; fi
	rm -rf -- "${install_dir:?}"
	ui_ok 'VSCodium uninstalled'
}

install_vscodium() {
	local bin_dir=$1 bin_link=$2 desktop_dir=$3 desktop_file=$4 staging_dir icon
	mkdir -p -- "$(dirname -- "$install_dir")"
	tmp_dir=$(mktemp -d "$(dirname -- "$install_dir")/.vscodium-install.XXXXXXXX")
	trap cleanup EXIT
	staging_dir="$tmp_dir/app"
	mkdir -- "$staging_dir"
	tar -xzf "$archive_path" -C "$staging_dir"
	[[ -x "$staging_dir/codium" ]] || die 'The archive does not contain the VSCodium desktop executable'
	[[ -x "$staging_dir/bin/codium" ]] || die 'The archive does not contain the VSCodium CLI executable'
	[[ ! -e $staging_dir/.vscodium-install && ! -L $staging_dir/.vscodium-install ]] || die 'Unexpected installation record in archive.'
	printf '%s\n' 'vscodium-v1' >"$staging_dir/.vscodium-install"
	mkdir -p -- "$bin_dir" "$desktop_dir"
	if [[ $program_action == replace ]]; then
		mv -T -- "$install_dir" "$tmp_dir/old"
	fi
	mv -T -- "$staging_dir" "$install_dir"
	new_app=true
	if [[ $link_action == create ]]; then
		ln -sT -- "$install_dir/bin/codium" "$bin_link"
		new_cmd=true
	fi
	icon="$install_dir/resources/app/resources/linux/code.png"
	[[ -f "$icon" ]] || icon='vscodium'
	if [[ $desktop_action != keep ]]; then
		write_desktop_entry "$tmp_dir/desktop" "$install_dir/codium" "$icon"
		mv -T -- "$tmp_dir/desktop" "$desktop_file"
	fi
	committed=true
	ui_ok 'VSCodium installed'
	ui_row Run "$bin_link --version"
}

main() {
	local bin_dir bin_link desktop_dir desktop_file program_action link_action desktop_action

	parse_arguments "$@"
	resolve_paths
	[[ "$(uname -s)" == 'Linux' ]] || die 'this installer supports Linux only'
	require_command mkdir
	require_command tar
	require_command mktemp
	require_command mv
	require_command ln
	require_command rm
	require_command readlink
	require_command realpath
	require_command grep
	require_command cmp
	require_command cat
	require_command dirname

	bin_dir="$HOME/.local/bin"
	bin_link="$bin_dir/codium"
	desktop_dir="$HOME/.local/share/applications"
	desktop_file="$desktop_dir/com.vscodium.codium.desktop"

	review_vscodium "$bin_link" "$desktop_file"
	if [[ "$uninstall" == true ]]; then
		uninstall_vscodium "$bin_link" "$desktop_file"
	else
		install_vscodium "$bin_dir" "$bin_link" "$desktop_dir" "$desktop_file"
	fi
}

main "$@"
)

sync_configuration() (
	set -Eeuo pipefail

	direction=$1
	target=$2
	script_dir=${BASH_SOURCE[0]}
	[[ "$script_dir" == */* ]] || script_dir="./$script_dir"
	script_dir=$(cd -- "${script_dir%/*}" && pwd -P)
	config_dir="$script_dir/config"
	local_dir="${XDG_CONFIG_HOME:-$HOME/.config}/VSCodium/User"
	codium_bin=${CODIUM_BIN:-codium}
	tmp_file=''
	extensions_tmp_file=''
	extension_ids=()

	die() {
		printf 'Error: %s\n' "$*" >&2
		exit 1
	}

	# shellcheck disable=SC2317 # Invoked indirectly by the EXIT trap in this subshell.
	cleanup() {
		if [[ -n "$tmp_file" && -f "$tmp_file" ]]; then
			rm -f -- "$tmp_file"
		fi
		if [[ -n "$extensions_tmp_file" && -f "$extensions_tmp_file" ]]; then
			rm -f -- "$extensions_tmp_file"
		fi
	}

	backup_file() {
		local path=$1
		local backup_path

		if [[ -e "$path" || -L "$path" ]]; then
			backup_path=$(mktemp "/tmp/vscodium-${path##*/}.backup.XXXXXXXX")
			cp -Pp -- "$path" "$backup_path"
			printf 'Backup: %s\n' "$backup_path"
		fi
	}

	replace_file() {
		local source_path=$1
		local target_path=$2

		if [[ ! -L "$target_path" ]] && cmp -s -- "$source_path" "$target_path"; then
			return 0
		fi
		tmp_file=$(mktemp "${TMPDIR:-/tmp}/vscodium-sync.XXXXXXXX")
		cp -Lp -- "$source_path" "$tmp_file"
		backup_file "$target_path"
		mv -fT -- "$tmp_file" "$target_path"
		tmp_file=''
	}

	sync_file() {
		local name=$1
		local repo_path="$config_dir/$name.json"
		local local_path="$local_dir/$name.json"

		if [[ "$direction" == repo ]]; then
			replace_file "$local_path" "$repo_path"
		else
			# Materialize repository links before linking back, including local -> repo reversals.
			if [[ -L "$repo_path" ]]; then
				replace_file "$repo_path" "$repo_path"
			fi
			if [[ "$local_path" -ef "$repo_path" ]]; then
				return 0
			fi
			backup_file "$local_path"
			ln -sfnT -- "$repo_path" "$local_path"
		fi
		printf '%s synchronized to %s\n' "$name" "$direction"
	}

	prepare_extensions() {
		local extension_id
		local list_path="$config_dir/extensions.txt"

		command -v "$codium_bin" >/dev/null 2>&1 || die "VSCodium command not found: $codium_bin"
		[[ ! -d "$list_path" ]] || die "extension list is a directory: $list_path"
		if [[ "$direction" == repo ]]; then
			extensions_tmp_file=$(mktemp "${TMPDIR:-/tmp}/vscodium-extensions.XXXXXXXX")
			"$codium_bin" --list-extensions | LC_ALL=C sort -u >"$extensions_tmp_file"
			list_path=$extensions_tmp_file
		fi
		[[ -f "$list_path" ]] || die "extension list not found: $list_path"
		while IFS= read -r extension_id || [[ -n "$extension_id" ]]; do
			extension_id=${extension_id%$'\r'}
			[[ -z "$extension_id" || "$extension_id" == \#* ]] && continue
			[[ "$extension_id" =~ ^[A-Za-z0-9_-]+\.[A-Za-z0-9_.-]+$ ]] || die "invalid extension ID: $extension_id"
			extension_ids+=("$extension_id")
		done <"$list_path"
	}

	sync_extensions() {
		local extension_id
		local -a unavailable_extensions=()

		if [[ "$direction" == repo ]]; then
			# An empty installed list is valid when local is the source of truth.
			if [[ -L "$config_dir/extensions.txt" ]] || ! cmp -s -- "$extensions_tmp_file" "$config_dir/extensions.txt"; then
				backup_file "$config_dir/extensions.txt"
				mv -fT -- "$extensions_tmp_file" "$config_dir/extensions.txt"
				extensions_tmp_file=''
			fi
			printf 'Extensions synchronized to repository: %s\n' "$config_dir/extensions.txt"
			return 0
		fi

		for extension_id in "${extension_ids[@]}"; do
			if ! "$codium_bin" --install-extension "$extension_id"; then
				unavailable_extensions+=("$extension_id")
			fi
		done

		if [[ ${#unavailable_extensions[@]} -gt 0 ]]; then
			printf 'Unavailable extensions:\n' >&2
			printf '  %s\n' "${unavailable_extensions[@]}" >&2
			return 1
		fi
	}

	main() {
		local command name source_path target_path
		local -a names=()

		for command in mkdir ln mktemp cp mv rm cmp sort; do
			command -v "$command" >/dev/null 2>&1 || die "required command not found: $command"
		done
		trap cleanup EXIT
		case "$target" in
		all) names=(settings keybindings) ;;
		settings | keybindings) names=("$target") ;;
		esac
		for name in "${names[@]}"; do
			source_path="$config_dir/$name.json"
			target_path="$local_dir/$name.json"
			if [[ "$direction" == repo ]]; then
				source_path="$local_dir/$name.json"
				target_path="$config_dir/$name.json"
			fi
			[[ -f "$source_path" ]] || die "configuration file not found: $source_path"
			[[ ! -d "$target_path" ]] || die "configuration target is a directory: $target_path"
		done
		if [[ "$target" == all || "$target" == extensions ]]; then
			prepare_extensions
		fi
		if [[ "$direction" == local && ${#names[@]} -gt 0 ]]; then
			mkdir -p -- "$local_dir"
		fi
		for name in "${names[@]}"; do
			sync_file "$name"
		done
		if [[ "$target" == all || "$target" == extensions ]]; then
			sync_extensions
		fi
	}

	main
)

update_extensions() (
set -Eeuo pipefail

readonly SCRIPT_NAME=${0##*/}
readonly STYLE_RESET=$'\033[0m'
readonly STYLE_SUCCESS=$'\033[0;32m'
readonly STYLE_WARNING=$'\033[1;33m'
readonly STYLE_ERROR=$'\033[1;31m'
SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd)
readonly SCRIPT_DIR
readonly MANIFEST="$SCRIPT_DIR/config/extensions.json"
readonly EXTENSIONS_LIST="$SCRIPT_DIR/config/extensions.txt"

work_dir=''
extensions_dir=''
codium_bin=''
transaction_active=false
current_id=''

usage() {
	printf 'Usage: %s update extensions [--extensions-dir DIR] [--check] [--help]\n' "$SCRIPT_NAME" >&2
	printf 'Check Open VSX for newer versions and install verified VSIX packages.\n' >&2
	printf '  --extensions-dir DIR  VSCodium extensions directory (default: ~/.vscode-oss/extensions)\n' >&2
	printf '  --check               Report available updates without installing\n' >&2
}

print_status() {
	local style=$1
	local message=$2
	local fd=$3

	if [[ -n "${NO_COLOR:-}" || ! -t "$fd" ]]; then
		printf '%s\n' "$message" >&"$fd"
	else
		printf '%s%s%s\n' "$style" "$message" "$STYLE_RESET" >&"$fd"
	fi
}

die() {
	print_status "$STYLE_ERROR" "Error: $*" 2
	exit 1
}

warn() {
	print_status "$STYLE_WARNING" "Warning: $*" 2
}

success() {
	print_status "$STYLE_SUCCESS" "$*" 1
}

skip() {
	print_status "$STYLE_WARNING" "Skipped $*" 1
}

confirm_skip() {
	local id=$1
	local answer

	if [[ ! -t 0 ]]; then
		warn "no terminal input; skipping incompatible $id"
		return 0
	fi

	while true; do
		printf 'Skip incompatible %s and continue? [Y/n] ' "$id" >&2
		if ! IFS= read -r answer; then
			die "could not read an answer for $id"
		fi
		case "$answer" in
		'' | y | Y | yes | YES) return 0 ;;
		n | N | no | NO) return 1 ;;
		*) warn 'answer Y or n' ;;
		esac
	done
}

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

restore_extension() {
	local old_path
	local path

	if [[ -f "$work_dir/old-paths" ]]; then
		while IFS= read -r -d '' old_path; do
			path="$extensions_dir/$old_path"
			if [[ -d "$path" && ! -L "$path" ]]; then
				rm -rf -- "$path" || return 1
			fi
			cp -a -- "$work_dir/backup/$old_path" "$path" || return 1
		done <"$work_dir/old-paths"
	fi

	while IFS= read -r -d '' path; do
		if ! grep -Fxzq -- "${path##*/}" "$work_dir/old-paths"; then
			rm -rf -- "$path" || return 1
		fi
	done < <(find "$extensions_dir" -mindepth 1 -maxdepth 1 -type d -name "$current_id-*" -print0)

	if [[ -f "$work_dir/extensions.json" ]]; then
		cp -p -- "$work_dir/extensions.json" "$extensions_dir/extensions.json" || return 1
	elif [[ -f "$work_dir/index-absent" && -f "$extensions_dir/extensions.json" ]]; then
		rm -f -- "$extensions_dir/extensions.json" || return 1
	fi
	if [[ -f "$work_dir/repo-extensions.json" ]]; then
		cp -p -- "$work_dir/repo-extensions.json" "$MANIFEST" || return 1
	fi
	warn "rolled back $current_id"
}

# shellcheck disable=SC2317 # Invoked indirectly by the EXIT trap in this subshell.
cleanup() {
	local exit_status=$?
	trap - EXIT
	if [[ "$transaction_active" == true ]]; then
		if restore_extension; then
			transaction_active=false
		else
			print_status "$STYLE_ERROR" "Error: rollback failed for $current_id; backup: $work_dir" 2
		fi
	fi
	if [[ -n "$work_dir" && -d "$work_dir" && "$transaction_active" == false ]]; then
		rm -rf -- "$work_dir"
	fi
	exit "$exit_status"
}

version_is_newer() {
	local remote=$1
	local local_version=$2
	[[ -z "$local_version" ]] && return 0
	[[ "$remote" != "$local_version" ]] && [[ "$(printf '%s\n%s\n' "$remote" "$local_version" | LC_ALL=C sort -V | tail -n 1)" == "$remote" ]]
}

platform_name() {
	local arch
	case "$(uname -s)" in
	Linux) ;;
	*) die 'only Linux VSCodium installations are supported' ;;
	esac
	case "$(uname -m)" in
	x86_64) arch=x64 ;;
	aarch64) arch=arm64 ;;
	armv7l) arch=armhf ;;
	*) die "unsupported CPU architecture: $(uname -m)" ;;
	esac
	printf 'linux-%s\n' "$arch"
}

fetch_metadata() {
	local url=$1
	local platform=$2
	local output=$3

	if ! curl -fsSL --retry 2 --connect-timeout 10 --max-time 60 "$url/$platform" -o "$output" 2>/dev/null; then
		curl -fsSL --retry 2 --connect-timeout 10 --max-time 60 "$url/latest" -o "$output"
	fi
}

reconcile_manifest() {
	local current_file=$1
	local index_file=$2

	jq -Rn --slurpfile current "$current_file" --slurpfile installed "$index_file" '
		reduce inputs as $id ({};
			.[$id] = ($current[0][$id] // {
				url: ("https://open-vsx.org/api/" + ($id | split(".")[0]) + "/" + ($id | split(".")[1:] | join("."))),
				version: ([$installed[0][] | select(.identifier.id == $id) | .version] | last // null)
			})
		)
	' "$work_dir/ids" >"$work_dir/manifest.json"
}

backup_extension() {
	local path
	local name

	mkdir -p -- "$work_dir/backup"
	: >"$work_dir/old-paths"
	while IFS= read -r -d '' path; do
		name=${path##*/}
		[[ -L "$path" ]] && die "extension directory is a symlink: $path"
		printf '%s\0' "$name" >>"$work_dir/old-paths"
		cp -a -- "$path" "$work_dir/backup/$name"
	done < <(find "$extensions_dir" -mindepth 1 -maxdepth 1 -type d -name "$current_id-*" -print0)
	if [[ -f "$extensions_dir/extensions.json" ]]; then
		cp -p -- "$extensions_dir/extensions.json" "$work_dir/extensions.json"
	else
		: >"$work_dir/index-absent"
	fi
	cp -p -- "$MANIFEST" "$work_dir/repo-extensions.json"
	transaction_active=true
}

install_extension() {
	local id=$1
	local version=$2
	local download_url=$3
	local vsix="$work_dir/package.vsix"
	local package_id
	local package_version
	local manifest_tmp
	local install_log="$work_dir/install.log"

	[[ "$download_url" == https://* ]] || die "download URL is not HTTPS: $id"
	if ! curl -fsSL --retry 2 --connect-timeout 10 --max-time 300 "$download_url" -o "$vsix"; then
		die "download failed: $id@$version"
	fi
	if ! unzip -Z1 "$vsix" >"$work_dir/archive-paths"; then
		die "invalid VSIX archive: $id@$version"
	fi
	if grep -Eq '(^/|(^|/)\.\.(/|$)|\\)' "$work_dir/archive-paths"; then
		die "unsafe VSIX paths: $id"
	fi
	if ! unzip -tqq "$vsix"; then
		die "VSIX archive verification failed: $id@$version"
	fi
	mkdir -p -- "$work_dir/unpacked"
	if ! unzip -qq "$vsix" -d "$work_dir/unpacked"; then
		die "VSIX extraction failed: $id@$version"
	fi
	if [[ -n "$(find "$work_dir/unpacked" -type l -print -quit)" ]]; then
		die "VSIX contains a symlink: $id"
	fi
	[[ -f "$work_dir/unpacked/extension/package.json" ]] || die "VSIX lacks extension/package.json: $id"
	if ! package_id=$(jq -er '.publisher + "." + .name' "$work_dir/unpacked/extension/package.json"); then
		die "invalid VSIX package identity: $id@$version"
	fi
	if ! package_version=$(jq -er '.version' "$work_dir/unpacked/extension/package.json"); then
		die "invalid VSIX package version: $id@$version"
	fi
	[[ "${package_id,,}" == "${id,,}" && "$package_version" == "$version" ]] || die "VSIX identity mismatch: expected $id@$version, got $package_id@$package_version"

	backup_extension
	if ! "$codium_bin" --extensions-dir "$extensions_dir" --install-extension "$vsix" --force >"$install_log" 2>&1; then
		if grep -Eiq 'not compatible with (VSCodium|Visual Studio Code|VS Code)' "$install_log"; then
			if ! restore_extension; then
				die "rollback failed for incompatible $id@$version; backup: $work_dir"
			fi
			transaction_active=false
			if confirm_skip "$id@$version"; then
				skip "$id@$version: incompatible with this VSCodium"
				return 0
			fi
			die "update stopped after incompatible $id@$version"
		fi
		cat -- "$install_log" >&2
		die "installation failed: $id@$version"
	fi
	cat -- "$install_log"
	"$codium_bin" --extensions-dir "$extensions_dir" --list-extensions --show-versions |
		grep -Fxiq -- "$id@$version" || die "installed version could not be verified: $id@$version"

	manifest_tmp=$(mktemp "$SCRIPT_DIR/config/.extensions.json.XXXXXXXX")
	if ! jq --arg id "$id" --arg version "$version" '.[$id].version = $version' "$MANIFEST" >"$manifest_tmp"; then
		rm -f -- "$manifest_tmp"
		die "could not update extensions.json: $id"
	fi
	if ! mv -- "$manifest_tmp" "$MANIFEST"; then
		rm -f -- "$manifest_tmp"
		die "could not replace extensions.json: $id"
	fi
	transaction_active=false
	success "Updated $id to $version"
}

main() {
	local check_only=false
	local platform
	local id
	local manifest_to_read
	local manifest_tmp
	local current_manifest
	local index_file
	local url
	local installed_version
	local remote_version
	local remote_platform
	local download_url
	local update_count=0
	local error_count=0
	local -A seen_ids=()

	while [[ $# -gt 0 ]]; do
		case "$1" in
		--extensions-dir)
			[[ $# -ge 2 ]] || die '--extensions-dir requires a directory'
			extensions_dir=$2
			shift 2
			;;
		--check)
			check_only=true
			shift
			;;
		--help | -h)
			usage
			return 0
			;;
		*) die "unknown argument: $1" ;;
		esac
	done

	extensions_dir=${extensions_dir:-"$HOME/.vscode-oss/extensions"}
	codium_bin=${CODIUM_BIN:-codium}
	[[ -d "$extensions_dir" && ! -L "$extensions_dir" ]] || die "extension directory not found: $extensions_dir"
	for command in curl jq unzip mktemp cp mv rm find grep sort tail uname cmp; do
		require_command "$command"
	done
	if [[ "$check_only" == false ]]; then
		require_command "$codium_bin"
	fi
	[[ -f "$EXTENSIONS_LIST" ]] || die "extension list not found: $EXTENSIONS_LIST"
	platform=$(platform_name)
	work_dir=$(mktemp -d "${TMPDIR:-/tmp}/update-extensions.XXXXXXXX")
	trap cleanup EXIT
	: >"$work_dir/ids"
	while IFS= read -r id || [[ -n "$id" ]]; do
		id=${id%$'\r'}
		[[ -z "$id" || "$id" == \#* ]] && continue
		[[ "$id" =~ ^[A-Za-z0-9_-]+\.[A-Za-z0-9_.-]+$ ]] || die "invalid extension ID in extensions.txt: $id"
		if [[ -z "${seen_ids[$id]+x}" ]]; then
			printf '%s\n' "$id" >>"$work_dir/ids"
			seen_ids[$id]=1
		fi
	done <"$EXTENSIONS_LIST"
	index_file="$extensions_dir/extensions.json"
	if [[ ! -f "$index_file" ]]; then
		index_file="$work_dir/empty-index.json"
		printf '[]\n' >"$index_file"
	fi
	current_manifest=$MANIFEST
	if [[ ! -f "$current_manifest" ]]; then
		current_manifest="$work_dir/empty-manifest.json"
		printf '{}\n' >"$current_manifest"
	fi
	jq -e 'type == "object"' "$current_manifest" >/dev/null || die 'invalid extension manifest'
	reconcile_manifest "$current_manifest" "$index_file" || die 'could not reconcile extensions.json with extensions.txt'
	jq -e 'type == "object" and all(to_entries[]; (.key | test("^[A-Za-z0-9_-]+\\.[A-Za-z0-9_.-]+$")) and (.value.url | type == "string") and (.value.version == null or (.value.version | type == "string")))' "$work_dir/manifest.json" >/dev/null || die 'invalid reconciled extension manifest'
	manifest_to_read="$work_dir/manifest.json"
	if [[ "$check_only" == false ]] && ! cmp -s "$work_dir/manifest.json" "$MANIFEST"; then
		manifest_tmp=$(mktemp "$SCRIPT_DIR/config/.extensions.json.XXXXXXXX")
		if ! cp -- "$work_dir/manifest.json" "$manifest_tmp" || ! mv -- "$manifest_tmp" "$MANIFEST"; then
			rm -f -- "$manifest_tmp"
			die 'could not synchronize extensions.json'
		fi
		manifest_to_read=$MANIFEST
	fi

	while IFS= read -r id; do
		url=$(jq -r --arg id "$id" '.[$id].url' "$manifest_to_read")
		[[ "$url" == https://open-vsx.org/api/* ]] || die "unsupported metadata URL: $id"
		installed_version=''
		if [[ -f "$extensions_dir/extensions.json" ]]; then
			installed_version=$(jq -r --arg id "$id" '[.[] | select(.identifier.id == $id) | .version] | last // empty' "$extensions_dir/extensions.json")
		fi
		if ! fetch_metadata "$url" "$platform" "$work_dir/metadata.json"; then
			skip "$id: could not check Open VSX"
			((error_count += 1))
			continue
		fi
		remote_version=$(jq -r '.version // empty' "$work_dir/metadata.json")
		remote_platform=$(jq -r '.targetPlatform // "universal"' "$work_dir/metadata.json")
		download_url=$(jq -r '.files.download // empty' "$work_dir/metadata.json")
		[[ -n "$remote_version" && -n "$download_url" ]] || die "invalid Open VSX metadata: $id"
		if [[ "$remote_platform" != "$platform" && "$remote_platform" != universal ]]; then
			skip "$id: no compatible package for $platform"
			((error_count += 1))
			continue
		fi
		if version_is_newer "$remote_version" "$installed_version"; then
			printf '%s: %s -> %s\n' "$id" "${installed_version:-not installed}" "$remote_version"
			((update_count += 1))
			if [[ "$check_only" == false ]]; then
				current_id=$id
				install_extension "$id" "$remote_version" "$download_url"
				rm -rf -- "$work_dir/unpacked"
				rm -rf -- "$work_dir/backup"
				rm -f -- "$work_dir/old-paths" "$work_dir/extensions.json" "$work_dir/index-absent" "$work_dir/repo-extensions.json" "$work_dir/package.vsix"
			fi
		else
			skip "$id: installed $installed_version, latest $remote_version"
		fi
	done <"$work_dir/ids"
	printf 'Updates available: %d\n' "$update_count"
	if ((error_count > 0)); then
		print_status "$STYLE_ERROR" "Extensions not checked: $error_count" 2
		return 1
	fi
}

main "$@"
)

main() {
	local action=${1:-}
	local direction target
	ui_init
	[[ $# -eq 0 ]] || shift
	case "$action" in
	install) install_application "$@" ;;
	remove | --uninstall) install_application --uninstall "$@" ;;
	local | repo)
		direction=$action
		if [[ ${1:-} == --help || ${1:-} == -h ]]; then
			usage
			return 0
		fi
		[[ ${1:-} == sync ]] || {
			printf 'Error: expected "%s sync"\n' "$direction" >&2
			return 1
		}
		shift
		target=${1:-all}
		case "$target" in
		--help | -h)
			usage
			return 0
			;;
		settings | keybindings | extensions) ;;
		all) [[ $# -eq 0 ]] || {
			printf 'Error: omit the target to sync all\n' >&2
			return 1
		} ;;
		*)
			printf 'Error: unknown sync target: %s\n' "$target" >&2
			return 1
			;;
		esac
		[[ $# -eq 0 ]] || shift
		if [[ ${1:-} == --help || ${1:-} == -h ]]; then
			usage
			return 0
		fi
		[[ $# -eq 0 ]] || {
			printf 'Error: unexpected argument: %s\n' "$1" >&2
			return 1
		}
		sync_configuration "$direction" "$target"
		;;
	update)
		if [[ ${1:-} == extensions ]]; then shift; fi
		update_extensions "$@"
		;;
	--help | -h | help) usage ;;
	'')
		usage
		return 1
		;;
	*)
		printf 'Error: unknown command: %s\n' "$action" >&2
		usage
		return 1
		;;
	esac
}

main "$@"

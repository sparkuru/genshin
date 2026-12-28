#!/usr/bin/env bash
set -Eeuo pipefail

readonly HERDR_INSTALLER_URL='https://herdr.dev/install.sh'

install_dir=''
force=false
uninstall=false
tmp_dir=''
platform=''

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

parent_dir=''
assume_yes=false
usage() {
	ui_title Herdr installer
	ui_heading Usage
	printf '  %s [--dir DIR | --path PATH] [--yes] [--force | --uninstall]\n' "${0##*/}"
	ui_heading Location
	ui_row '--dir DIR' 'Append herdr to the parent directory'
	ui_row '--path PATH' 'Use the exact installation directory'
	ui_heading Actions
	ui_row '--yes' 'Skip prompts, always append herdr to --dir'
	ui_row '--force' 'Replace a managed installation'
	ui_row '--uninstall' 'Remove the program and keep user data'
	ui_row '-h, --help' 'Show this help'
}

die() {
	ui_error "$*"
	exit 1
}

info() { ui_ok "$*"; }
warn() { ui_warn "$*"; }

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

detect_platform() {
	local system architecture

	system=$(uname -s)
	architecture=$(uname -m)

	case "$system/$architecture" in
	Darwin/arm64 | Darwin/aarch64)
		platform='macos/aarch64'
		;;
	Darwin/x86_64 | Darwin/amd64)
		platform='macos/x86_64'
		;;
	Linux/arm64 | Linux/aarch64)
		platform='linux/aarch64'
		;;
	Linux/x86_64 | Linux/amd64)
		platform='linux/x86_64'
		;;
	*)
		die "unsupported system architecture: $system/$architecture"
		;;
	esac
}

cleanup() {
	if [[ -n "$tmp_dir" && -d "$tmp_dir" ]]; then
		rm -rf -- "$tmp_dir"
	fi
}

parse_arguments() {
	while [[ $# -gt 0 ]]; do
		case "$1" in
		--dir | --path)
			[[ -n ${2:-} && $2 != --* && -z $parent_dir && -z $install_dir ]] || {
				ui_error "Specify one location with a value."
				exit 2
			}
			if [[ $1 == --dir ]]; then parent_dir=$2; else install_dir=$2; fi
			shift 2
			;;
		--yes)
			assume_yes=true
			shift
			;;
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
			ui_error "Unknown option: $1"
			exit 2
			;;
		esac
	done

	[[ "$uninstall" == false || "$force" == false ]] || die '--force cannot be used with --uninstall'
}

resolve_install_dir() {
	if [[ "$install_dir" != /* ]]; then
		install_dir=$PWD/$install_dir
	fi

	install_dir=${install_dir%/}
	[[ -n "$install_dir" && "$install_dir" != '/' ]] || die 'refusing to use the filesystem root as the installation directory'
}

review_changes() {
	local verb=create link_action=create
	if [[ -e $1 ]]; then verb=replace; fi
	if [[ -L $2 ]]; then link_action=keep; fi
	if "$uninstall"; then
		verb=remove
		link_action=keep
		if [[ -L $2 && $(readlink "$2") == "$3" ]]; then link_action=remove; fi
	fi
	ui_heading Changes
	ui_row Directory "$install_dir"
	ui_change "$verb" program "$1"
	if [[ $2 != "$3" ]]; then ui_change "$link_action" link "$2"; fi
	ui_change keep data 'Settings and user files'
	ui_confirm "$assume_yes"
}

assert_replaceable() {
	local path=$1

	if [[ -e "$path" || -L "$path" ]]; then
		[[ "$force" == true ]] || die "path already exists: $path (pass --force to replace it)"
		[[ ! -d "$path" || -L "$path" ]] || die "refusing to replace directory: $path"
	fi
}

is_managed_link() {
	local bin_link=$1
	local executable=$2

	[[ -L "$bin_link" ]] && [[ "$(readlink -- "$bin_link")" == "$executable" ]]
}

create_command_link() {
	local executable=$1
	local bin_link=$2

	case "$platform" in
	macos/*)
		ln -sfn -- "$executable" "$bin_link"
		;;
	linux/*)
		ln -sfnT -- "$executable" "$bin_link"
		;;
	*)
		die "unsupported platform: $platform"
		;;
	esac
}

install_herdr() {
	local bin_dir=$1
	local bin_link=$2
	local executable="$install_dir/herdr"
	local installer_path

	assert_replaceable "$executable"
	assert_replaceable "$bin_link"
	if [[ -e $bin_link || -L $bin_link || -e $executable || -L $executable ]]; then
		if ! is_managed_link "$bin_link" "$executable" || [[ ! -f $executable || -L $executable ]]; then die 'Existing binary or command is not a managed Herdr installation.'; fi
	fi
	review_changes "$executable" "$bin_link" "$executable"

	mkdir -p -- "$install_dir" "$bin_dir"
	tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/herdr-install.XXXXXXXX")
	trap cleanup EXIT
	installer_path="$tmp_dir/install.sh"

	curl --silent --show-error --fail --location --retry 3 --output "$installer_path" "$HERDR_INSTALLER_URL"
	if ! HERDR_INSTALL_DIR="$install_dir" sh "$installer_path" >"$tmp_dir/upstream.log" 2>&1; then
		cat "$tmp_dir/upstream.log" >&2
		die 'Herdr installer failed'
	fi
	[[ -x "$executable" ]] || die "installer did not create an executable: $executable"

	create_command_link "$executable" "$bin_link"

	info 'herdr installation complete'
	ui_row Binary "$executable"
	ui_row Command "$bin_link"
}

uninstall_herdr() {
	local bin_link=$1
	local executable="$install_dir/herdr"

	[[ -f "$executable" && ! -L "$executable" ]] || die "herdr executable not found: $executable"

	is_managed_link "$bin_link" "$executable" || die "Cannot verify Herdr command ownership: $bin_link"
	review_changes "$executable" "$bin_link" "$executable"
	if [[ -e "$bin_link" || -L "$bin_link" ]]; then
		if is_managed_link "$bin_link" "$executable"; then
			rm -- "$bin_link"
		else
			warn "leaving command link unchanged: $bin_link"
		fi
	fi

	rm -- "$executable"
	rmdir -- "$install_dir" 2>/dev/null || warn "leaving non-empty installation directory: $install_dir"

	info 'herdr uninstalled'
	ui_row Removed "$executable"
}

main() {
	ui_init
	local bin_dir bin_link

	parse_arguments "$@"
	local operation=install
	if "$uninstall"; then operation=uninstall; fi
	ui_title Herdr "$operation"
	local linked
	linked=$(readlink "$HOME/.local/bin/herdr" || :)
	if [[ -z $install_dir && -z $parent_dir && $linked == /*/herdr && -x $linked ]]; then install_dir=${linked%/herdr}; fi
	ui_location herdr "$install_dir" "$parent_dir" "$HOME/cargo/bin/herdr" "$assume_yes" "$uninstall"
	install_dir=$ui_root
	resolve_install_dir
	require_command mkdir
	require_command rm
	require_command rmdir
	require_command readlink

	bin_dir="$HOME/.local/bin"
	bin_link="$bin_dir/herdr"

	if [[ "$uninstall" == true ]]; then
		uninstall_herdr "$bin_link"
		return
	fi

	require_command curl
	require_command mktemp
	require_command sh
	require_command ln
	require_command uname
	detect_platform
	install_herdr "$bin_dir" "$bin_link"
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
	main "$@"
fi

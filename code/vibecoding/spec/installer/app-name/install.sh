#!/usr/bin/env bash
set -euo pipefail

readonly APP=app-name
readonly VERSION=1.0.0
yes=false
force=false
action=install
mode=
raw=
stage=
committed=false
created_link=false
new_program=false
new_record=false
# Keep the palette local so copied installers work independently.
accent='' strong='' muted='' success='' attention='' failure='' reset=''
menu=false
compact=false

setup_display() {
	local rows cols
	if [[ -t 1 ]] && read -r rows cols < <(stty size 2>/dev/null); then
		if ((cols > 0 && cols < 56)); then compact=true; fi
		if ((cols >= 32 && rows >= 6)); then menu=true; fi
	fi
	if [[ ! -t 0 || ! -t 1 || ${TERM:-dumb} == dumb || ${NO_COLOR+x} ]]; then
		menu=false
		return
	fi
	accent=$'\e[36m' strong=$'\e[1m' muted=$'\e[2m' reset=$'\e[0m'
	success=$'\e[32m' attention=$'\e[33m' failure=$'\e[31m'
}

heading() { printf '\n%s%s%s\n' "$strong" "$1" "$reset"; }

row() {
	local tone=$1 label=$2 value=$3
	if "$compact"; then
		printf '  %s%s%s\n    %s\n' "$tone" "$label" "$reset" "$value"
	else
		printf '  %s%-17s%s  %s\n' "$tone" "$label" "$reset" "$value"
	fi
}

change() {
	local tone=$accent
	case $1 in
	replace | remove) tone=$attention ;;
	keep) tone=$muted ;;
	esac
	row "$tone" "$1 $2" "$3"
}

usage() {
	printf '%s%s installer%s\n' "$accent" "$APP" "$reset"
	heading Usage
	printf '  %s./install.sh%s [--dir DIR | --path PATH] [--force] [--yes]\n' "$accent" "$reset"
	printf '  %s./install.sh%s --uninstall [--dir DIR | --path PATH] [--yes]\n' "$accent" "$reset"
	heading Location
	row "$accent" '--dir DIR' "Install into DIR/$APP (default ~/cargo/bin/$APP)"
	row "$accent" '--path PATH' 'Use PATH as the exact application directory'
	heading Actions
	row "$accent" '--force' 'Replace a verified installation'
	row "$accent" '--uninstall' 'Remove managed files and keep user data'
	row "$accent" '--yes' "Skip prompts, always append $APP to --dir"
	row "$accent" '-h, --help' 'Show this help'
}

diagnostic() {
	local tone=$1 end=$reset
	if [[ ! -t 2 ]]; then
		tone=''
		end=''
	fi
	printf '%s%s%s %s\n' "$tone" "$2" "$end" "$3" >&2
}
fail() {
	diagnostic "$failure" '✗' "$1"
	exit "${2:-1}"
}
warn() { diagnostic "$attention" '!' "$1"; }
cancel() {
	diagnostic "$muted" '○' 'Cancelled'
	exit 1
}
short_path() {
	case $1 in
	"$HOME") printf '~' ;;
	"$HOME"/*) printf '%s/%s' '~' "${1#"$HOME"/}" ;;
	*) printf '%s' "$1" ;;
	esac
}

parse_arguments() {
	while (($#)); do
		case $1 in
		--dir | --path)
			[[ ! $mode && -n ${2:-} && $2 != -* ]] || fail "Specify one location with a value." 2
			mode=$1
			raw=$2
			shift
			;;
		--yes) yes=true ;;
		--force) force=true ;;
		--uninstall) action=uninstall ;;
		-h | --help)
			usage
			exit 0
			;;
		*) fail "Unknown option. See ./install.sh --help." 2 ;;
		esac
		shift
	done
	if "$force" && [[ $action == uninstall ]]; then fail "Choose --force or --uninstall." 2; fi
}

ask() {
	printf '%s%s%s %s%s%s ' "$strong" "$1" "$reset" "$accent" "$2" "$reset"
	IFS= read -r answer || fail "Confirmation required. Use --yes for unattended installation."
	if [[ ! -t 0 ]]; then printf '\n'; fi
}

choose_directory() {
	local key seq choice=1
	heading 'Install location'
	printf '  The directory already ends in %s. Choose the final location.\n\n' "$APP"
	printf '  %s1.%s %s %s(default)%s\n' "$accent" "$reset" "$(short_path "$parent")" "$muted" "$reset"
	printf '  %s2.%s %s\n' "$accent" "$reset" "$(short_path "$root")"
	if "$menu"; then
		# Only redraw the short selector. Full paths can wrap freely.
		printf '\n  %s↑↓ move   Enter accept   Esc cancel%s\n' "$muted" "$reset"
		while :; do
			if [[ $choice == 1 ]]; then
				printf '\r  %s❯ 1 Direct%s   2 Nested ' "$accent" "$reset"
			else
				printf '\r    1 Direct %s❯ 2 Nested%s' "$accent" "$reset"
			fi
			IFS= read -rsn1 key || {
				printf '\n'
				cancel
			}
			case $key in
			'') break ;;
			1 | 2) choice=$key ;;
			$'\e')
				IFS= read -rsn2 -t 0.3 seq || {
					printf '\n'
					cancel
				}
				case $seq in
				'[A' | '[B' | OA | OB) choice=$((3 - choice)) ;;
				*) fail "Invalid choice" ;;
				esac
				;;
			*) fail "Use ↑↓ or 1/2 and Enter." ;;
			esac
		done
		printf '\n'
	else
		ask '  Choice' '[1/2, default 1]'
		case ${answer,,} in
		'' | 1 | y | yes) choice=1 ;;
		2 | n | no) choice=2 ;;
		*) fail "Invalid choice. Enter 1 or 2." ;;
		esac
	fi
	if [[ $choice == 1 ]]; then root=$parent; fi
}

resolve_paths() {
	local parent linked=
	link=$HOME/.local/bin/$APP
	if [[ -L $link ]]; then linked=$(readlink -- "$link"); fi
	if [[ ! $mode && $linked == /*/bin/"$APP" && -f ${linked%/bin/*}/.install.sha256 ]]; then
		mode=--path
		raw=${linked%/bin/*}
	fi
	if [[ ! $mode ]] && ! "$yes" && [[ $action == install ]]; then
		printf '  Install into <directory>/%s\n' "$APP"
		ask '  Install directory' '[~/cargo/bin]'
		raw=$answer
	fi
	raw=${raw:-"$HOME/cargo/bin"}
	[[ ! $raw =~ [[:cntrl:]] ]] || fail "Invalid path"
	case $raw in
	'~') raw=$HOME ;;
	\~/*) raw=$HOME/${raw:2} ;;
	esac
	parent=$(realpath -ms -- "$raw")
	root=$parent
	if [[ $mode != --path ]]; then
		root=${parent%/}/$APP
		if [[ ${parent##*/} == "$APP" ]] && ! "$yes"; then
			if [[ $linked == "$parent/bin/$APP" && -f $parent/.install.sha256 ]]; then
				root=$parent
			elif [[ $action == install && ! -e $root/.install.sha256 ]]; then
				choose_directory
			fi
		fi
	fi
	[[ $root != / && $root != "$HOME" && $root != "$link" && $root != "$link/"* ]] || fail "Unsafe location"
	[[ $(realpath -m -- "$root") == "$root" ]] || fail "Use a physical installation path without symlinks."
	program=$root/bin/$APP
	record=$root/.install.sha256
}

exists() { [[ -e $1 || -L $1 ]]; }

preflight() {
	managed=false
	if exists "$record"; then
		[[ -f $record && ! -L $record && ! -L $root/bin && -f $program && ! -L $program ]] || fail "Invalid installation"
		[[ $(cat "$record") == "$(cd "$root/bin" && sha256sum -- "$APP")" ]] || fail "Modified program. Keep it or move it aside first."
		managed=true
	elif [[ $action == uninstall ]]; then
		fail "No installation record here. Specify --path with the final directory."
	elif exists "$root" && [[ ! -d $root || -n $(ls -A -- "$root") ]]; then
		fail "Unmanaged location. Choose an empty directory with --path."
	fi
	if exists "$link" && [[ ! -L $link || $(readlink -- "$link") != "$program" || $managed != true ]]; then
		fail "Command conflict at $link. Keep the existing entry and resolve it first."
	fi
	if [[ $action == install ]] && "$managed" && ! "$force"; then
		fail "Already installed. Use --force to replace the verified copy."
	fi
}

review() {
	local verb=create
	if "$managed"; then verb=replace; fi
	if [[ $action == uninstall ]]; then verb=remove; fi
	heading Changes
	row "$accent" Directory "$(short_path "$root")"
	if [[ $action == install ]]; then row "$accent" Version "$VERSION"; fi
	printf '\n'
	change "$verb" program "$(short_path "$program")"
	if [[ $action == install ]]; then
		verb=create
		if [[ -L $link ]]; then verb=keep; fi
	fi
	if [[ $action == install || -L $link ]]; then
		change "$verb" link "$(short_path "$link")"
	fi
	change keep data 'Settings and user files'
	printf '\n'
	if ! "$yes"; then
		ask 'Confirm changes?' '[y/N]'
		[[ ${answer,,} == y || ${answer,,} == yes ]] || cancel
	fi
}

cleanup() {
	local status=$?
	trap - EXIT INT TERM
	set +e
	if ! "$committed"; then
		local failed=false
		if "$created_link" && [[ $(readlink "$link") == "$program" ]]; then unlink "$link" || failed=true; fi
		if "$new_record"; then unlink "$record" || failed=true; fi
		if "$new_program"; then unlink "$program" || failed=true; fi
		if [[ -f $stage/old ]]; then mv -T "$stage/old" "$program" || failed=true; fi
		if [[ -f $stage/receipt ]]; then mv -T "$stage/receipt" "$record" || failed=true; fi
		if "$failed"; then
			warn "Recovery files kept in $stage"
			exit 1
		fi
	fi
	rm -rf -- "$stage" || warn "Could not clean $stage"
	if "$committed" && [[ $action == uninstall ]]; then rmdir "$root/bin" "$root" 2>/dev/null || warn "Kept $root"; fi
	exit "$status"
}

prepare_payload() {
	# Replace this local fixture with verified release acquisition for a real app.
	local source_dir
	source_dir=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
	install -m755 -- "$source_dir/$APP" "$stage/$APP"
	[[ $("$stage/$APP" --version) == "$APP $VERSION" ]] || fail "Unexpected version"
	(cd "$stage" && sha256sum -- "$APP") >"$stage/new.sha256"
}

apply_changes() {
	mkdir -p -- "$root"
	stage=$(mktemp -d "$root/.stage.XXXXXXXX")
	trap cleanup EXIT
	trap 'exit 130' INT
	trap 'exit 143' TERM
	if [[ $action == install ]]; then
		prepare_payload
		mkdir -p -- "${link%/*}" "$root/bin"
	fi
	if "$managed"; then
		mv -T "$program" "$stage/old"
		mv -T "$record" "$stage/receipt"
	fi
	if [[ $action == uninstall ]]; then
		if [[ -L $link ]]; then unlink "$link"; fi
	else
		ln -T "$stage/$APP" "$program"
		new_program=true
		ln -T "$stage/new.sha256" "$record"
		new_record=true
		if [[ ! -L $link ]]; then
			ln -sT "$program" "$link"
			created_link=true
		fi
		[[ $("$link" --version) == "$APP $VERSION" ]] || fail "Command verification failed"
	fi
	committed=true
}

main() {
	local tool
	setup_display
	parse_arguments "$@"
	for tool in realpath sha256sum mktemp install readlink; do command -v "$tool" >/dev/null || fail "Missing $tool"; done
	printf '\n%s%s%s %s·%s %s%s%s\n' "$accent" "$APP" "$reset" "$muted" "$reset" "$strong" "$action" "$reset"
	resolve_paths
	preflight
	review
	preflight
	apply_changes
	printf '%s✓%s %s %s complete\n' "$success" "$reset" "$APP" "$action"
	if [[ $action == install ]]; then
		row "$muted" Run "${accent}$(short_path "$link") --version${reset}"
		if [[ $(type -P "$APP" || :) != "$link" ]]; then warn "Put ${link%/*} first on PATH to use $APP."; fi
	fi
}
main "$@"

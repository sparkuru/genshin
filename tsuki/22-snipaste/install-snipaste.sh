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

readonly DEFAULT_INSTALL_DIR="$HOME/.local/bin/snipaste"
readonly APPIMAGE_URL='https://dl.snipaste.com/linux'
readonly GITHUB_CONTENT_BASE='https://raw.githubusercontent.com/sparkuru/genshin/main/tsuki/22-snipaste'

exact_path='' parent_dir='' yes=false uninstall=false force=false
work='' committed=false placed=false linked=false

usage() {
	ui_title Snipaste installer
	ui_heading Usage
	printf '  %s [--dir DIR | --path PATH] [--force | --uninstall] [--yes]\n' "${0##*/}"
	ui_heading Location
	ui_row '--dir DIR' 'Install into DIR/snipaste'
	ui_row '--path PATH' "Exact directory (default $DEFAULT_INSTALL_DIR)"
	ui_heading Actions
	ui_row --force 'Replace a verified installation'
	ui_row --uninstall 'Remove Snipaste and its desktop link'
	ui_row --yes 'Skip prompts and append snipaste to --dir'
	ui_row --help 'Show this help'
}

die() {
	ui_error "$1"
	exit "${2:-1}"
}
exists() { [[ -e $1 || -L $1 ]]; }

cleanup() {
	local status=$?
	trap - EXIT
	if ! "$committed"; then
		if "$linked"; then unlink "$desktop_link"; fi
		if "$placed"; then mv -T "$install_dir" "$work/failed"; fi
		if [[ -d $work/old ]]; then
			mv -T "$work/old" "$install_dir" || {
				ui_warn "Recovery files kept in $work"
				exit 1
			}
		fi
	fi
	if "$committed" && "$legacy"; then
		ui_row Backup "$work/old"
	else
		rm -rf -- "$work"
	fi
	exit "$status"
}

# Include links and unexpected files so an update cannot erase local additions.
snapshot() (
	cd -- "$1"
	find . ! -path './.snipaste.sha256' -printf '%y %p %l\0' | LC_ALL=C sort -z
	find . -type f ! -path './.snipaste.sha256' -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum --
)

check_targets() {
	managed=false legacy=false
	if exists "$install_dir"; then
		[[ -d $install_dir && ! -L $install_dir && -O $install_dir ]] || die "Invalid installation directory: $install_dir"
		if [[ -n $(ls -A -- "$install_dir") ]]; then
			if [[ -x $install_dir/usr/bin/Snipaste && -f $install_dir/.snipaste.sha256 && ! -L $install_dir/.snipaste.sha256 ]]; then
				snapshot "$install_dir" | sha256sum | cmp -s - "$install_dir/.snipaste.sha256" ||
					die 'The installation has changed. Back up local changes before continuing.'
			elif "$uninstall" && ! exists "$install_dir/.snipaste.sha256" &&
				[[ -x $install_dir/usr/bin/Snipaste && -x $install_dir/ocr.sh && -L $desktop_link ]] &&
				grep -Fqx "Exec=$install_dir/usr/bin/Snipaste" "$install_dir/Snipaste.desktop"; then
				legacy=true
			else
				die 'Unmanaged location. Use an empty directory or uninstall the old managed copy first.'
			fi
			managed=true
		fi
	fi
	if exists "$desktop_link"; then
		[[ $managed == true && -L $desktop_link && $(readlink "$desktop_link") == "$install_dir/Snipaste.desktop" ]] ||
			die "Unmanaged desktop entry: $desktop_link"
	fi
	if "$uninstall"; then
		"$managed" || die "No managed Snipaste installation at $install_dir"
	elif "$managed" && ! "$force"; then
		die 'Already installed. Use --force to replace Snipaste.'
	fi
}

install_snipaste() {
	local source_dir asset staging_dir="$work/squashfs-root"
	ui_warn "Upstream download has no pinned checksum: $APPIMAGE_URL"
	curl -fLsS --retry 3 -o "$work/Snipaste.AppImage" "$APPIMAGE_URL"
	chmod +x "$work/Snipaste.AppImage"
	(cd "$work" && ./Snipaste.AppImage --appimage-extract >/dev/null)
	[[ -x $staging_dir/usr/bin/Snipaste && -e $staging_dir/Snipaste ]] || die 'Missing Snipaste executable or icon'
	source_dir=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
	for asset in ocr.sh Snipaste.desktop; do
		if [[ -f $source_dir/$asset ]]; then
			cp "$source_dir/$asset" "$work/$asset"
		else
			curl -fLsS --retry 3 -o "$work/$asset" "$GITHUB_CONTENT_BASE/$asset"
		fi
	done
	chmod +x "$work/ocr.sh"
	mv -T "$work/ocr.sh" "$staging_dir/ocr.sh"
	awk -v dir="$install_dir" '
		/^Exec=/ {print "Exec=\"" dir "/usr/bin/Snipaste\""; exe=1; next}
		/^Icon=/ {print "Icon=" dir "/Snipaste"; icon=1; next}
		{print}
		END {if (!exe || !icon) exit 1}
	' "$work/Snipaste.desktop" >"$work/configured.desktop"
	mv -T "$work/configured.desktop" "$staging_dir/Snipaste.desktop"
	[[ ! -e $staging_dir/.snipaste.sha256 && ! -L $staging_dir/.snipaste.sha256 ]] || die 'Unexpected installation record'
	snapshot "$staging_dir" | sha256sum >"$staging_dir/.snipaste.sha256"
	mkdir -p -- "${desktop_link%/*}"
	check_targets
	if exists "$install_dir"; then mv -T "$install_dir" "$work/old"; fi
	mv -T "$staging_dir" "$install_dir"
	placed=true
	if [[ ! -L $desktop_link ]]; then
		ln -sT "$install_dir/Snipaste.desktop" "$desktop_link"
		linked=true
	fi
	[[ $desktop_link -ef $install_dir/Snipaste.desktop && -x $install_dir/usr/bin/Snipaste ]] || die 'Installation verification failed'
	committed=true
}

main() {
	local action=install verb=create entry=create
	ui_init
	while (($#)); do
		case $1 in
		--dir | --path)
			[[ -z $exact_path && -z $parent_dir && -n ${2:-} && $2 != -* ]] || die 'Specify one directory.' 2
			if [[ $1 == --dir ]]; then parent_dir=$2; else exact_path=$2; fi
			shift
			;;
		--force) force=true ;;
		--yes) yes=true ;;
		--uninstall) uninstall=true ;;
		--help | -h)
			usage
			return
			;;
		*) die "Unknown argument: $1" 2 ;;
		esac
		shift
	done
	[[ $(uname -s) == Linux ]] || die 'Linux required'
	if "$uninstall"; then
		"$force" && die 'Choose --force or --uninstall.' 2
		action=uninstall
	fi
	ui_title Snipaste "$action"
	ui_location snipaste "$exact_path" "$parent_dir" "$DEFAULT_INSTALL_DIR" "$yes" "$uninstall"
	install_dir=$ui_root
	desktop_link="${XDG_DATA_HOME:-$HOME/.local/share}/applications/Snipaste.desktop"
	[[ $install_dir != / && $install_dir != "$HOME" && $(realpath -m "$install_dir") == "$install_dir" ]] || die 'Unsafe path'
	local unsupported='[`"\$%]'
	[[ ! $install_dir =~ $unsupported ]] || die "Unsupported desktop entry path"
	check_targets
	ui_heading Changes
	if "$managed"; then verb=replace; fi
	if [[ -L $desktop_link ]]; then entry=keep; fi
	if "$uninstall"; then
		verb=remove
		entry=remove
	fi
	ui_change "$verb" program "$install_dir"
	if ! "$uninstall" || [[ -L $desktop_link ]]; then ui_change "$entry" desktop "$desktop_link"; fi
	if "$legacy"; then ui_warn "A sibling backup will retain the full legacy directory."; fi
	ui_change keep data 'Settings and user files'
	ui_confirm "$yes"
	mkdir -p -- "$(dirname "$install_dir")"
	work=$(mktemp -d "$(dirname "$install_dir")/.snipaste.XXXXXXXX")
	trap cleanup EXIT
	if "$uninstall"; then
		check_targets
		mv -T "$install_dir" "$work/old"
		if [[ -L $desktop_link ]]; then unlink "$desktop_link"; fi
		committed=true
	else
		install_snipaste
	fi
	ui_ok "Snipaste $action complete"
}
main "$@"

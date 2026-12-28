#!/usr/bin/env bash
set -Eeuo pipefail

portable_dir=$(cd "$(dirname "$0")" && pwd -P)
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
applications_dir="$data_home/applications"
fonts_dir="$data_home/fonts"
assume_yes=false
purge_user_data=false

desktop_files=(
	wps-office-wps.desktop
	wps-office-et.desktop
	wps-office-wpp.desktop
	wps-office-pdf.desktop
	wps-office-prometheus.desktop
)

bin_names=(
	wps
	et
	wpp
	wpspdf
)

# Standalone installer UI. See spec/installer/DESIGN.md.
ui_init() {
	ui_accent='' ui_strong='' ui_muted='' ui_green='' ui_yellow='' ui_red='' ui_reset=''
	ui_compact=false
	local _ cols
	if [[ -t 1 ]] && read -r _ cols < <(stty size 2>/dev/null); then
		if ((cols > 0 && cols < 56)); then ui_compact=true; fi

	fi
	if [[ ! -t 0 || ! -t 1 || ${TERM:-dumb} == dumb || ${NO_COLOR+x} ]]; then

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
# End standalone installer UI.

snapshot() (
	cd -- "$1"
	find . ! -path './.wps-portable.sha256' -printf '%y %p %l\0' | LC_ALL=C sort -z
	find . -type f ! -path './.wps-portable.sha256' -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum --
)
verified() {
	[[ -f $1/.wps-portable.sha256 && ! -L $1/.wps-portable.sha256 && -O $1 && -x $1/install-local.sh ]] &&
		snapshot "$1" | sha256sum | cmp -s - "$1/.wps-portable.sha256"
}


legacy_wps() {
	[[ -d $1 && ! -L $1 && -O $1 && ! -e $1/.wps-portable.sha256 && ! -L $1/.wps-portable.sha256 &&
		-x $1/office6/wps && -x $1/office6/et && -x $1/office6/wpp && -x $1/install-local.sh &&
		-x $1/uninstall.sh && -f $1/share/applications/wps-office-wps.desktop ]] &&
		grep -qF 'register_mime_defaults()' "$1/install-local.sh" &&
		grep -qF 'remove_bin_wrappers()' "$1/uninstall.sh"
}

usage() {
	ui_heading Usage
	printf '  %s [--yes] [--purge-user-data]\n' "${0##*/}"
	ui_row --yes 'Skip program removal confirmation'
	ui_row --purge-user-data 'Also request deletion of Kingsoft user data'
}
die() { ui_error "$1"; exit 1; }
confirm_uninstall() {
	ui_title WPS uninstall
	ui_heading Changes
	if "$legacy"; then
		ui_change remove program "$portable_dir"
		ui_warn 'Legacy installation. The full directory will be retained in a sibling backup.'
	else
		ui_change remove program "$portable_dir"
	fi
	ui_change remove desktop "$applications_dir/wps-office-*.desktop"
	ui_change remove commands "$HOME/.local/bin/{wps,et,wpp,wpspdf}"
	if "$purge_user_data"; then
		ui_change remove data "$HOME/.config/Kingsoft"
		ui_change remove data "$HOME/.local/share/Kingsoft"
		ui_ask 'Delete WPS settings and document recovery data?' '[y/N]'
		case $ui_answer in y|Y|yes|YES) ;; *) ui_cancel ;; esac
	else
		ui_change keep data 'Settings and document recovery data'
	fi
	ui_confirm "$assume_yes"
}

remove_desktops() {
	local desktop_file

	for desktop_file in "${desktop_files[@]}"; do
		if [[ ! -L $applications_dir/$desktop_file ]] && cmp -s "$portable_dir/share/applications/$desktop_file" "$applications_dir/$desktop_file"; then
			rm -f -- "$applications_dir/$desktop_file"
		fi
	done
}

remove_bin_wrappers() {
	local bin_name
	local path
	local target

	for bin_name in "${bin_names[@]}"; do
		path="$HOME/.local/bin/$bin_name"
		[[ -e "$path" || -L "$path" ]] || continue

		if [[ -L "$path" ]]; then
			target=$(readlink -f -- "$path" 2>/dev/null || true)
			if [[ "$target" == "$portable_dir/"* ]]; then
				rm -f -- "$path"
			fi
			continue
		fi

		if [[ -f "$path" ]] && grep -qF "portable_dir='$portable_dir'" "$path"; then
			rm -f -- "$path"
		fi
	done
}

remove_fonts() {
	local font_path
	local font_name

	[[ -d "$portable_dir/share/fonts/wps-office" ]] || return 0

	for font_path in "$portable_dir/share/fonts/wps-office/"*; do
		[[ -f "$font_path" ]] || continue
		font_name=$(basename "$font_path")
		if [[ -L $fonts_dir/$font_name && $(readlink "$fonts_dir/$font_name") == "$font_path" ]]; then
			unlink "$fonts_dir/$font_name"
		fi
	done
}

remove_mime_references() {
	[[ -f $portable_dir/bin/wps ]] || return 0
	local file entry id
	for file in "$HOME/.config/mimeapps.list" "$applications_dir/mimeapps.list"; do
		[[ -f $file && ! -L $file ]] || continue
		for entry in "${desktop_files[@]}"; do
			[[ ! -e $applications_dir/$entry && ! -L $applications_dir/$entry ]] || continue
			id=${entry%.desktop}
			if grep -qF "$entry" "$file"; then
				sed -i -E "/^[^#;][^=]*=/ { s/(=|;)${id}[.]desktop(;|$)/\\1/g; }" "$file"
			fi
		done
	done
}

purge_user_config() {
	[[ "$purge_user_data" == true ]] || return 0

	rm -rf -- "$HOME/.config/Kingsoft" "$HOME/.local/share/Kingsoft"
}

main() {
	ui_init
	while [[ $# -gt 0 ]]; do
		case "$1" in
		--yes)
			assume_yes=true
			shift
			;;
		--purge-user-data)
			purge_user_data=true
			shift
			;;
		--help | -h)
			usage
			return 0
			;;
		*)
			usage
			die "unknown argument: $1"
			;;
		esac
	done

	[[ -d "$portable_dir/office6" ]] || die "not a WPS portable directory: $portable_dir"
	[[ -f "$portable_dir/install-local.sh" ]] || die "install-local.sh not found under: $portable_dir"
	[[ -n "$portable_dir" && "$portable_dir" != "/" && "$portable_dir" != "$HOME" ]] || die "refusing to remove unsafe directory: $portable_dir"

	legacy=false
	if legacy_wps "$portable_dir"; then legacy=true
	else verified "$portable_dir" || die "Missing or changed installation record. Keep this directory and inspect it manually."
	fi
	confirm_uninstall
	if "$legacy"; then
		legacy_wps "$portable_dir" || die "Installation changed during confirmation."
	else verified "$portable_dir" || die "Installation changed during confirmation."
	fi
	remove_desktops
	remove_bin_wrappers
	remove_fonts
	remove_mime_references
	purge_user_config

	if command -v update-desktop-database >/dev/null 2>&1; then
		update-desktop-database "$applications_dir" 2>/dev/null || true
	fi

	if command -v fc-cache >/dev/null 2>&1; then
		fc-cache -f "$fonts_dir" 2>/dev/null || true
	fi

	if "$legacy"; then
		local backup
		backup=$(mktemp -d "${portable_dir%/*}/.wps-backup.XXXXXXXX")
		mv -T "$portable_dir" "$backup/wps-office"
		ui_row Backup "$backup/wps-office"
	else
		rm -rf -- "$portable_dir"
	fi
	ui_ok "WPS portable installation removed. Documents under ~/document were not touched."
}

main "$@"

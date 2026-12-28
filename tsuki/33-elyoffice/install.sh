#!/usr/bin/env bash
set -euo pipefail

root=
bin=${ELYOFFICE_BIN_DIR:-$HOME/.local/bin}
menu=${XDG_DATA_HOME:-$HOME/.local/share}/applications
config=${XDG_CONFIG_HOME:-$HOME/.config}
unit=$config/systemd/user/ely-engine-image@.service
apps=(ely-doc ely-table ely-show ely-pdf ely-mail ely-mark ely-tree)
force=false
uninstall=false
image=
set_default=false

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
	ui_title ElyOffice installer
	ui_heading Usage
	printf '  %s [--dir DIR | --path PATH] [--yes] [--force | --uninstall] [--appimage FILE]\n' "${0##*/}"
	ui_heading Location
	ui_row '--dir DIR' 'Append elyoffice to the parent directory'
	ui_row '--path PATH' 'Use the exact installation directory'
	ui_heading Actions
	ui_row '--yes' 'Skip prompts, always append elyoffice to --dir'
	ui_row '--force' 'Replace a managed installation'
	ui_row '--uninstall' 'Remove the program and keep user data'
	ui_row '--set-default' 'Use ElyOffice for supported files'
	ui_row '--appimage FILE' 'Use a local copy of the latest release (--asset FILE)'
	ui_row '-h, --help' 'Show this help'
}

die() {
	ui_error "$*"
	exit 1
}

download() {
	local api=https://api.github.com/repos/ELY-Open-Source/ElyOffice/releases/latest
	local digest url
	curl -fsSL --retry 3 "$api" -o "$stage/release.json"
	python3 - "$stage/release.json" "$(uname -m)" <<'PY' >"$stage/asset"
import json, sys, re
release = json.load(open(sys.argv[1]))
asset, = [a for a in release["assets"] if a["name"].endswith("-linux-" + sys.argv[2] + ".AppImage")]
digest = asset["digest"]
if not re.fullmatch("sha256:[0-9a-f]{64}", digest or ""):
    sys.exit("Missing release checksum")
print(digest[7:], asset["browser_download_url"])
PY
	read -r digest url <"$stage/asset"
	if [[ -n $image ]]; then
		cp -- "$image" "$stage/office.AppImage"
	else
		curl -fLsS --retry 3 "$url" -o "$stage/office.AppImage"
	fi
	(
		cd "$stage"
		printf '%s  office.AppImage\n' "$digest" | sha256sum -c -
		chmod +x office.AppImage
		./office.AppImage --appimage-extract >/dev/null
	)
	printf '%s\n' "$url" >"$stage/squashfs-root/.elyoffice-install"
}

prepare() {
	local dir=$stage/squashfs-root app
	[[ -x $dir/ely-doc/bin/ely-lok-worker && -d $dir/libreoffice/program ]] || die "Missing engine"
	mkdir "$dir/launchers"
	cat >"$dir/launchers/elyoffice" <<'SH'
#!/bin/sh
set -eu
root=$(dirname "$(dirname "$(readlink -f "$0")")")
export ELY_LOK_DIR="$root/libreoffice/program" ELY_LOK_WORKER="$root/ely-doc/bin/ely-lok-worker"
app=${0##*/}
if [ "$app" = elyoffice ]; then
    case ${1-} in
        ely-doc|ely-table|ely-show|ely-pdf|ely-mail|ely-mark|ely-tree) app=$1; shift ;;
        *) export ELY_PICK=1; app=ely-mark ;;
    esac
fi
exec "$root/$app/bin/$app" "$@"
SH
	chmod +x "$dir/launchers/elyoffice"
	for app in "${apps[@]}"; do
		[[ -x $dir/$app/bin/$app && -f $dir/$app/share/icons/hicolor/512x512/apps/$app.png ]] || die "Missing $app"
		ln -s elyoffice "$dir/launchers/$app"
		sed -e "s|^Exec=$app |Exec=$root/launchers/$app |" \
			-e "s|^Icon=.*|Icon=$root/$app/share/icons/hicolor/512x512/apps/$app.png|" \
			"$dir/$app/share/applications/$app.desktop" >"$dir/launchers/$app.desktop"
		desktop-file-validate "$dir/launchers/$app.desktop"
	done
}

# Keep previous handlers in order so removing our entries restores them.
associations() {
	python3 - "$config/mimeapps.list" "$root/launchers" "$uninstall" <<'PY'
import os, sys, tempfile
from pathlib import Path
target, launchers = map(Path, sys.argv[1:3])
remove = sys.argv[3] == "true"
lines = target.read_text().splitlines() if target.exists() else []
handlers = {}
for app in launchers.glob("ely-*.desktop"):
    for line in app.read_text().splitlines():
        if line.startswith("MimeType="):
            for mime in line[9:].split(";"):
                if mime and mime != "inode/directory" and not mime.startswith("x-scheme-handler/"):
                    handlers[mime] = app.name
for section in ("Default Applications", "Added Associations"):
    header = "[" + section + "]"
    if header not in lines:
        if remove:
            continue
        lines.append(header)
    start = lines.index(header) + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("[")), len(lines))
    current = []
    pending = handlers.copy()
    for line in lines[start:end]:
        key, _, value = line.partition("=")
        app = pending.pop(key, None)
        if not app or (remove and app not in value.split(";")):
            current.append(line)
            continue
        items = [v for v in value.split(";") if v and v != app]
        if not remove:
            items.insert(0, app)
        if items:
            current.append(key + "=" + ";".join(items) + ";")
    if not remove:
        current.extend(f"{k}={v};" for k,v in sorted(pending.items()))
    lines[start:end] = current
with tempfile.NamedTemporaryFile(mode="w", dir=target.parent, delete=False) as f:
    f.write("\n".join(lines) + "\n")
os.replace(f.name, target)
PY
}

review_changes() {
	local verb=create
	if [[ -f $root/.elyoffice-install ]]; then verb=replace; fi
	if "$uninstall"; then verb=remove; fi
	ui_heading Changes
	ui_row Directory "$root"
	ui_change "$verb" suite 'ElyDoc, Table, Show, PDF, Mail, Mark, Tree'
	ui_row Commands "$bin"
	ui_row Menu "$menu"
	if "$uninstall"; then
		ui_change remove defaults 'ElyOffice file associations'
	elif "$set_default"; then
		ui_change replace defaults 'Office documents, CSV, TSV, PDF, EPUB, Markdown and EML'
	else
		ui_change keep defaults 'Current file handlers'
	fi
	if [[ -f $unit ]]; then ui_row 'Login service' "$unit"; fi
	ui_change keep data 'Settings and user files'
	ui_confirm "$assume_yes"
}

integration() {
	local app dest
	for app in elyoffice "${apps[@]}"; do
		dest=$bin/$app
		if [[ $(readlink "$dest" || :) == "$root/launchers/$app" ]]; then
			unlink "$dest"
		fi
		if ! "$uninstall"; then ln -s "$root/launchers/$app" "$dest"; fi
		[[ $app != elyoffice ]] || continue
		dest=$menu/$app.desktop
		if "$uninstall"; then
			if cmp -s "$root/launchers/$app.desktop" "$dest"; then unlink "$dest"; fi
		else
			install -m644 "$root/launchers/$app.desktop" "$dest"
		fi
	done
	# Migrate existing AppImage login hooks only.
	if [[ -f $unit ]] && grep -Fq "ExecStart=/usr/bin/env \"$root/launchers/elyoffice\" %i engine" "$unit"; then
		if "$uninstall"; then
			for app in "${apps[@]}"; do
				dest=${unit%/*}/graphical-session.target.wants/ely-engine-image@$app.service
				if [[ $(readlink "$dest" || :) == "$unit" ]]; then unlink "$dest"; fi
			done
			unlink "$unit"
			systemctl --user daemon-reload
		fi
	elif ! "$uninstall" && grep -qsE '^ExecStart=/usr/bin/env ".*\.AppImage" %i engine$' "$unit"; then
		sed -i -E "s|^((ExecStart\|ExecStop)=/usr/bin/env )\".*\.AppImage\" |\\1\"$root/launchers/elyoffice\" |" "$unit"
		systemctl --user daemon-reload
	fi
	if "$uninstall" || "$set_default"; then associations; fi
	update-desktop-database "$menu"
	if command -v kbuildsycoca6 >/dev/null; then kbuildsycoca6; fi
}

main() {
	ui_init
	local app cmd
	while (($#)); do
		case $1 in
		--dir | --path)
			[[ -n ${2:-} && $2 != --* && -z $parent_dir && -z $root ]] || {
				ui_error "Specify one location with a value."
				exit 2
			}
			if [[ $1 == --dir ]]; then parent_dir=$2; else root=$2; fi
			shift
			;;
		--yes) assume_yes=true ;;
		--set-default) set_default=true ;;
		--appimage | --asset)
			[[ -n ${2:-} && $2 != --* ]] || {
				ui_error "Missing value for $1"
				return 2
			}
			image=$2
			shift
			;;
		--force) force=true ;;
		--uninstall) uninstall=true ;;
		-h | --help)
			usage
			return 0
			;;
		*)
			ui_error "Unknown option: $1"
			return 2
			;;
		esac
		shift
	done
	local operation=install
	if "$uninstall"; then operation=uninstall; fi
	ui_title ElyOffice "$operation"
	if "$force" && "$uninstall"; then
		ui_error "Choose --force or --uninstall."
		return 2
	fi
	local linked
	linked=$(readlink "$bin/elyoffice" || :)
	if [[ -z $root && -z $parent_dir && $linked == /*/launchers/elyoffice && -f ${linked%/launchers/elyoffice}/.elyoffice-install ]]; then root=${linked%/launchers/elyoffice}; fi
	ui_location elyoffice "$root" "$parent_dir" "$HOME/cargo/bin/elyoffice" "$assume_yes" "$uninstall"
	root=$ui_root
	for cmd in python3 update-desktop-database; do command -v "$cmd" >/dev/null || die "Missing $cmd"; done
	[[ ! -L $root && ! -L $config/mimeapps.list && ! -L $unit ]] || die "Unexpected symlink"
	root=$(realpath -m "$root")
	[[ $root != / && $root != "$HOME" && $root =~ ^/[a-zA-Z0-9_./+@-]+$ ]] || die "Unsafe or unsupported path"
	if [[ -e $root/.elyoffice-install || -L $root/.elyoffice-install ]]; then
		[[ ! -L $root/.elyoffice-install && -f $root/.elyoffice-install && -x $root/launchers/elyoffice ]] || die 'Invalid ElyOffice installation record'
		grep -Eq '^https://github.com/ELY-Open-Source/ElyOffice/releases/download/[^/]+/[^/]+\.AppImage$' "$root/.elyoffice-install" || die 'Invalid ElyOffice installation record'
	fi
	if "$uninstall"; then
		[[ -f $root/.elyoffice-install ]] || die "Unmanaged installation"
		review_changes
		integration
		rm -rf -- "$root"
		ui_ok 'ElyOffice uninstalled'
		return
	fi
	for cmd in curl sha256sum desktop-file-validate; do command -v "$cmd" >/dev/null || die "Missing $cmd"; done
	if [[ -d $root && -n $(ls -A "$root") ]]; then
		[[ -f $root/.elyoffice-install && $force == true ]] || die "Expected empty directory or managed install with --force"
	fi
	for app in elyoffice "${apps[@]}"; do
		if [[ -e $bin/$app || -L $bin/$app ]]; then
			[[ $(readlink "$bin/$app") == "$root/launchers/$app" ]] || die "Conflict: $bin/$app"
		fi
		if [[ -e $menu/$app.desktop || -L $menu/$app.desktop ]]; then
			[[ $force == true && ! -L $menu/$app.desktop && -f $menu/$app.desktop ]] || die "Conflict: $menu/$app.desktop"
			if ! cmp -s "$root/launchers/$app.desktop" "$menu/$app.desktop" && ! grep -Fq ".AppImage\" $app %" "$menu/$app.desktop"; then
				die "Modified desktop entry: $menu/$app.desktop"
			fi
		fi
	done
	review_changes
	mkdir -p "${root%/*}" "$bin" "$menu" "$config"
	stage=$(mktemp -d "${root%/*}/.elyoffice.XXXXXXXX")
	trap 'if [[ -d $stage/old ]]; then ui_warn "Previous installation kept at $stage/old"; else rm -rf -- "$stage"; fi' EXIT
	download
	prepare
	if [[ -f $root/.elyoffice-install ]]; then mv -T "$root" "$stage/old"; fi
	if ! mv -T "$stage/squashfs-root" "$root"; then
		if [[ -d $stage/old ]]; then
			trap - EXIT
			mv -T "$stage/old" "$root"
		fi
		return 1
	fi
	integration
	if [[ -d $stage/old ]]; then rm -rf -- "$stage/old"; fi
	ui_ok "Installed ElyOffice in $root"
}
main "$@"

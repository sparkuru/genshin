#!/usr/bin/env bash
set -Eeuo pipefail

readonly RELEASE_API='https://api.github.com/repos/ELY-Open-Source/ELYTerminal/releases/latest'

install_dir=''
force=false
uninstall=false
platform=''
tmp_dir=''
stage_dir=''
mount_dir=''
committed=false
rollback_count=0
rollback_targets=('')
rollback_backups=('')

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
	ui_title ELYTerminal installer
	ui_heading Usage
	printf '  %s [--dir DIR | --path PATH] [--yes] [--force | --uninstall]\n' "${0##*/}"
	ui_heading Location
	ui_row '--dir DIR' 'Append elyterminal to the parent directory'
	ui_row '--path PATH' 'Use the exact installation directory'
	ui_heading Actions
	ui_row '--yes' 'Skip prompts, always append elyterminal to --dir'
	ui_row '--force' 'Replace a managed installation'
	ui_row '--uninstall' 'Remove the program and keep user data'
	ui_row '-h, --help' 'Show this help'
	ui_heading Requirements
	printf '  Linux x86_64 or macOS Apple Silicon, curl and Python 3.\n  ELYTERMINAL_BIN_DIR overrides ~/.local/bin.\n'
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

detect_platform() {
	local system architecture
	system=$(uname -s)
	architecture=$(uname -m)
	case "$system/$architecture" in
	Linux/x86_64 | Linux/amd64) platform=linux ;;
	Darwin/arm64 | Darwin/aarch64) platform=macos ;;
	*) die "unsupported system architecture: $system/$architecture" ;;
	esac
}

cleanup() {
	local exit_status=$?
	if [[ -n "$mount_dir" ]]; then
		if ! hdiutil detach "$mount_dir" >/dev/null; then
			warn "could not detach disk image at $mount_dir; temporary files were retained"
			tmp_dir=''
		fi
	fi
	if [[ "$committed" == false && "$rollback_count" -gt 0 ]]; then
		rollback_changes
		stage_dir=''
	fi
	if [[ -n "$stage_dir" && -d "$stage_dir" ]]; then
		rm -rf -- "$stage_dir"
	fi
	if [[ -n "$tmp_dir" && -d "$tmp_dir" ]]; then
		rm -rf -- "$tmp_dir"
	fi
	return "$exit_status"
}

record_replacement() {
	local path=$1 backup='' next
	next=$((rollback_count + 1))
	if [[ -e "$path" || -L "$path" ]]; then
		[[ "$force" == true ]] || die "path appeared during installation: $path (pass --force to replace it)"
		if [[ "$platform" == macos && "$path" == "$install_dir/ELYTerminal.app" ]]; then
			[[ -d "$path" && ! -L "$path" ]] || die "refusing to replace non-application path: $path"
		else
			[[ ! -d "$path" ]] || die "refusing to replace directory: $path"
		fi
		backup="$stage_dir/backup-$next"
		mv -- "$path" "$backup"
	fi
	rollback_targets[next]=$path
	rollback_backups[next]=$backup
	rollback_count=$next
}

replace_staged() {
	local source=$1 destination=$2
	record_replacement "$destination"
	mv -- "$source" "$destination"
}

rollback_changes() {
	local index=$rollback_count path backup displaced
	warn 'installation failed; restoring previously existing paths'
	while [[ "$index" -gt 0 ]]; do
		path=${rollback_targets[$index]}
		backup=${rollback_backups[$index]}
		displaced="$stage_dir/failed-$index"
		if [[ -e "$path" || -L "$path" ]]; then
			if ! mv -- "$path" "$displaced"; then
				warn "could not move partial installation aside: $path"
			fi
		fi
		if [[ -n "$backup" ]]; then
			if [[ -e "$path" || -L "$path" ]]; then
				warn "could not restore $path; original remains at $backup"
			elif ! mv -- "$backup" "$path"; then
				warn "could not restore $path; original remains at $backup"
			fi
		fi
		index=$((index - 1))
	done
	warn "retained installation recovery files in $stage_dir"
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
	if [[ -n $4 ]]; then
		ui_change "$verb" desktop "$4"
		ui_change "$verb" icon "$5"
	fi
	ui_change keep data 'Settings and user files'
	ui_confirm "$assume_yes"
}

assert_replaceable() {
	local path=$1
	if [[ -e "$path" || -L "$path" ]]; then
		[[ "$force" == true ]] || die "path already exists: $path (pass --force to replace it)"
		[[ ! -d "$path" ]] || die "refusing to replace directory: $path"
	fi
}

release_metadata() {
	local asset_name=$1
	local metadata_path=$2
	curl --silent --show-error --fail --location --retry 3 --output "$tmp_dir/release.json" "$RELEASE_API"
	python3 - "$tmp_dir/release.json" "$asset_name" >"$metadata_path" <<'PY'
import json
import re
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as source:
        release = json.load(source)
    tag = release["tag_name"]
    if not re.fullmatch(r"v[0-9]+(?:\.[0-9]+){2}(?:[-+][A-Za-z0-9.-]+)?", tag):
        raise ValueError("unexpected release tag")
    matches = [asset for asset in release["assets"] if asset.get("name") == sys.argv[2]]
    if len(matches) != 1:
        raise ValueError("the release does not contain exactly one matching asset")
    asset = matches[0]
    expected_url = (
        "https://github.com/ELY-Open-Source/ELYTerminal/releases/download/"
        + tag + "/" + sys.argv[2]
    )
    if asset.get("browser_download_url") != expected_url:
        raise ValueError("unexpected release download URL")
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise ValueError("release asset has no SHA-256 digest")
    print(tag, expected_url, digest[7:].lower(), sep="\t")
except (OSError, ValueError, KeyError, TypeError) as error:
    sys.exit(f"Invalid release metadata: {error}")
PY
}

verify_download() {
	python3 - "$1" "$2" <<'PY'
import hashlib
import hmac
import sys

digest = hashlib.sha256()
with open(sys.argv[1], "rb") as source:
    for chunk in iter(lambda: source.read(1024 * 1024), b""):
        digest.update(chunk)
if not hmac.compare_digest(digest.hexdigest(), sys.argv[2]):
    sys.exit("Downloaded release failed SHA-256 verification")
PY
}

extract_linux_assets() {
	python3 - "$1" "$2" "$3" "$4" <<'PY'
import shutil
import sys
import tarfile
from pathlib import Path

archive_path, version, output_dir, executable = sys.argv[1:]
if any(ord(char) < 32 or ord(char) == 127 for char in executable):
    sys.exit("Installation path cannot contain control characters")
root = f"ELYTerminal-{version}-linux-x86_64"
names = ["elyterminal", "com.zacharyzhang.elyterminal.desktop", "com.zacharyzhang.elyterminal.svg"]
with tarfile.open(archive_path, "r:gz") as archive:
    for name in names:
        matches = [member for member in archive.getmembers() if member.name == f"{root}/{name}"]
        if len(matches) != 1 or not matches[0].isreg():
            sys.exit(f"Release archive does not contain the expected {name}")
        source = archive.extractfile(matches[0])
        if source is None:
            sys.exit(f"Release asset could not be read: {name}")
        with source, open(Path(output_dir) / name, "wb") as output:
            shutil.copyfileobj(source, output)

desktop_path = Path(output_dir) / names[1]
desktop = desktop_path.read_text(encoding="utf-8")
lines = desktop.splitlines()
if lines.count("[Desktop Entry]") != 1 or sum(line.startswith("Exec=") for line in lines) != 1:
    sys.exit("Release desktop entry has an unexpected format")
def quote(value):
    escaped = value.replace("%", "%%")
    for char in ('\\', '"', '`', '$'):
        escaped = escaped.replace(char, '\\' + char)
    return ('"' + escaped + '"').replace('\\', '\\\\')

command = ' '.join(map(quote, ['/bin/sh', '-c', 'exec "$@"', 'elyterminal', executable]))
desktop = "\n".join(f"Exec={command}" if line.startswith("Exec=") else line for line in lines) + "\n"
desktop_path.write_text(desktop, encoding="utf-8")
PY
	chmod 755 "$3/elyterminal"
}

write_marker() {
	python3 - "$1" "$platform" "$2" "$3" "$4" "$5" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

marker, platform, desktop_file, desktop_path, icon_file, icon_path = sys.argv[1:]
data = {"format": "elyterminal-install-v2", "platform": platform}
if platform == "linux":
    data["desktop"] = {"path": desktop_path, "sha256": hashlib.sha256(Path(desktop_file).read_bytes()).hexdigest()}
    data["icon"] = {"path": icon_path, "sha256": hashlib.sha256(Path(icon_file).read_bytes()).hexdigest()}
Path(marker).write_text(json.dumps(data) + "\n", encoding="utf-8")
PY
}

read_marker() {
	python3 - "$1" "$platform" "$2" "$3" <<'PY'
import json
import re
import sys
from pathlib import Path

marker, platform, desktop_path, icon_path = sys.argv[1:]
try:
    data = json.loads(Path(marker).read_text(encoding="utf-8"))
    if data.get("format") != "elyterminal-install-v2" or data.get("platform") != platform:
        raise ValueError("unexpected format or platform")
    hashes = []
    if platform == "linux":
        for key, expected in (("desktop", desktop_path), ("icon", icon_path)):
            record = data[key]
            if record["path"] != expected:
                raise ValueError("XDG_DATA_HOME differs from the installation")
            digest = record["sha256"]
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("invalid digest")
            hashes.append(digest)
    print("\t".join(hashes) if hashes else "-\t-")
except (OSError, ValueError, KeyError, TypeError) as error:
    sys.exit(f"Invalid installation marker: {error}")
PY
}

remove_unchanged() {
	local path=$1 expected=$2
	[[ -e "$path" || -L "$path" ]] || return 0
	if ! python3 - "$path" "$expected" <<'PY'; then
import hashlib
import os
import stat
import sys

path, expected = sys.argv[1:]
try:
    before = os.lstat(path)
    if not stat.S_ISREG(before.st_mode):
        sys.exit(1)
    with open(path, "rb") as source:
        digest = hashlib.sha256(source.read()).hexdigest()
        opened = os.fstat(source.fileno())
    after = os.lstat(path)
    if digest != expected or (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_size) != (opened.st_dev, opened.st_ino, opened.st_mtime_ns, opened.st_size) or (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_size) != (after.st_dev, after.st_ino, after.st_mtime_ns, after.st_size):
        sys.exit(1)
    os.unlink(path)
except OSError:
    sys.exit(1)
PY
		warn "leaving changed or unreadable file: $path"
	fi
}

install_application() {
	local bin_dir=$1 bin_link=$2 target=$3 marker=$4 desktop_path=$5 icon_path=$6
	local asset_name archive metadata release_tag asset_url digest executable
	local archived_release="$install_dir/ELYTerminal-linux-x86_64.tar.gz"

	executable=$target
	if [[ "$platform" == macos ]]; then
		executable="$target/Contents/MacOS/elyterminal"
		asset_name='ELYTerminal-macos-arm64.dmg'
		if [[ -e "$target" || -L "$target" ]]; then
			[[ "$force" == true ]] || die "path already exists: $target (pass --force to replace it)"
			[[ -d "$target" && ! -L "$target" ]] || die "refusing to replace non-application path: $target"
		fi
	else
		asset_name='ELYTerminal-linux-x86_64.tar.gz'
		assert_replaceable "$target"
		assert_replaceable "$archived_release"
		assert_replaceable "$desktop_path"
		assert_replaceable "$icon_path"
	fi
	assert_replaceable "$marker"
	if [[ "$bin_link" != "$executable" ]]; then
		assert_replaceable "$bin_link"
	fi

	if [[ -L $target || -L $archived_release || -L $desktop_path || -L $icon_path ]]; then die 'Unexpected symlink in installation'; fi
	if [[ -e $marker || -L $marker ]]; then
		[[ -f $marker && ! -L $marker ]] || die "Invalid marker: $marker"
		local hashes desktop_hash icon_hash
		hashes=$(read_marker "$marker" "$desktop_path" "$icon_path") || die 'Invalid installation record'
		IFS=$'\t' read -r desktop_hash icon_hash <<<"$hashes"
		if [[ $platform == linux ]]; then
			if [[ -e $desktop_path ]]; then verify_download "$desktop_path" "$desktop_hash" || die 'Modified desktop entry'; fi
			if [[ -e $icon_path ]]; then verify_download "$icon_path" "$icon_hash" || die 'Modified icon'; fi
		fi
	elif [[ -e $target || -e $archived_release || -e $desktop_path || -e $icon_path ]]; then
		die 'Unmanaged installation. Choose an unused directory and desktop entries.'
	fi
	if [[ $bin_link != "$executable" && (-e $bin_link || -L $bin_link) ]]; then
		[[ -L $bin_link && $(readlink "$bin_link") == "$executable" ]] || die "Unmanaged command: $bin_link"
	fi
	review_changes "$target" "$bin_link" "$executable" "$desktop_path" "$icon_path"
	mkdir -p -- "$install_dir" "$bin_dir"
	tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/elyterminal-install.XXXXXXXX")
	trap cleanup EXIT
	stage_dir=$(mktemp -d "$install_dir/.elyterminal-stage.XXXXXXXX")
	metadata="$tmp_dir/metadata"
	release_metadata "$asset_name" "$metadata" || die 'could not read release metadata'
	IFS=$'\t' read -r release_tag asset_url digest <"$metadata"
	archive="$tmp_dir/$asset_name"
	curl --silent --show-error --fail --location --retry 3 --output "$archive" "$asset_url"
	verify_download "$archive" "$digest" || die 'release verification failed'

	if [[ "$platform" == linux ]]; then
		extract_linux_assets "$archive" "${release_tag#v}" "$stage_dir" "$target"
		cp -- "$archive" "$stage_dir/release.tar.gz"
		write_marker "$stage_dir/marker" "$stage_dir/com.zacharyzhang.elyterminal.desktop" "$desktop_path" "$stage_dir/com.zacharyzhang.elyterminal.svg" "$icon_path"
		mkdir -p -- "${desktop_path%/*}" "${icon_path%/*}"
		replace_staged "$stage_dir/elyterminal" "$target"
		replace_staged "$stage_dir/release.tar.gz" "$archived_release"
		replace_staged "$stage_dir/com.zacharyzhang.elyterminal.desktop" "$desktop_path"
		replace_staged "$stage_dir/com.zacharyzhang.elyterminal.svg" "$icon_path"
	else
		mkdir -- "$tmp_dir/mount"
		hdiutil attach -nobrowse -readonly -mountpoint "$tmp_dir/mount" "$archive" >/dev/null
		mount_dir="$tmp_dir/mount"
		[[ -x "$mount_dir/ELYTerminal.app/Contents/MacOS/elyterminal" ]] || die 'disk image does not contain ELYTerminal.app'
		ditto "$mount_dir/ELYTerminal.app" "$stage_dir/ELYTerminal.app"
		write_marker "$stage_dir/marker" '' '' '' ''
		replace_staged "$stage_dir/ELYTerminal.app" "$target"
	fi

	replace_staged "$stage_dir/marker" "$marker"
	if [[ "$bin_link" != "$executable" ]]; then
		record_replacement "$bin_link"
		ln -s -- "$executable" "$bin_link"
	fi
	committed=true
	info "ELYTerminal $release_tag installed"
	ui_row Application "$target"
	ui_row Command "$bin_link"
	if [[ "$platform" == linux ]]; then
		ui_row Release "$archived_release"
		ui_row Menu "$desktop_path"
	fi
	case ":${PATH:-}:" in
	*":$bin_dir:"*) ;;
	*) warn "$bin_dir is not on PATH" ;;
	esac
}

uninstall_application() {
	local bin_link=$1 target=$2 marker=$3 desktop_path=$4 icon_path=$5 executable recorded desktop_hash icon_hash
	executable=$target
	if [[ "$platform" == macos ]]; then
		executable="$target/Contents/MacOS/elyterminal"
	fi
	[[ -f "$marker" && ! -L "$marker" ]] || die "installation marker not found: $marker"
	recorded=$(read_marker "$marker" "$desktop_path" "$icon_path") || die "cannot read installation marker: $marker"
	IFS=$'\t' read -r desktop_hash icon_hash <<<"$recorded"
	if [[ "$platform" == macos ]]; then
		[[ -d "$target" && ! -L "$target" ]] || die "application bundle not found: $target"
	else
		[[ -f "$target" && ! -L "$target" ]] || die "application binary not found: $target"
	fi

	review_changes "$target" "$bin_link" "$executable" "$desktop_path" "$icon_path"
	if [[ "$bin_link" != "$executable" && (-e "$bin_link" || -L "$bin_link") ]]; then
		if [[ -L "$bin_link" && "$(readlink -- "$bin_link")" == "$executable" ]]; then
			rm -- "$bin_link"
		else
			warn "leaving command link unchanged: $bin_link"
		fi
	fi
	if [[ "$platform" == macos ]]; then
		rm -rf -- "$target"
	else
		rm -- "$target"
		remove_unchanged "$desktop_path" "$desktop_hash"
		remove_unchanged "$icon_path" "$icon_hash"
		if [[ -f "$install_dir/ELYTerminal-linux-x86_64.tar.gz" && ! -L "$install_dir/ELYTerminal-linux-x86_64.tar.gz" ]]; then
			rm -- "$install_dir/ELYTerminal-linux-x86_64.tar.gz"
		fi
	fi
	rm -- "$marker"
	info 'ELYTerminal uninstalled; settings and other files were preserved'
}

main() {
	ui_init
	local command bin_dir bin_link target marker data_dir desktop_path='' icon_path=''
	parse_arguments "$@"
	local operation=install
	if "$uninstall"; then operation=uninstall; fi
	ui_title ELYTerminal "$operation"
	local linked
	linked=$(readlink "${ELYTERMINAL_BIN_DIR:-$HOME/.local/bin}/elyterminal" || :)
	if [[ -z $install_dir && -z $parent_dir && $linked == /*/elyterminal ]]; then
		linked=${linked%/elyterminal}
		linked=${linked%/ELYTerminal.app/Contents/MacOS}
		if [[ -f $linked/.elyterminal-installed ]]; then install_dir=$linked; fi
	fi
	ui_location elyterminal "$install_dir" "$parent_dir" "$HOME/cargo/bin/elyterminal" "$assume_yes" "$uninstall"
	install_dir=$ui_root
	for command in uname python3 mkdir rm mv readlink; do
		require_command "$command"
	done
	detect_platform
	install_dir=$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$install_dir")
	[[ -n "$install_dir" && "$install_dir" != / ]] || die 'refusing to use the filesystem root as the installation directory'
	bin_dir="${ELYTERMINAL_BIN_DIR:-${HOME:?HOME is not set}/.local/bin}"
	bin_dir=$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$bin_dir")
	bin_link="$bin_dir/elyterminal"
	marker="$install_dir/.elyterminal-installed"
	if [[ "$platform" == macos ]]; then
		target="$install_dir/ELYTerminal.app"
	else
		target="$install_dir/elyterminal"
		data_dir="${XDG_DATA_HOME:-${HOME:?HOME is not set}/.local/share}"
		[[ "$data_dir" == /* ]] || die 'XDG_DATA_HOME must be an absolute path'
		data_dir=$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$data_dir")
		desktop_path="$data_dir/applications/com.zacharyzhang.elyterminal.desktop"
		icon_path="$data_dir/icons/hicolor/scalable/apps/com.zacharyzhang.elyterminal.svg"
	fi
	if [[ "$uninstall" == true ]]; then
		uninstall_application "$bin_link" "$target" "$marker" "$desktop_path" "$icon_path"
		return
	fi
	for command in curl mktemp cp chmod ln; do
		require_command "$command"
	done
	if [[ "$platform" == macos ]]; then
		require_command hdiutil
		require_command ditto
	fi
	install_application "$bin_dir" "$bin_link" "$target" "$marker" "$desktop_path" "$icon_path"
}

main "$@"

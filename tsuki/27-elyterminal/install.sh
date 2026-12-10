#!/usr/bin/env bash
set -Eeuo pipefail

readonly SCRIPT_NAME=${0##*/}
readonly RELEASE_API='https://api.github.com/repos/ELY-Open-Source/ELYTerminal/releases/latest'
readonly STYLE_RESET=$'\033[0m'
readonly STYLE_TITLE=$'\033[1;36m'
readonly STYLE_SUCCESS=$'\033[0;32m'
readonly STYLE_WARNING=$'\033[1;33m'
readonly STYLE_ERROR=$'\033[1;31m'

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

color_text() {
	local style=$1
	local message=$2
	if [[ -n "${NO_COLOR:-}" || ! -t 1 ]]; then
		printf '%s' "$message"
	else
		printf '%s%s%s' "$style" "$message" "$STYLE_RESET"
	fi
}

usage() {
	printf '%s\n' "$(color_text "$STYLE_TITLE" 'Install ELYTerminal:')"
	printf '  %s --path <directory> [--force]\n' "$SCRIPT_NAME"
	printf '  %s --uninstall --path <directory>\n\n' "$SCRIPT_NAME"
	printf '  --path <directory>  Directory for the application (required).\n'
	printf '  --force             Replace existing installation paths and command link.\n'
	printf '  --uninstall         Remove the installation, preserving settings and other files.\n'
	printf '  --help              Show this help.\n\n'
	printf 'Installs Linux x86_64 or macOS Apple Silicon releases without sudo.\n'
	printf 'Requires curl and Python 3; Linux also needs the desktop runtime libraries.\n'
	printf 'ELYTERMINAL_BIN_DIR overrides ~/.local/bin for the command link.\n'
}

info() {
	printf '%s\n' "$(color_text "$STYLE_SUCCESS" "$*")"
}

warn() {
	printf '%s\n' "$(color_text "$STYLE_WARNING" "Warning: $*")" >&2
}

die() {
	printf '%s\n' "$(color_text "$STYLE_ERROR" "Error: $*")" >&2
	exit 1
}

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

parse_arguments() {
	while [[ $# -gt 0 ]]; do
		case "$1" in
		--path)
			[[ $# -ge 2 && -n "$2" && "$2" != --* ]] || die '--path requires a directory'
			[[ -z "$install_dir" ]] || die '--path may only be specified once'
			install_dir=$2
			shift 2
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
		*) die "unknown argument: $1" ;;
		esac
	done
	[[ -n "$install_dir" ]] || die 'an installation directory is required; pass --path <directory>'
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
	curl --fail --location --retry 3 --output "$tmp_dir/release.json" "$RELEASE_API"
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

	mkdir -p -- "$install_dir" "$bin_dir"
	tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/elyterminal-install.XXXXXXXX")
	trap cleanup EXIT
	stage_dir=$(mktemp -d "$install_dir/.elyterminal-stage.XXXXXXXX")
	metadata="$tmp_dir/metadata"
	release_metadata "$asset_name" "$metadata" || die 'could not read release metadata'
	IFS=$'\t' read -r release_tag asset_url digest <"$metadata"
	archive="$tmp_dir/$asset_name"
	curl --fail --location --retry 3 --output "$archive" "$asset_url"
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
	printf '  Application: %s\n' "$target"
	printf '  Command:     %s\n' "$bin_link"
	if [[ "$platform" == linux ]]; then
		printf '  Release:     %s\n' "$archived_release"
		printf '  Menu entry:  %s\n' "$desktop_path"
		printf 'Linux runtime libraries and a graphical desktop are required.\n'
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
	local command bin_dir bin_link target marker data_dir desktop_path='' icon_path=''
	parse_arguments "$@"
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

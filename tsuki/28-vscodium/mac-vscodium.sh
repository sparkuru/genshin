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

readonly STYLE_RESET=$'\033[0m'
readonly STYLE_SUCCESS=$'\033[0;32m'

work_dir=''
staged_file=''
staging_dir=''
backup_dir=''
transaction_active=false
preserve_work_dir=false
current_id=''
current_version=''
current_platform=''
transaction_dir=''
transaction_extensions_dir=''
app_restore_path=''
app_backup_path=''

print_line() {
	local stream=$1 style=$2 message=$3
	if [[ -t "$stream" && ! ${NO_COLOR+x} && ${TERM:-dumb} != dumb ]]; then
		printf '%s%s%s\n' "$style" "$message" "$STYLE_RESET" >&"$stream"
	else
		printf '%s\n' "$message" >&"$stream"
	fi
}

die() { ui_error "$*"; exit 1; }
warn() { ui_warn "$*"; }
require_command() { command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"; }

usage() {
	ui_title VSCodium 'Apple Silicon macOS'
	ui_heading Usage
	ui_row install '--archive FILE [--path APP | --dir PARENT] [--force] [--yes]'
	ui_row upgrade '[--path APP | --dir PARENT] [--check] [--yes]'
	ui_row remove '[--path APP | --dir PARENT] [--yes]'
	ui_row 'local sync' '[settings|keybindings|extensions]   Repository -> local'
	ui_row 'repo sync' '[settings|keybindings|extensions]   Local -> repository'
	ui_row 'update extensions' '[--check] [options]'
	ui_heading Options
	ui_row '--path APP' 'Exact bundle path (default /Applications/VSCodium.app)'
	ui_row '--dir PARENT' 'Append VSCodium.app to this directory'
	ui_row '--force' 'Replace the installed app with a backup'
	ui_row '--yes' 'Skip prompts and use --dir literally as a parent'
	ui_row '--link' 'Link local settings to repository files'
	ui_row '--user-dir DIR' 'VSCodium User directory'
	ui_row '--extensions-dir' 'VSCodium extensions directory'
	ui_row '--codium-bin FILE' 'VSCodium CLI (also configurable with CODIUM_BIN)'
	ui_row '--check' 'Check application or extension updates'
	ui_row '-h, --help' 'Show this help'
}

review_app() {
	local verb=$1
	ui_heading Changes
	ui_change "$verb" application "$app_path"
	if [[ $verb != create ]]; then ui_change create backup "$app_path.backup.XXXXXXXX"; fi
	ui_change keep data 'Settings and extensions'
	ui_confirm "$yes"
	if [[ $verb == create ]]; then
		[[ ! -e $app_path && ! -L $app_path ]] || die 'Application changed. Review it again.'
	else
		assert_app "$app_path"
		assert_app_stopped
	fi
}

python_helper() {
	python3 - "$@" <<'PY'
from __future__ import annotations

import json
import posixpath
import re
import stat
import sys
import urllib.parse
import xml.etree.ElementTree as element_tree
import zipfile


def version_key(value: str) -> tuple:
    """Return a comparable semantic version key."""
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?", value)
    if not match:
        raise ValueError(f"invalid version: {value}")
    core = tuple(int(part) for part in match.group(1, 2, 3))
    prerelease = match.group(4)
    if not prerelease:
        return core + (1, ())
    parts = tuple((0, int(part)) if part.isdigit() else (1, part) for part in prerelease.split("."))
    return core + (0, parts)


def archive_entries(archive: zipfile.ZipFile, root: str | None, allow_links: bool) -> None:
    """Reject unsafe ZIP paths and unsafe symbolic links before extraction."""
    names = set()
    links = {}
    for entry in archive.infolist():
        name = entry.filename.rstrip("/")
        parts = name.split("/")
        if not name or name.startswith("/") or "\\" in name or any(part in ("", ".", "..") for part in parts):
            raise ValueError(f"unsafe ZIP path: {entry.filename}")
        if root and parts[0] not in (root, "__MACOSX"):
            raise ValueError(f"unexpected ZIP path: {entry.filename}")
        if name in names:
            raise ValueError(f"duplicate ZIP entry: {name}")
        names.add(name)
        if stat.S_ISLNK(entry.external_attr >> 16):
            if not allow_links or entry.file_size > 4096:
                raise ValueError(f"unsupported ZIP symbolic link: {name}")
            target = archive.read(entry).decode("utf-8")
            if not target or target.startswith("/") or "\\" in target:
                raise ValueError(f"unsafe ZIP symbolic link: {name}")
            links[name] = target
    for name in names:
        parent = posixpath.dirname(name)
        while parent:
            if parent in links:
                raise ValueError(f"ZIP entry is nested under a symbolic link: {name}")
            parent = posixpath.dirname(parent)
    for name, target in links.items():
        pending = posixpath.dirname(name).split("/") + target.split("/")
        resolved = []
        followed = 0
        while pending:
            part = pending.pop(0)
            if part in ("", "."):
                continue
            if part == "..":
                if len(resolved) <= 1:
                    raise ValueError(f"ZIP symbolic link escapes application: {name}")
                resolved.pop()
                continue
            resolved.append(part)
            if root and resolved[0] != root:
                raise ValueError(f"ZIP symbolic link escapes application: {name}")
            current = "/".join(resolved)
            if current in links:
                followed += 1
                if followed > len(links):
                    raise ValueError(f"cyclic ZIP symbolic link: {name}")
                resolved.pop()
                pending = links[current].split("/") + pending
    bad = archive.testzip()
    if bad:
        raise ValueError(f"corrupt ZIP entry: {bad}")


def read_json(path: str) -> dict:
    """Load a JSON object."""
    with open(path, encoding="utf-8") as source:
        value = json.load(source)
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def release_fields(path: str) -> None:
    """Select the expected stable VSCodium release asset."""
    release = read_json(path)
    tag = release.get("tag_name", "")
    version = tag[1:] if tag.startswith("v") else tag
    version_key(version)
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("latest release is not stable")
    asset_name = f"VSCodium-darwin-arm64-{version}.zip"
    url = f"https://github.com/VSCodium/vscodium/releases/download/{tag}/{asset_name}"
    assets = [asset for asset in release.get("assets", []) if asset.get("name") == asset_name]
    if len(assets) != 1 or assets[0].get("browser_download_url") != url:
        raise ValueError(f"release has no matching asset: {asset_name}")
    digest = assets[0].get("digest") or ""
    if digest and not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise ValueError("invalid release SHA-256 digest")
    checksums = [asset for asset in release.get("assets", []) if asset.get("name") == asset_name + ".sha256"]
    checksum_url = url + ".sha256" if len(checksums) == 1 and checksums[0].get("browser_download_url") == url + ".sha256" else ""
    if not digest and not checksum_url:
        raise ValueError("release has no SHA-256 checksum")
    print(version, url, digest[7:].lower(), checksum_url, sep="\n")


def metadata_fields(path: str, extension_id: str, platform: str) -> None:
    """Validate Open VSX metadata and emit the version and download URL."""
    metadata = read_json(path)
    namespace, name = extension_id.split(".", 1)
    if str(metadata.get("namespace", "")).lower() != namespace.lower() or str(metadata.get("name", "")).lower() != name.lower():
        raise ValueError("Open VSX extension identity mismatch")
    if (metadata.get("targetPlatform") or "universal") not in (platform, "universal"):
        raise ValueError("Open VSX returned an incompatible target platform")
    version = metadata.get("version", "")
    version_key(version)
    url = metadata.get("files", {}).get("download", "")
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "open-vsx.org" or not parsed.path.startswith("/api/"):
        raise ValueError("unsupported VSIX download URL")
    print(version, url, sep="\n")


def validate_vsix(path: str, extension_id: str, version: str, platform: str) -> None:
    """Validate a VSIX archive and its extension identity."""
    with zipfile.ZipFile(path) as archive:
        archive_entries(archive, None, False)
        package = json.loads(archive.read("extension/package.json"))
        actual_id = f"{package.get('publisher', '')}.{package.get('name', '')}"
        if actual_id.lower() != extension_id.lower() or package.get("version") != version:
            raise ValueError("VSIX identity or version mismatch")
        manifest = element_tree.fromstring(archive.read("extension.vsixmanifest"))
        identities = [item for item in manifest.iter() if item.tag.split("}")[-1] == "Identity"]
        if len(identities) != 1 or identities[0].get("TargetPlatform", "universal") not in (platform, "universal"):
            raise ValueError("VSIX target platform mismatch")


def main() -> int:
    """Run the requested validation operation."""
    operation, *args = sys.argv[1:]
    if operation == "newer":
        print("yes" if not args[1] or version_key(args[0]) > version_key(args[1]) else "no")
    elif operation == "release":
        release_fields(*args)
    elif operation == "metadata":
        metadata_fields(*args)
    elif operation == "app-archive":
        with zipfile.ZipFile(args[0]) as archive:
            archive_entries(archive, "VSCodium.app", True)
    elif operation == "vsix":
        validate_vsix(*args)
    elif operation == "checksum":
        with open(args[0], encoding="utf-8") as source:
            checksum = source.read().strip()
        match = re.fullmatch(r"([0-9a-fA-F]{64})(?:\s+\*?([^\r\n]+))?", checksum)
        if not match or (match.group(2) and match.group(2) != args[1]):
            raise ValueError("invalid SHA-256 checksum file")
        print(match.group(1).lower())
    else:
        raise ValueError(f"unknown operation: {operation}")
    return 0


try:
    sys.exit(main())
except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, zipfile.BadZipFile, element_tree.ParseError) as error:
    print(f"Error: {error}", file=sys.stderr)
    sys.exit(1)
PY
}

cleanup() {
	local status=$?
	trap - EXIT
	if [[ "$transaction_active" == true ]]; then
		if restore_extension; then
			warn "restored $current_id after interruption"
		else
			warn "rollback failed for $current_id; backup retained at $transaction_dir"
			preserve_work_dir=true
			status=1
		fi
	fi
	if [[ -n "$app_restore_path" && -n "$app_backup_path" && ! -e "$app_restore_path" && -d "$app_backup_path" ]]; then
		if mv -- "$app_backup_path" "$app_restore_path"; then
			warn "restored application after interruption: $app_restore_path"
		else
			warn "application rollback failed; restore from $app_backup_path"
			status=1
		fi
	fi
	if [[ -n "$staged_file" && ( -e "$staged_file" || -L "$staged_file" ) ]]; then
		rm -f -- "$staged_file" || warn "could not remove temporary file: $staged_file"
	fi
	if [[ -n "$staging_dir" && -d "$staging_dir" ]]; then
		rm -rf -- "$staging_dir" || warn "could not remove staging directory: $staging_dir"
	fi
	if [[ -n "$work_dir" && -d "$work_dir" && "$preserve_work_dir" == false ]]; then
		rm -rf -- "$work_dir" || warn "could not remove temporary directory: $work_dir"
	elif [[ -n "$work_dir" && "$preserve_work_dir" == true ]]; then
		warn "temporary files retained at $work_dir"
	fi
	exit "$status"
}

make_work_dir() {
	if [[ -z "$work_dir" ]]; then
		work_dir=$(mktemp -d "${TMPDIR:-/tmp}/vscodium-mac.XXXXXXXX")
	fi
}

resolve_codium() {
	local candidate target count=0
	if [[ -z "$codium_bin" ]]; then
		for candidate in /Applications/VSCodium.app/Contents/Resources/app/bin/codium \
			"$HOME/Applications/VSCodium.app/Contents/Resources/app/bin/codium"; do
			if [[ -x "$candidate" ]]; then codium_bin=$candidate; break; fi
		done
	fi
	if [[ -z "$codium_bin" ]]; then
		codium_bin=$(command -v codium 2>/dev/null) || codium_bin=''
	fi
	[[ -n "$codium_bin" ]] || return 1
	if [[ "$codium_bin" != */* ]]; then
		codium_bin=$(command -v "$codium_bin") || return 1
	fi
	[[ -x "$codium_bin" && ! -d "$codium_bin" ]] || return 1
	candidate=$codium_bin
	while [[ -L "$candidate" ]]; do
		count=$((count + 1))
		[[ "$count" -le 40 ]] || return 1
		target=$(readlink "$candidate") || return 1
		if [[ "$target" == /* ]]; then candidate=$target; else candidate=${candidate%/*}/$target; fi
	done
	candidate=$(CDPATH='' cd -- "$(dirname -- "$candidate")" && pwd -P)/${candidate##*/}
	codium_bin=$candidate
}

configure_directories() {
	local portable='' app_path
	if [[ -n ${VSCODE_PORTABLE:-} && -d "$VSCODE_PORTABLE" ]]; then
		portable=$VSCODE_PORTABLE
	elif [[ "$codium_bin" == */Contents/Resources/app/bin/codium ]]; then
		app_path=${codium_bin%/Contents/Resources/app/bin/codium}
		if [[ -d "${app_path%/*}/codium-portable-data" ]]; then
			portable="${app_path%/*}/codium-portable-data"
		fi
	fi
	if [[ -n "$portable" ]]; then
		[[ -n "$user_dir" ]] || user_dir="$portable/user-data/User"
		if [[ -n "$extensions_dir" && "$extensions_dir" != "$portable/extensions" ]]; then
			die "portable VSCodium overrides --extensions-dir; use $portable/extensions"
		fi
		extensions_dir="$portable/extensions"
	else
		[[ -n "$user_dir" ]] || user_dir="$HOME/Library/Application Support/VSCodium/User"
		[[ -n "$extensions_dir" ]] || extensions_dir=${VSCODE_EXTENSIONS:-"$HOME/.vscode-oss/extensions"}
	fi
	[[ ! -e "$extensions_dir" || -d "$extensions_dir" ]] || die "extensions path is not a directory: $extensions_dir"
}

run_codium() (
	unset VSCODE_IPC_HOOK_CLI
	"$codium_bin" --extensions-dir "$extensions_dir" "$@"
)

backup_file() {
	local target_path=$1 backup_path
	[[ -e "$target_path" || -L "$target_path" ]] || return 0
	if [[ -z "$backup_dir" ]]; then
		backup_dir=$(mktemp -d "${TMPDIR:-/tmp}/vscodium-backup.XXXXXXXX")
	fi
	backup_path=$(mktemp "$backup_dir/${target_path##*/}.XXXXXXXX")
	cp -Pp -- "$target_path" "$backup_path"
	printf 'Backup: %s\n' "$backup_path"
}

preflight_file() {
	local source_path=$1 target_path=$2
	[[ -f "$source_path" ]] || die "configuration file not found: $source_path"
	[[ ! -d "$target_path" ]] || die "configuration target is a directory: $target_path"
}

sync_file() {
	local source_path=$1 target_path=$2 target_dir
	preflight_file "$source_path" "$target_path"
	if [[ ! -L "$target_path" ]] && cmp -s -- "$source_path" "$target_path"; then
		printf 'Unchanged: %s\n' "$target_path"
		return 0
	fi
	target_dir=${target_path%/*}
	staged_file=$(mktemp "$target_dir/.vscodium-sync.XXXXXXXX")
	cp -Lp -- "$source_path" "$staged_file"
	backup_file "$target_path"
	mv -f -- "$staged_file" "$target_path"
	staged_file=''
	print_line 1 "$STYLE_SUCCESS" "Synchronized: $target_path"
}

link_file() {
	local source_path=$1 target_path=$2
	if [[ ! -L "$source_path" && -L "$target_path" && "$target_path" -ef "$source_path" ]]; then
		printf 'Unchanged: %s\n' "$target_path"
		return 0
	fi
	if [[ -L "$source_path" ]]; then sync_file "$source_path" "$source_path"; fi
	staged_file=$(mktemp "${target_path%/*}/.vscodium-sync.XXXXXXXX")
	rm -f -- "$staged_file"
	ln -s -- "$source_path" "$staged_file"
	backup_file "$target_path"
	mv -f -- "$staged_file" "$target_path"
	staged_file=''
	print_line 1 "$STYLE_SUCCESS" "Linked: $target_path"
}

read_extension_ids() {
	local extension_id
	[[ -f "$config_dir/extensions.txt" ]] || die "extension list not found: $config_dir/extensions.txt"
	: >"$work_dir/requested.txt"
	while IFS= read -r extension_id || [[ -n "$extension_id" ]]; do
		extension_id=${extension_id%$'\r'}
		extension_id=${extension_id%%#*}
		extension_id="${extension_id#"${extension_id%%[![:space:]]*}"}"
		extension_id="${extension_id%"${extension_id##*[![:space:]]}"}"
		[[ -n "$extension_id" ]] || continue
		[[ "$extension_id" =~ ^[A-Za-z0-9_-]+\.[A-Za-z0-9_.-]+$ ]] || die "invalid extension ID: $extension_id"
		if ! grep -Fxiq -- "$extension_id" "$work_dir/requested.txt"; then
			printf '%s\n' "$extension_id" >>"$work_dir/requested.txt"
		fi
	done <"$config_dir/extensions.txt"
}

prepare_extensions() {
	local extension_id
	make_work_dir
	run_codium --list-extensions >"$work_dir/installed-before.txt" || die 'could not list installed extensions'
	if [[ "$direction" == repo ]]; then
		while IFS= read -r extension_id || [[ -n "$extension_id" ]]; do
			[[ -z "$extension_id" || "$extension_id" =~ ^[A-Za-z0-9_-]+\.[A-Za-z0-9_.-]+$ ]] || die "invalid installed extension ID: $extension_id"
		done <"$work_dir/installed-before.txt"
		LC_ALL=C sort -fu "$work_dir/installed-before.txt" >"$work_dir/export.txt"
		preflight_file "$work_dir/export.txt" "$config_dir/extensions.txt"
	else
		read_extension_ids
	fi
}

sync_extensions() {
	local extension_id install_error=false missing=0 existing=0 installed=0 skipped=0
	if [[ "$direction" == repo ]]; then
		sync_file "$work_dir/export.txt" "$config_dir/extensions.txt"
		return 0
	fi
	: >"$work_dir/skipped.txt"
	while IFS= read -r extension_id; do
		if grep -Fxiq -- "$extension_id" "$work_dir/installed-before.txt"; then
			existing=$((existing + 1))
			continue
		fi
		if run_codium --install-extension "$extension_id" >"$work_dir/install.log" 2>&1; then
			installed=$((installed + 1))
		else
			if grep -Eiq "Extension[[:space:]]+['\"]?${extension_id//./\\.}['\"]?[[:space:]]+(was[[:space:]]+)?not found" "$work_dir/install.log"; then
				warn "skipped $extension_id: not found in the configured gallery; install its VSIX manually if needed"
				printf '%s\n' "$extension_id" >>"$work_dir/skipped.txt"
				skipped=$((skipped + 1))
			else
				warn "installation failed: $extension_id"
				install_error=true
			fi
		fi
		cat "$work_dir/install.log"
	done <"$work_dir/requested.txt"
	run_codium --list-extensions >"$work_dir/installed-after.txt" || die 'could not verify installed extensions'
	while IFS= read -r extension_id; do
		if ! grep -Fxiq -- "$extension_id" "$work_dir/installed-after.txt" && ! grep -Fxiq -- "$extension_id" "$work_dir/skipped.txt"; then
			warn "extension is not installed: $extension_id"
			missing=$((missing + 1))
		fi
	done <"$work_dir/requested.txt"
	printf 'Extensions: %s already installed, %s installed, %s skipped, %s missing\n' "$existing" "$installed" "$skipped" "$missing"
	[[ "$install_error" == false && "$missing" -eq 0 ]]
}

assert_app() {
	local app=$1 bundle_id
	[[ -d "$app" && ! -L "$app" ]] || die "VSCodium app bundle not found: $app"
	[[ -f "$app/Contents/Info.plist" && -x "$app/Contents/MacOS/VSCodium" && -x "$app/Contents/Resources/app/bin/codium" ]] || die "invalid VSCodium app bundle: $app"
	bundle_id=$(plutil -extract CFBundleIdentifier raw -o - "$app/Contents/Info.plist") || die "cannot read app bundle identifier: $app"
	[[ "$bundle_id" == com.vscodium ]] || die "unexpected app bundle identifier: $bundle_id"
}

resolve_app_path() {
	local parent name
	[[ "$app_path" == /* ]] || app_path=$PWD/$app_path
	app_path=${app_path%/}
	name=${app_path##*/}
	[[ "$name" == *.app && "$name" != .app && "$name" != '..' ]] || die 'installation path must name an .app bundle'
	parent=${app_path%/*}
	[[ -d "$parent" ]] || die "installation parent directory not found: $parent"
	parent=$(CDPATH='' cd -- "$parent" && pwd -P)
	app_path="$parent/$name"
	[[ ! -L "$app_path" ]] || die "installation path must not be a symbolic link: $app_path"
}

assert_app_stopped() {
	local pattern result
	pattern=$(printf '%s' "$app_path" | sed 's/[][\\.^$*+?{}()|]/\\&/g')
	if pgrep -f "$pattern/Contents/" >/dev/null; then
		die "close VSCodium before modifying $app_path"
	else
		result=$?
		[[ "$result" -eq 1 ]] || die 'could not check running VSCodium processes'
	fi
}

backup_app() {
	app_backup_path=$(mktemp -d "$app_path.backup.XXXXXXXX") || return 1
	rmdir -- "$app_backup_path" || return 1
	app_restore_path=$app_path
	mv -- "$app_path" "$app_backup_path"
}

install_app() {
	local expected_version=${1:-} old_app='' extracted version architectures
	[[ -f "$archive_path" ]] || die "archive not found: $archive_path"
	if [[ -e "$app_path" ]]; then
		assert_app "$app_path"
		[[ "$force" == true ]] || die "application already exists: $app_path (use --force to retain it as a backup)"
		assert_app_stopped
	fi
	if [[ -z $expected_version ]]; then
		if [[ -e $app_path ]]; then review_app replace; else review_app create; fi
	fi
	python_helper app-archive "$archive_path" || die 'invalid application ZIP'
	staging_dir=$(mktemp -d "${app_path%/*}/.vscodium-install.XXXXXXXX")
	ditto -x -k "$archive_path" "$staging_dir" || die 'could not extract application ZIP'
	extracted="$staging_dir/VSCodium.app"
	assert_app "$extracted"
	architectures=$(lipo -archs "$extracted/Contents/MacOS/VSCodium") || die 'cannot inspect application architecture'
	case " $architectures " in *' arm64 '*) ;; *) die "application does not support Apple Silicon: $architectures" ;; esac
	if [[ -n "$expected_version" ]]; then
		version=$(plutil -extract CFBundleShortVersionString raw -o - "$extracted/Contents/Info.plist") || die 'cannot read downloaded application version'
		[[ "$version" == "$expected_version" ]] || die "downloaded application version mismatch: $version"
	fi
	if [[ -e "$app_path" ]]; then
		assert_app_stopped
		backup_app || die "could not back up $app_path"
		old_app=$app_backup_path
	fi
	if ! mv -- "$extracted" "$app_path"; then
		die 'could not install VSCodium application'
	fi
	app_restore_path=''
	[[ -z "$old_app" ]] || printf 'Previous application retained: %s\n' "$old_app"
	ui_ok "VSCodium installed at $app_path"
}

remove_app() {
	local previous
	assert_app "$app_path"
	review_app remove
	backup_app || die "could not move $app_path to a backup"
	previous=$app_backup_path
	app_restore_path=''
	ui_ok 'VSCodium removed'
	ui_row Backup "$previous"
}

upgrade_app() {
	local installed_version architectures version url expected_hash checksum_url actual_hash asset_name newer
	assert_app "$app_path"
	installed_version=$(plutil -extract CFBundleShortVersionString raw -o - "$app_path/Contents/Info.plist") || die 'cannot read installed version'
	architectures=$(lipo -archs "$app_path/Contents/MacOS/VSCodium") || die 'cannot inspect installed application architecture'
	case " $architectures " in *' arm64 '*) ;; *) die "installed application does not support Apple Silicon: $architectures" ;; esac
	make_work_dir
	curl -fsSL --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 10 --max-time 60 -H 'Accept: application/vnd.github+json' -H 'User-Agent: vscodium-mac-upgrader' \
		https://api.github.com/repos/VSCodium/vscodium/releases/latest -o "$work_dir/release.json" || die 'could not check the latest VSCodium release'
	python_helper release "$work_dir/release.json" >"$work_dir/release-fields" || die 'invalid VSCodium release metadata'
	{
		IFS= read -r version
		IFS= read -r url
		IFS= read -r expected_hash
		IFS= read -r checksum_url
	} <"$work_dir/release-fields"
	newer=$(python_helper newer "$version" "$installed_version") || die 'invalid installed or release version'
	if [[ "$newer" != yes ]]; then
		printf 'VSCodium is current: installed %s, latest %s\n' "$installed_version" "$version"
		return 0
	fi
	printf 'VSCodium upgrade: %s -> %s (arm64)\n' "$installed_version" "$version"
	[[ "$check_only" == false ]] || return 0
	assert_app_stopped
	review_app replace
	asset_name=${url##*/}
	archive_path="$work_dir/$asset_name"
	curl -fsSL --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 10 --max-time 600 "$url" -o "$archive_path" || die 'application download failed'
	if [[ -z "$expected_hash" ]]; then
		curl -fsSL --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 10 --max-time 60 "$checksum_url" -o "$work_dir/checksum" || die 'checksum download failed'
		expected_hash=$(python_helper checksum "$work_dir/checksum" "$asset_name") || die 'invalid release checksum'
	fi
	actual_hash=$(shasum -a 256 "$archive_path")
	actual_hash=${actual_hash%% *}
	[[ "$actual_hash" == "$expected_hash" ]] || die 'application SHA-256 verification failed'
	force=true
	install_app "$version"
}

extension_paths() {
	local path name id_lower name_lower
	id_lower=$(printf '%s' "$current_id" | tr '[:upper:]' '[:lower:]')
	for path in "$transaction_extensions_dir"/*; do
		[[ -e "$path" || -L "$path" ]] || continue
		name=${path##*/}
		name_lower=$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]')
		case "$name_lower" in
		"$id_lower"-[0-9]*)
			[[ "$name" != *$'\n'* && -d "$path" && ! -L "$path" ]] || return 1
			printf '%s\n' "$name"
			;;
		esac
	done
}

backup_extension() {
	local name file links
	transaction_extensions_dir=$extensions_dir
	transaction_dir=$(mktemp -d "$work_dir/extension.XXXXXXXX") || return 1
	mkdir -- "$transaction_dir/backup" || return 1
	extension_paths >"$transaction_dir/old-paths" || return 1
	while IFS= read -r name; do
		links=$(find "$transaction_extensions_dir/$name" -type l -print -quit) || return 1
		[[ -z "$links" ]] || { warn "extension contains a symbolic link: $links"; return 1; }
		ditto "$transaction_extensions_dir/$name" "$transaction_dir/backup/$name" || return 1
	done <"$transaction_dir/old-paths"
	for file in extensions.json .obsolete; do
		[[ ! -L "$transaction_extensions_dir/$file" ]] || return 1
		if [[ -e "$transaction_extensions_dir/$file" ]]; then
			[[ -f "$transaction_extensions_dir/$file" ]] || return 1
			cp -p -- "$transaction_extensions_dir/$file" "$transaction_dir/backup/$file" || return 1
		fi
	done
	transaction_active=true
}

restore_extension() {
	local name file name_lower expected unexpected=false
	expected=$(printf '%s-%s' "$current_id" "$current_version" | tr '[:upper:]' '[:lower:]')
	extension_paths >"$transaction_dir/current-paths" || return 1
	while IFS= read -r name; do
		name_lower=$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]')
		if grep -Fxq -- "$name" "$transaction_dir/old-paths" || [[ "$name_lower" == "$expected" || "$name_lower" == "$expected-$current_platform" ]]; then
			rm -rf -- "${transaction_extensions_dir:?}/$name" || return 1
		else
			warn "leaving unexpected extension directory unchanged: $transaction_extensions_dir/$name"
			unexpected=true
		fi
	done <"$transaction_dir/current-paths"
	while IFS= read -r name; do
		ditto "$transaction_dir/backup/$name" "$transaction_extensions_dir/$name" || return 1
	done <"$transaction_dir/old-paths"
	for file in extensions.json .obsolete; do
		[[ ! -L "$transaction_extensions_dir/$file" && ( ! -e "$transaction_extensions_dir/$file" || -f "$transaction_extensions_dir/$file" ) ]] || return 1
		if [[ -f "$transaction_dir/backup/$file" ]]; then
			cp -p -- "$transaction_dir/backup/$file" "$transaction_extensions_dir/$file" || return 1
		elif [[ -e "$transaction_extensions_dir/$file" ]]; then
			rm -f -- "$transaction_extensions_dir/$file" || return 1
		fi
	done
	[[ "$unexpected" == false ]] || return 1
	transaction_active=false
}

install_extension_update() {
	local id=$1 version=$2 url=$3 platform=$4 result
	current_id=$id
	current_version=$version
	current_platform=$platform
	curl -fsSL --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 10 --max-time 300 "$url" -o "$work_dir/package.vsix" || { warn "download failed: $id@$version"; return 1; }
	python_helper vsix "$work_dir/package.vsix" "$id" "$version" "$platform" || { warn "invalid VSIX: $id@$version"; return 1; }
	mkdir -p -- "$extensions_dir" || return 1
	[[ ! -L "$extensions_dir" ]] || { warn "extension directory is a symbolic link: $extensions_dir"; return 1; }
	backup_extension || { warn "could not back up $id"; return 1; }
	result=0
	run_codium --install-extension "$work_dir/package.vsix" --force >"$work_dir/update.log" 2>&1 || result=$?
	cat "$work_dir/update.log"
	if [[ "$result" -eq 0 ]]; then
		run_codium --list-extensions --show-versions >"$work_dir/versions-after.txt" || result=1
		grep -Fxiq -- "$id@$version" "$work_dir/versions-after.txt" || result=1
	fi
	if [[ "$result" -ne 0 ]]; then
		if ! restore_extension; then
			preserve_work_dir=true
			warn "rollback failed for $id; backup retained at $transaction_dir"
			return 2
		fi
		if grep -Eiq 'not compatible with (VSCodium|Visual Studio Code|VS Code)' "$work_dir/update.log"; then
			warn "skipped $id@$version: incompatible with this VSCodium; previous version restored"
			return 3
		fi
		warn "update failed or could not be verified: $id@$version; previous version restored"
		return 1
	fi
	transaction_active=false
	print_line 1 "$STYLE_SUCCESS" "Updated $id to $version"
	return 0
}

fetch_metadata() {
	local url=$1 platform=$2 status
	status=$(curl -sSL --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 10 --max-time 60 -w '%{http_code}' -o "$work_dir/metadata.json" "$url/$platform/latest") || return 1
	if [[ "$status" == 404 ]]; then
		status=$(curl -sSL --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 10 --max-time 60 -w '%{http_code}' -o "$work_dir/metadata.json" "$url/universal/latest") || return 1
	fi
	[[ "$status" == 200 ]]
}

update_extensions() {
	local version_output architecture platform id publisher name installed_version remote_version url newer result
	local available=0 updated=0 skipped=0 failed=0 line
	make_work_dir
	read_extension_ids
	version_output=$(run_codium --version) || die 'cannot determine VSCodium architecture'
	architecture=''
	while IFS= read -r line; do
		case "$line" in arm64) [[ -z "$architecture" ]] || die 'ambiguous VSCodium architecture'; architecture=$line ;; esac
	done <<<"$version_output"
	[[ -n "$architecture" ]] || die 'extension updates require an Apple Silicon VSCodium installation'
	platform=darwin-arm64
	while [[ "$extensions_dir" != / && "$extensions_dir" == */ ]]; do extensions_dir=${extensions_dir%/}; done
	[[ -n "$extensions_dir" && "$extensions_dir" != / ]] || die 'refusing to use the filesystem root as the extensions directory'
	[[ ! -L "$extensions_dir" ]] || die "extension directory is a symbolic link: $extensions_dir"
	if [[ -d "$extensions_dir" ]]; then extensions_dir=$(CDPATH='' cd -- "$extensions_dir" && pwd -P); fi
	: >"$work_dir/versions-before.txt"
	if [[ -d "$extensions_dir" ]]; then
		run_codium --list-extensions --show-versions >"$work_dir/versions-before.txt" || die 'cannot read installed extension versions'
	fi
	printf 'Extensions directory: %s (%s)\n' "$extensions_dir" "$platform"
	while IFS= read -r id; do
		publisher=${id%%.*}
		name=${id#*.}
		url="https://open-vsx.org/api/$publisher/$name"
		if ! fetch_metadata "$url" "$platform" || ! python_helper metadata "$work_dir/metadata.json" "$id" "$platform" >"$work_dir/metadata-fields"; then
			warn "could not check Open VSX: $id"
			failed=$((failed + 1))
			continue
		fi
		{ IFS= read -r remote_version; IFS= read -r url; } <"$work_dir/metadata-fields"
		installed_version=''
		while IFS= read -r line; do
			if [[ "$(printf '%s' "${line%@*}" | tr '[:upper:]' '[:lower:]')" == "$(printf '%s' "$id" | tr '[:upper:]' '[:lower:]')" && "$line" == *@* ]]; then
				installed_version=${line##*@}
			fi
		done <"$work_dir/versions-before.txt"
		if ! newer=$(python_helper newer "$remote_version" "$installed_version"); then
			warn "invalid version for $id"
			failed=$((failed + 1))
			continue
		fi
		if [[ "$newer" != yes ]]; then
			printf 'Current %s: installed %s, latest %s\n' "$id" "$installed_version" "$remote_version"
			continue
		fi
		printf '%s: %s -> %s\n' "$id" "${installed_version:-not installed}" "$remote_version"
		available=$((available + 1))
		[[ "$check_only" == false ]] || continue
		result=0
		install_extension_update "$id" "$remote_version" "$url" "$platform" || result=$?
		case "$result" in
		0) updated=$((updated + 1)) ;;
		3) skipped=$((skipped + 1)) ;;
		*) failed=$((failed + 1)); [[ "$result" -ne 2 ]] || break ;;
		esac
	done <"$work_dir/requested.txt"
	printf 'Updates available: %s; updated: %s; incompatible: %s; failed: %s\n' "$available" "$updated" "$skipped" "$failed"
	[[ "$failed" -eq 0 ]]
}

main() {
	local command direction='' target='' name source_path target_path dependency
	ui_init
	local app_path=/Applications/VSCodium.app parent_dir='' yes=false removing=false archive_path='' force=false link=false check_only=false
	local user_dir='' extensions_dir='' codium_bin=${CODIUM_BIN:-} explicit_codium=false config_dir
	[[ $# -gt 0 ]] || { usage; return 1; }
	command=$1
	shift
	case "$command" in
	-h | --help | help) usage; return 0 ;;
	local | repo)
		direction=$command
		[[ ${1:-} == sync ]] || die "expected '$direction sync'"
		shift
		target=all
		case "${1:-}" in settings | keybindings | extensions) target=$1; shift ;; esac
		;;
	update)
		[[ ${1:-} == extensions ]] || die "expected 'update extensions'"
		shift
		;;
	install | upgrade | remove) app_path='' ;;
	*) die "unknown command: $command" ;;
	esac
	[[ -z "$codium_bin" ]] || explicit_codium=true
	while [[ $# -gt 0 ]]; do
		case "$1" in
		--archive | --path | --dir | --user-dir | --extensions-dir | --codium-bin)
			[[ $# -ge 2 && -n "$2" && "$2" != --* ]] || die "$1 requires a value"
			case "$1" in
			--archive) [[ "$command" == install ]] || die '--archive is only valid for install'; archive_path=$2 ;;
			--path | --dir)
				[[ $command == install || $command == upgrade || $command == remove ]] || die "$1 is only valid for application commands"
				[[ ! $app_path && ! $parent_dir ]] || { ui_error 'Specify one location.'; exit 2; }
				if [[ $1 == --dir ]]; then parent_dir=$2; else app_path=$2; fi ;;
			--user-dir) [[ -n "$direction" ]] || die '--user-dir is only valid for synchronization'; user_dir=$2 ;;
			--extensions-dir) [[ -n "$direction" || "$command" == update ]] || die '--extensions-dir is only valid for synchronization or extension updates'; extensions_dir=$2 ;;
			--codium-bin) [[ -n "$direction" || "$command" == update ]] || die '--codium-bin is only valid for synchronization or extension updates'; codium_bin=$2; explicit_codium=true ;;
			esac
			shift 2
			;;
		--yes) [[ $command == install || $command == upgrade || $command == remove ]] || die '--yes is only valid for application commands'; yes=true; shift ;;
		--force) [[ "$command" == install || -n "$direction" ]] || die '--force is only valid for install or synchronization'; force=true; shift ;;
		--link) [[ "$direction" == local && "$target" != extensions ]] || die '--link is only valid for local settings or keybindings'; link=true; shift ;;
		--check) [[ "$command" == update || "$command" == upgrade ]] || die '--check is only valid for updates or upgrades'; check_only=true; shift ;;
		-h | --help) usage; return 0 ;;
		*) die "unknown argument: $1" ;;
		esac
	done
	[[ $(uname -s) == Darwin && $(uname -m) == arm64 ]] || die 'this script supports Apple Silicon macOS only'
	for dependency in uname dirname mktemp cp mv rm rmdir; do require_command "$dependency"; done
	trap cleanup EXIT
	trap 'exit 130' INT
	trap 'exit 143' TERM
	case "$command" in
	install | upgrade | remove)
		for dependency in plutil pgrep sed; do require_command "$dependency"; done
		ui_title VSCodium "$command"
		if [[ $command != install ]]; then removing=true; fi
		if [[ -z $app_path && -z $parent_dir ]]; then app_path=/Applications/VSCodium.app; fi
		ui_location VSCodium.app "$app_path" "$parent_dir" /Applications/VSCodium.app "$yes" "$removing"
		app_path=$ui_root
		resolve_app_path
		case "$command" in
		install)
			[[ -n "$archive_path" ]] || die 'an archive is required; pass --archive FILE'
			for dependency in python3 ditto lipo; do require_command "$dependency"; done
			install_app
			;;
		upgrade)
			for dependency in python3 ditto curl shasum lipo; do require_command "$dependency"; done
			upgrade_app
			;;
		remove) remove_app ;;
		esac
		return $?
		;;
	esac
	for dependency in mkdir cmp grep sort cat readlink tr; do require_command "$dependency"; done
	config_dir=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)/config
	[[ -d "$config_dir" ]] || die "configuration directory not found: $config_dir"
	if ! resolve_codium; then
		if [[ "$explicit_codium" == true || "$command" == update || "$target" == all || "$target" == extensions ]]; then
			die 'VSCodium CLI not found or not executable; use --codium-bin or CODIUM_BIN'
		fi
		codium_bin=''
	fi
	configure_directories
	if [[ "$command" == update ]]; then
		for dependency in python3 curl ditto find; do require_command "$dependency"; done
		update_extensions
		return $?
	fi
	if [[ -d "$user_dir" && "$user_dir" -ef "$config_dir" ]]; then
		die 'the VSCodium User directory and repository configuration directory must differ'
	fi
	for name in settings keybindings; do
		[[ "$target" == all || "$target" == "$name" ]] || continue
		source_path="$config_dir/$name.json"
		target_path="$user_dir/$name.json"
		if [[ "$direction" == repo ]]; then source_path="$user_dir/$name.json"; target_path="$config_dir/$name.json"; fi
		preflight_file "$source_path" "$target_path"
	done
	if [[ "$target" == all || "$target" == extensions ]]; then prepare_extensions; fi
	if [[ "$direction" == local && "$target" != extensions ]]; then mkdir -p -- "$user_dir"; fi
	for name in settings keybindings; do
		[[ "$target" == all || "$target" == "$name" ]] || continue
		source_path="$config_dir/$name.json"
		target_path="$user_dir/$name.json"
		if [[ "$direction" == repo ]]; then source_path="$user_dir/$name.json"; target_path="$config_dir/$name.json"; fi
		if [[ "$link" == true ]]; then
			require_command ln
			link_file "$source_path" "$target_path"
		else
			sync_file "$source_path" "$target_path"
		fi
	done
	if [[ "$target" == all || "$target" == extensions ]]; then sync_extensions; fi
}

main "$@"

#!/usr/bin/env bash

# 我测死严格限制侧载、并做计划性报废的厂商的 🐴

set -Eeuo pipefail

SCRIPT_NAME="$(basename "$0")"
readonly SCRIPT_NAME
readonly GITHUB_URL_BASE="https://raw.githubusercontent.com/sparkuru/genshin/main"
FORCE=0
PROXY_URL="${VIM_INSTALL_PROXY:-${all_proxy:-${ALL_PROXY:-${https_proxy:-${HTTPS_PROXY:-}}}}}"
TEMP_DIR=""

usage() {
	cat <<USAGE
Usage: $SCRIPT_NAME [options]

Options:
  -h, --help   show this help message
  --force      overwrite existing files and configuration
  --proxy URL  use this proxy for user downloads and PlugInstall

MacPorts must be installed before running this script.
USAGE
}

die() {
	printf 'Error: %s\n' "$*" >&2
	exit 1
}

log_info() {
	printf '%s\n' "$*"
}

log_warn() {
	printf 'Warning: %s\n' "$*" >&2
}

parse_args() {
	while [[ $# -gt 0 ]]; do
		case "$1" in
		-h | --help)
			usage
			exit 0
			;;
		--force)
			FORCE=1
			;;
		--proxy)
			[[ $# -ge 2 ]] || die "--proxy requires a URL"
			PROXY_URL="$2"
			shift
			;;
		--)
			shift
			[[ $# -eq 0 ]] || die "unexpected argument: $1"
			return 0
			;;
		-*)
			die "unknown option: $1"
			;;
		*)
			die "unexpected argument: $1"
			;;
		esac
		shift
	done
}

configure_proxy() {
	local proxy_pattern='^[a-zA-Z][a-zA-Z0-9+.-]*://[^[:space:]"]+$'

	if [[ -z "$PROXY_URL" ]]; then
		return 0
	fi

	[[ "$PROXY_URL" =~ $proxy_pattern ]] ||
		die "invalid proxy URL: $PROXY_URL"

	export ALL_PROXY="$PROXY_URL"
	export HTTP_PROXY="$PROXY_URL"
	export HTTPS_PROXY="$PROXY_URL"
	export all_proxy="$PROXY_URL"
	export http_proxy="$PROXY_URL"
	export https_proxy="$PROXY_URL"
}

cleanup() {
	if [[ -n "$TEMP_DIR" && -d "$TEMP_DIR" ]]; then
		rm -rf -- "$TEMP_DIR"
	fi
}

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

_curl() {
	local target="$1"
	local url="$2"
	local tmp_file

	if [[ -e "$target" || -L "$target" ]]; then
		if [[ "$FORCE" -eq 0 ]]; then
			log_info "skip existing file: $target"
			return 0
		fi
		[[ -d "$target" && ! -L "$target" ]] && die "refuse to overwrite directory: $target"
		log_warn "overwrite existing file: $target"
	else
		log_info "download $target <- $url"
	fi

	mkdir -p "$(dirname "$target")"
	tmp_file="$(mktemp "$TEMP_DIR/download.XXXXXXXXXX")"
	if ! curl --fail --location --silent --show-error --output "$tmp_file" "$url"; then
		die "download failed: $url"
	fi

	if [[ -e "$target" || -L "$target" ]]; then
		[[ "$FORCE" -eq 1 ]] || die "target appeared during download: $target"
		[[ -d "$target" && ! -L "$target" ]] && die "refuse to overwrite directory: $target"
		rm -f -- "$target"
	fi

	install -m 0644 "$tmp_file" "$target"
}

git_config_set() {
	local key="$1"
	local value="$2"

	if git config --global --get-all "$key" >/dev/null 2>&1; then
		if [[ "$FORCE" -eq 0 ]]; then
			log_info "keep existing Git config: $key"
			return 0
		fi
		log_warn "overwrite Git config: $key"
		git config --global --replace-all "$key" "$value"
		return 0
	fi

	git config --global "$key" "$value"
}

write_pip_config() {
	local home_dir="$1"
	local config_path="$home_dir/.config/pip/pip.conf"
	local tmp_file

	if [[ -e "$config_path" || -L "$config_path" ]]; then
		[[ -d "$config_path" && ! -L "$config_path" ]] && die "pip config path is a directory: $config_path"
		if [[ "$FORCE" -eq 0 ]]; then
			log_info "keep existing pip config: $config_path"
			return 0
		fi
		log_warn "overwrite pip config: $config_path"
	fi

	mkdir -p "$(dirname "$config_path")"
	tmp_file="$(mktemp "$TEMP_DIR/pip.conf.XXXXXXXXXX")"
	cat >"$tmp_file" <<'PIP_CONFIG'
[global]
index-url = https://mirrors.ustc.edu.cn/pypi/simple
break-system-packages = true
user = true
[install]
trusted-host = mirrors.ustc.edu.cn
PIP_CONFIG
	chmod 0644 "$tmp_file"

	if [[ -e "$config_path" || -L "$config_path" ]]; then
		[[ "$FORCE" -eq 1 ]] || die "pip config appeared during update: $config_path"
		[[ -d "$config_path" && ! -L "$config_path" ]] && die "pip config path is a directory: $config_path"
		rm -f -- "$config_path"
	fi
	install -m 0644 "$tmp_file" "$config_path"
}

run_vim_install() {
	local installer_path="$TEMP_DIR/unix-install-vim.sh"
	local vim_args=(install)

	_curl "$installer_path" "$GITHUB_URL_BASE/mtf/unix-install-vim.sh"
	if [[ "$FORCE" -eq 1 ]]; then
		vim_args+=(--force)
	fi
	[[ -n "$PROXY_URL" ]] && vim_args+=(--proxy "$PROXY_URL")
	bash "$installer_path" "${vim_args[@]}"
}

main() {
	local port_path port_bin_dir darwin_release darwin_major

	parse_args "$@"
	[[ -n "${HOME:-}" ]] || die "HOME is not set"
	configure_proxy

	require_command uname
	[[ "$(uname -s)" == Darwin ]] || die "this script requires macOS"
	darwin_release="$(uname -r)"
	darwin_major="${darwin_release%%.*}"
	[[ "$darwin_major" =~ ^[0-9]+$ ]] || die "cannot determine the macOS version"

	if command -v port >/dev/null 2>&1; then
		port_path="$(command -v port)"
	elif [[ -x /opt/local/bin/port ]]; then
		port_path=/opt/local/bin/port
	else
		die "MacPorts not found; install it from https://www.macports.org/install.php"
	fi
	port_bin_dir="$(dirname "$port_path")"
	export PATH="$port_bin_dir:$port_bin_dir/../sbin:$PATH"

	require_command curl
	require_command git
	require_command mktemp
	require_command install
	require_command sudo

	TEMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/genshin-init-macos.XXXXXXXXXX")"
	trap cleanup EXIT

	local to_install_list=(
		curl openvpn2 rsync proxychains-ng jq tcptraceroute iproute2mac
		gnupg2 binutils file fd btop tmux coreutils
		scons squashfs-tools subversion swig texinfo upx unzip 7zip git
		python314 py314-pip qemu fzf ripgrep vim
		docker docker-compose-plugin colima
		rizin radare2 patchelf
		nmap hydra john inetutils android-platform-tools
		tree glow pidof wireguard-tools
	)

	log_warn "net-tools is unavailable in MacPorts; macOS provides ifconfig, netstat, arp and route"
	log_warn "strace is unavailable on macOS; see dtruss(1) for the system tracing tool"
	log_warn "install Scroll Reverser separately from https://pilotmoon.com/scrollreverser/"
	log_info "MacPorts provides OpenVPN as openvpn2, telnet as gtelnet, and Compose as docker compose"
	if [[ -n "$PROXY_URL" ]]; then
		log_warn "MacPorts runs under sudo; configure its proxy separately if sudo removes proxy settings"
	fi

	if ((darwin_major >= 22)); then
		to_install_list+=(nodejs24 npm12)
	elif ((darwin_major != 11)); then
		log_warn "Node.js 24 requires macOS 13 or newer; installing nodejs22 and npm10"
		to_install_list+=(nodejs22 npm10)
	else
		log_warn "install a Node.js version compatible with this macOS release separately"
	fi

	if ((darwin_major >= 20)); then
		to_install_list+=(openjdk25-temurin)
	else
		log_warn "OpenJDK 25 requires macOS 11 or newer; install a compatible JDK separately"
	fi

	sudo "$port_path" install "${to_install_list[@]}"
	[[ -x "$port_bin_dir/python3.14" ]] || die "MacPorts Python 3.14 not found in $port_bin_dir"

	if ((darwin_major >= 20)); then
		log_info "Installing Ghidra may require a full Xcode installation to build its OpenJDK dependency"
		if ! sudo "$port_path" install ghidra; then
			log_warn "Ghidra installation failed; check MacPorts output and retry with sudo port install ghidra"
		fi
	else
		log_warn "Ghidra requires OpenJDK 25; install a compatible version separately"
	fi

	git_config_set init.defaultbranch main
	git_config_set core.editor vim
	git_config_set core.autocrlf false
	git_config_set core.quotepath false
	git_config_set pull.rebase true

	_curl "$HOME/.gitignore_global" "$GITHUB_URL_BASE/mtf/.gitignore_global"
	git_config_set core.excludesfile "$HOME/.gitignore_global"

	write_pip_config "$HOME"
	log_info "Python packages use python3.14; existing Python and pip selections remain unchanged"
	"$port_bin_dir/python3.14" -m pip install \
		setuptools setuptools_rust datetime argparse ipython getpass4 \
		colorama cryptography ifaddr virtualenv ropgadget pwntools shodan \
		ollama readchar rich watchdog psutil faker python-docx toml

	run_vim_install
}

main "$@"

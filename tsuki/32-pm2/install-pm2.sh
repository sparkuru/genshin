#!/usr/bin/env bash
set -Eeuo pipefail

readonly MARKER='portable-pm2-v1'
install_dir=''
node_version='lts'
pm2_version='latest'
tmp_dir=''
stage_dir=''
profile_tmp=''
user_home=''
config_dir=''
bin_dir=''
profiles=()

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
	ui_title PM2 installer
	ui_heading Usage
	printf '  %s [--dir DIR | --path PATH] [--yes] [--node-version V] [--pm2-version V]\n' "${0##*/}"
	ui_heading Location
	ui_row '--dir DIR' 'Append pm2 to the parent directory'
	ui_row '--path PATH' 'Use the exact installation directory'
	ui_heading Actions
	ui_row '--yes' 'Skip prompts, always append pm2 to --dir'
	ui_row '-h, --help' 'Show this help'
	ui_heading Details
	pm2_details
}

die() {
	ui_error "$*"
	exit 1
}

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

pm2_details() {
	cat <<EOF
Install a private Node.js (including npm) and PM2 on glibc Linux x64/arm64.
The destination must be empty/new or an installation made by this script.
Existing managed installations are reused, never silently upgraded.
Version options accept exact versions; defaults are latest LTS and latest PM2.

Commands are linked into ~/.local/bin. Bash, zsh and POSIX login profiles
source ~/.local/share/portable-pm2/env.sh. Existing profiles are backed up.
Open a new shell or source that file to update an already-running shell.
An executable installer cannot change its parent shell's environment.

Usage after installation:
  pm2 start app.js --name my-app
  pm2 save
  pm2 startup                 Enable a systemd USER service; requires existing linger.
  pm2 startup --login         Explicitly accept startup only when the user manager starts.
  pm2 unstartup               Disable this user startup hook; keep running applications.

This script never invokes sudo, enables linger, edits system profiles, or
installs a system service. Boot before login requires the administrator to
have already enabled linger for this user. Without it, that guarantee is
impossible using only user service files. Other PM2 commands are forwarded.
Startup accepts only the systemd platform, for the current user/default PM2_HOME.
User services have their own PATH; they do not read interactive shell profiles.

The installation path may be outside HOME if its existing parent is owned
by this user, but system directories and other users' home trees are rejected.
Run without root or sudo. Dependencies: Bash, curl, tar, xz, GNU coreutils, awk, grep.
EOF
}

cleanup() {
	[[ -z $profile_tmp || ! -f $profile_tmp ]] || rm -f -- "$profile_tmp"
	if [[ -n $stage_dir && ${stage_dir##*/} == .pm2-install.* && -d $stage_dir && -O $stage_dir ]]; then
		rm -rf -- "$stage_dir"
	fi
	if [[ $tmp_dir == /tmp/pm2-install.* && -d $tmp_dir && -O $tmp_dir ]]; then
		rm -rf -- "$tmp_dir"
	fi
}

parse_arguments() {
	while (($#)); do
		case $1 in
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
		--node-version | --pm2-version)
			[[ $# -ge 2 && $2 =~ ^v?[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "$1 requires an exact version"
			if [[ $1 == --node-version ]]; then node_version=${2#v}; else pm2_version=${2#v}; fi
			shift 2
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

}

assert_owned_parent() {
	local path=$1
	while [[ ! -e $path ]]; do
		path=${path%/*}
		[[ -n $path ]] || path=/
	done
	[[ -d $path && -O $path && -w $path ]] || die "directory must be owned and writable by this user: $path"
}

assert_home_path() {
	local path resolved
	path=$1
	resolved=$(realpath -m -- "$path")
	[[ $resolved == "$user_home/"* ]] || die "user configuration escapes HOME: $path"
	assert_owned_parent "$(dirname -- "$resolved")"
	if [[ -e $path || -L $path ]]; then
		[[ -O $path && ! -L $path ]] || die "refusing a symlink or foreign-owned configuration: $path"
	fi
}

preflight() {
	local tool profile zsh_dir
	[[ $EUID -ne 0 && -z ${SUDO_USER:-} ]] || die 'run as the ordinary user, without sudo'
	for tool in realpath dirname mkdir mktemp rm mv cp chmod ln readlink uname curl tar xz sha256sum awk grep find cat cmp; do
		require_command "$tool"
	done
	[[ $(uname -s) == Linux ]] || die 'this installer supports Linux (systemd user startup)'
	[[ -n ${HOME:-} && -d $HOME && -O $HOME ]] || die 'HOME must be an existing directory owned by this user'
	user_home=$(realpath -e -- "$HOME")
	install_dir=$(realpath -m -- "$install_dir")
	[[ ! $install_dir =~ [[:cntrl:]] && ! $user_home =~ [[:cntrl:]] ]] || die 'control characters in paths are unsupported'
	[[ $install_dir != *:* && $user_home != *:* ]] || die 'colons in PATH directories are unsupported'
	[[ $user_home/ != "$install_dir/"* ]] || die 'installation directory must not contain HOME'
	case $install_dir/ in
	/etc/* | /usr/* | /bin/* | /sbin/* | /lib/* | /lib64/* | /boot/* | /var/* | /run/* | /dev/* | /proc/* | /sys/* | /root/*)
		die "refusing a system installation path: $install_dir"
		;;
	/home/*) [[ $install_dir == "$user_home/"* ]] || die 'refusing another home directory' ;;
	esac
	assert_owned_parent "$(dirname -- "$install_dir")"
	if [[ -e $install_dir ]]; then
		[[ -d $install_dir && -O $install_dir ]] || die 'destination must be a user-owned directory'
		if [[ -f $install_dir/.portable-pm2 ]]; then
			[[ $(cat -- "$install_dir/.portable-pm2") == "$MARKER:$EUID" ]] || die 'installation marker does not match'
		else
			[[ -z $(find "$install_dir" -mindepth 1 -maxdepth 1 -print -quit) ]] || die 'destination is not empty or managed'
		fi
	fi
	config_dir=$user_home/.local/share/portable-pm2
	bin_dir=$user_home/.local/bin
	for profile in "$bin_dir" "$config_dir"; do
		[[ $install_dir/ != "$profile/"* && $profile/ != "$install_dir/"* ]] || die 'installation and user integration directories must not overlap'
		assert_home_path "$profile"
	done
	if [[ -e $config_dir ]]; then
		[[ -f $config_dir/install-path && $(cat -- "$config_dir/install-path") == "$install_dir" ]] || die 'another installation or unmanaged environment directory exists'
	fi
	for profile in "$config_dir/install-path" "$config_dir/env.sh"; do
		assert_home_path "$profile"
		[[ ! -e $profile || -f $profile ]] || die "not a regular environment file: $profile"
	done
	for tool in node npm npx pm2 pm2-runtime pm2-dev; do
		if [[ -e $bin_dir/$tool || -L $bin_dir/$tool ]]; then
			[[ -L $bin_dir/$tool && $(readlink -- "$bin_dir/$tool") == "$install_dir/bin/$tool" ]] || die "command already exists: $bin_dir/$tool"
		fi
	done
	zsh_dir=${ZDOTDIR:-$user_home}
	[[ $(realpath -m -- "$zsh_dir") == "$user_home" || $(realpath -m -- "$zsh_dir") == "$user_home/"* ]] || die 'ZDOTDIR must be inside HOME'
	profiles=("$user_home/.profile" "$user_home/.bashrc" "$zsh_dir/.zshrc" "$zsh_dir/.zprofile")
	for profile in "$user_home/.bash_profile" "$user_home/.bash_login"; do
		[[ ! -e $profile && ! -L $profile ]] || profiles+=("$profile")
	done
	for profile in "${profiles[@]}"; do
		assert_home_path "$profile"
		[[ ! -e $profile || -f $profile ]] || die "not a regular shell profile: $profile"
	done
}

write_launcher() {
	cat >"$stage_dir/bin/launch.sh" <<'LAUNCHER'
#!/usr/bin/env bash
set -Eeuo pipefail
[[ $EUID -ne 0 && -z ${SUDO_USER:-} ]] || {
	printf 'Run PM2 as the installing user, without sudo.\n' >&2
	exit 1
}
launcher=$(readlink -f -- "${BASH_SOURCE[0]}")
prefix=${launcher%/bin/launch.sh}
[[ -O $prefix/.portable-pm2 ]] || {
	printf 'This installation belongs to another user.\n' >&2
	exit 1
}
export PATH="$prefix/bin:$prefix/npm/bin:$HOME/.local/bin:$PATH"
export NPM_CONFIG_PREFIX="$prefix/npm"
command_name=${0##*/}
case $command_name in
npm | npx) cli="$prefix/node/lib/node_modules/npm/bin/$command_name-cli.js" ;;
pm2)
	startup_args=("$@")
	while [[ ${startup_args[0]:-} == --silent || ${startup_args[0]:-} == -s || ${startup_args[0]:-} == --no-color || ${startup_args[0]:-} == -- ]]; do
		startup_args=("${startup_args[@]:1}")
	done
	case ${startup_args[0]:-} in
	startup | unstartup) exec /bin/bash "$prefix/lib/user-startup.sh" "${startup_args[@]}" ;;
	esac
	# Do not let alternate leading-option syntax reach upstream's system installer.
	if [[ ${1:-} == -* ]]; then
		for argument in "$@"; do
			case $argument in
			startup | unstartup)
				printf 'Place startup/unstartup first (only --silent, -s and --no-color may precede it).\n' >&2
				exit 2
				;;
			esac
		done
	fi
	cli="$prefix/npm/lib/node_modules/pm2/bin/pm2"
	;;
pm2-runtime | pm2-dev) cli="$prefix/npm/lib/node_modules/pm2/bin/$command_name" ;;
*)
	printf 'Unknown launcher: %s\n' "$command_name" >&2
	exit 1
	;;
esac
exec "$prefix/node/bin/node" "$cli" "$@"
LAUNCHER
	chmod 755 -- "$stage_dir/bin/launch.sh"
	ln -s ../node/bin/node "$stage_dir/bin/node"
	local tool
	for tool in npm npx pm2 pm2-runtime pm2-dev; do ln -s launch.sh "$stage_dir/bin/$tool"; done
}

write_startup_helper() {
	cat >"$stage_dir/lib/user-startup.sh" <<'STARTUP'
#!/usr/bin/env bash
set -Eeuo pipefail
readonly UNIT_NAME='pm2-portable.service'
readonly UNIT_MARKER='# Managed by portable-pm2-v1'
startup_tmp=''
trap '[[ -z $startup_tmp || ! -f $startup_tmp ]] || rm -f -- "$startup_tmp"' EXIT
fail() {
	printf 'Error: %s\n' "$*" >&2
	exit 1
}
main() {
	local action=${1:-} login_only=false arg user_home config_dir unit_file linger parent
	[[ $EUID -ne 0 && -z ${SUDO_USER:-} ]] || fail 'run without root or sudo'
	shift
	for arg in "$@"; do
		case $arg in
		--help | -h)
			printf 'Usage: pm2 startup [systemd] [--login]\n       pm2 unstartup [systemd]\n'
			printf 'Default startup requires existing user linger. --login accepts login-time startup.\n'
			printf 'All operations use systemctl --user; no system startup hooks or linger settings are changed.\n'
			return
			;;
		systemd) ;;
		--login)
			[[ $action == startup ]] || fail '--login is only valid with startup'
			login_only=true
			;;
		*) fail 'supported: pm2 startup [systemd] [--login] or pm2 unstartup [systemd]' ;;
		esac
	done
	for arg in systemctl realpath mkdir mktemp mv rm grep cat cmp; do command -v "$arg" >/dev/null || fail "missing command: $arg"; done
	user_home=$(realpath -e -- "$HOME")
	[[ -O $user_home ]] || fail 'HOME must belong to this user'
	[[ $(realpath -m -- "${PM2_HOME:-$user_home/.pm2}") == "$user_home/.pm2" ]] || fail 'startup manages only the default ~/.pm2; unset custom PM2_HOME'
	config_dir=$(realpath -m -- "${XDG_CONFIG_HOME:-$user_home/.config}/systemd/user")
	[[ $config_dir == "$user_home/"* ]] || fail 'systemd user configuration must stay inside HOME'
	parent=$config_dir
	while [[ ! -e $parent ]]; do parent=${parent%/*}; done
	[[ -d $parent && -O $parent ]] || fail 'user unit parent directory is not owned by this user'
	unit_file=$config_dir/$UNIT_NAME
	if [[ -e $unit_file || -L $unit_file ]]; then
		[[ -f $unit_file && ! -L $unit_file && -O $unit_file ]] || fail 'refusing a foreign or symlinked unit'
		grep -Fqx -- "$UNIT_MARKER" "$unit_file" || fail 'refusing to replace an unmanaged unit'
	fi
	systemctl --user show-environment >/dev/null || fail 'no reachable systemd user manager; run in a normal login session'
	if [[ $action == unstartup ]]; then
		[[ -f $unit_file ]] || {
			printf 'No managed user startup unit exists.\n'
			return
		}
		systemctl --user disable "$UNIT_NAME"
		rm -- "$unit_file"
		systemctl --user daemon-reload
		printf 'User startup disabled; running applications were kept.\n'
		return
	fi
	[[ $action == startup ]] || fail 'unknown startup action'
	command -v loginctl >/dev/null || fail 'loginctl is required to check boot startup support'
	linger=$(loginctl show-user "$EUID" --property=Linger --value) || fail 'cannot determine linger state'
	if [[ $linger != yes && $login_only == false ]]; then
		fail 'linger is not enabled. Boot before login requires pre-existing administrator configuration. No settings changed. Use pm2 startup --login to accept startup at login.'
	fi
	mkdir -p -- "$config_dir"
	[[ -O $config_dir ]] || fail 'user unit directory is not owned by this user'
	startup_tmp=$(mktemp "$config_dir/.pm2-unit.XXXXXXXX")
	cat >"$startup_tmp" <<'UNIT'
# Managed by portable-pm2-v1
[Unit]
Description=Portable PM2 for the current user
Documentation=https://pm2.io/docs/runtime/guide/startup-hook/

[Service]
Type=forking
Environment="PM2_HOME=%h/.pm2"
PIDFile=%h/.pm2/pm2.pid
ExecStart="%h/.local/bin/pm2" resurrect
ExecReload="%h/.local/bin/pm2" reload all
ExecStop="%h/.local/bin/pm2" kill
Restart=on-failure
RestartSec=5
TimeoutStartSec=60
TimeoutStopSec=60

[Install]
WantedBy=default.target
UNIT
	if [[ -f $unit_file ]]; then
		cmp -s -- "$startup_tmp" "$unit_file" || fail 'managed unit has been edited; refusing to overwrite it'
	else
		mv -T -- "$startup_tmp" "$unit_file"
	fi
	systemctl --user daemon-reload
	systemctl --user enable "$UNIT_NAME"
	printf 'Enabled %s for this user. Run pm2 save after changing the process list.\n' "$UNIT_NAME"
	printf 'The hook runs on the next user-manager start; existing applications were not restarted.\n'
	if [[ $linger != yes ]]; then printf 'Login-only mode: no guarantee of startup before login or persistence after logout.\n'; fi
}
main "$@"
STARTUP
	chmod 755 -- "$stage_dir/lib/user-startup.sh"
}

download_runtime() {
	local architecture archive checksum
	case $(uname -m) in
	x86_64) architecture=x64 ;;
	aarch64 | arm64) architecture=arm64 ;;
	*) die 'supported architectures: x86_64 and aarch64' ;;
	esac
	tmp_dir=$(mktemp -d /tmp/pm2-install.XXXXXXXX)
	if [[ $node_version == lts ]]; then
		curl --fail --silent --show-error --location --retry 2 --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 120 \
			-o "$tmp_dir/index.tab" https://nodejs.org/dist/index.tab
		node_version=$(awk 'NR > 1 && $10 != "-" { sub(/^v/, "", $1); print $1; exit }' "$tmp_dir/index.tab")
	fi
	[[ $node_version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die 'invalid Node.js release metadata'
	archive=node-v$node_version-linux-$architecture.tar.xz
	local resource
	for resource in "$archive" SHASUMS256.txt; do
		curl --fail --silent --show-error --location --retry 2 --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 600 \
			-o "$tmp_dir/$resource" "https://nodejs.org/dist/v$node_version/$resource"
	done
	checksum=$(awk -v name="$archive" '$2 == name { print $1 }' "$tmp_dir/SHASUMS256.txt")
	[[ $checksum =~ ^[a-fA-F0-9]{64}$ ]] || die 'invalid or absent official archive checksum'
	printf '%s  %s\n' "$checksum" "$archive" >"$tmp_dir/checksum"
	(cd "$tmp_dir" && sha256sum --check checksum)
	mkdir -p -- "$(dirname -- "$install_dir")"
	# Stage beside the destination so publication is a same-filesystem rename.
	stage_dir=$(mktemp -d "$(dirname -- "$install_dir")/.pm2-install.XXXXXXXX")
	mkdir -- "$stage_dir/node" "$stage_dir/npm" "$stage_dir/bin" "$stage_dir/lib" "$stage_dir/backups"
	tar -xJf "$tmp_dir/$archive" --strip-components=1 --no-same-owner -C "$stage_dir/node"
	"$stage_dir/node/bin/node" --version
	: >"$tmp_dir/user.npmrc"
	: >"$tmp_dir/global.npmrc"
	PATH="$stage_dir/node/bin:$PATH" NPM_CONFIG_PREFIX="$stage_dir/npm" NPM_CONFIG_CACHE="$tmp_dir/npm-cache" \
		NPM_CONFIG_USERCONFIG="$tmp_dir/user.npmrc" NPM_CONFIG_GLOBALCONFIG="$tmp_dir/global.npmrc" \
		"$stage_dir/node/bin/node" "$stage_dir/node/lib/node_modules/npm/bin/npm-cli.js" \
		install --global --prefix "$stage_dir/npm" --registry=https://registry.npmjs.org --no-audit --no-fund --no-update-notifier "pm2@$pm2_version"
	[[ -f $stage_dir/npm/lib/node_modules/pm2/bin/pm2 ]] || die 'PM2 installation is incomplete'
	write_launcher
	write_startup_helper
	printf '%s:%s\n' "$MARKER" "$EUID" >"$stage_dir/.portable-pm2"
	mv -T -- "$stage_dir" "$install_dir"
	stage_dir=''
}

configure_environment() {
	local profile backup hook
	mkdir -p -- "$config_dir" "$bin_dir"
	printf '%s\n' "$install_dir" >"$config_dir/install-path"
	profile_tmp=$(mktemp "$config_dir/.env.XXXXXXXX")
	{
		printf '# Managed by portable-pm2-v1\n'
		local quoted_prefix=${install_dir//\'/\'\\\'\'}
		printf "export NPM_CONFIG_PREFIX='%s/npm'\n" "$quoted_prefix"
		cat <<'ENVIRONMENT'
case "$PATH" in
  "$HOME/.local/bin:$NPM_CONFIG_PREFIX/bin" | "$HOME/.local/bin:$NPM_CONFIG_PREFIX/bin:"*) ;;
  *) PATH="$HOME/.local/bin:$NPM_CONFIG_PREFIX/bin:$PATH" ;;
esac
export PATH
ENVIRONMENT
	} >"$profile_tmp"
	if [[ -f $config_dir/env.sh ]]; then
		cmp -s -- "$profile_tmp" "$config_dir/env.sh" || die 'managed environment file has been edited; refusing to overwrite it'
		rm -- "$profile_tmp"
	else
		mv -T -- "$profile_tmp" "$config_dir/env.sh"
	fi
	profile_tmp=''
	local tool
	for tool in node npm npx pm2 pm2-runtime pm2-dev; do
		[[ -L $bin_dir/$tool ]] || ln -s -- "$install_dir/bin/$tool" "$bin_dir/$tool"
	done
	# This hook is evaluated by a later user shell, not by the installer.
	# shellcheck disable=SC2016
	hook='[ ! -f "$HOME/.local/share/portable-pm2/env.sh" ] || . "$HOME/.local/share/portable-pm2/env.sh"'
	for profile in "${profiles[@]}"; do
		if [[ -f $profile ]] && grep -Fqx -- "$hook" "$profile"; then continue; fi
		mkdir -p -- "$(dirname -- "$profile")"
		profile_tmp=$(mktemp "$(dirname -- "$profile")/.pm2-profile.XXXXXXXX")
		if [[ -f $profile ]]; then
			backup=$(mktemp "$install_dir/backups/${profile##*/}.XXXXXXXX")
			cp -p -- "$profile" "$backup"
			cp -p -- "$profile" "$profile_tmp"
		fi
		printf '\n# Portable Node.js, npm and PM2 (current user only).\n%s\n' "$hook" >>"$profile_tmp"
		mv -T -- "$profile_tmp" "$profile"
		profile_tmp=''
	done
}

main() {
	ui_init
	parse_arguments "$@"
	ui_title PM2 install
	if [[ -z $install_dir && -z $parent_dir && -f $HOME/.local/share/portable-pm2/install-path ]]; then
		IFS= read -r install_dir <"$HOME/.local/share/portable-pm2/install-path"
	fi
	ui_location pm2 "$install_dir" "$parent_dir" "$HOME/cargo/bin/pm2" "$assume_yes" false
	install_dir=$ui_root
	preflight
	local profile verb=create
	if [[ -f $install_dir/.portable-pm2 ]]; then verb=keep; fi
	ui_heading Changes
	ui_row Directory "$install_dir"
	if [[ $verb == keep ]]; then
		ui_change keep runtime 'Installed Node.js, npm and PM2'
	else ui_change create runtime "Node.js ($node_version), npm and PM2 ($pm2_version)"; fi
	ui_row Commands "$bin_dir"
	ui_row Environment "$config_dir/env.sh"
	for profile in "${profiles[@]}"; do
		verb=create
		if [[ -f $profile ]]; then
			verb=replace
			if grep -Fq 'portable-pm2/env.sh' "$profile"; then verb=keep; fi
		fi
		ui_change "$verb" profile "$profile"
	done
	ui_row Backups "$install_dir/backups"
	ui_confirm "$assume_yes"
	umask 077
	trap cleanup EXIT
	trap 'exit 130' INT
	trap 'exit 143' TERM
	if [[ -f $install_dir/.portable-pm2 ]]; then
		[[ $node_version == lts && $pm2_version == latest ]] || die 'version selection applies only to new installations; use a new destination for upgrades'
		[[ -x $install_dir/bin/pm2 && -x $install_dir/bin/node && -d $install_dir/backups ]] || die 'managed installation is incomplete'
		printf 'Reusing managed installation: %s\n' "$install_dir"
	else
		download_runtime
	fi
	configure_environment
	ui_ok 'User-level Node.js, npm and PM2 installed.'
	ui_row Installation "$install_dir"
	ui_row Commands "$bin_dir"
	ui_row Backups "$install_dir/backups"
	printf 'Activate in the current shell: . %q\n' "$config_dir/env.sh"
	printf 'Then: pm2 start app.js; pm2 save; pm2 startup\n'
	printf 'Use pm2 startup --login only if login-time startup is sufficient.\n'
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi

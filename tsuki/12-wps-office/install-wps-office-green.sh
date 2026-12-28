#!/usr/bin/env bash
set -Eeuo pipefail

readonly DEFAULT_DEB_URL="https://mirrors.aliyun.com/ubuntukylin/pool/partner/wps-office_12.1.0.17881_amd64.deb"
readonly DEFAULT_INSTALL_DIR="$PWD/wps-office-portable"

deb_url=$DEFAULT_DEB_URL
deb_path=
install_dir='' parent_dir='' yes=false uninstall=false
stage='' target=''
force=false

tmp_dir=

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

snapshot() (
	cd -- "$1"
	find . ! -path './.wps-portable.sha256' -printf '%y %p %l\0' | LC_ALL=C sort -z
	find . -type f ! -path './.wps-portable.sha256' -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum --
)
verified() {
	[[ -f $1/.wps-portable.sha256 && ! -L $1/.wps-portable.sha256 && -O $1 && -x $1/install-local.sh ]] &&
		snapshot "$1" | sha256sum | cmp -s - "$1/.wps-portable.sha256"
}

usage() {
	ui_title WPS installer
	ui_heading Usage
	printf '  %s [--dir DIR | --path PATH] [--deb FILE | --url URL] [--force | --uninstall] [--yes]\n' "${0##*/}"
	ui_row '--dir DIR' 'Install into DIR/wps-office'
	ui_row '--path PATH' "Exact location (default $DEFAULT_INSTALL_DIR)"
	ui_row '--install-dir PATH' 'Alias for --path'
	ui_row --force 'Replace a verified portable build'
	ui_row --uninstall 'Remove a verified portable build'
	ui_row --yes 'Skip prompts and leave desktop registration unchanged'
}
info() { ui_row 'WPS' "$*"; }
die() { ui_error "$1"; exit "${2:-1}"; }
cleanup() {
	if [[ -n $stage && -d $stage ]]; then
		if [[ -d $stage/old && ! -d $target ]]; then
			mv -T "$stage/old" "$target" || { ui_warn "Recovery files kept at $stage"; exit 1; }
		fi
		rm -rf -- "$stage"
	fi
	if [[ -n $tmp_dir && -d $tmp_dir ]]; then rm -rf -- "$tmp_dir"; fi
}
trap cleanup EXIT

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "Required command not found: $1"
}

check_target() {
	[[ ! -L $target && $(realpath -m "$target") == "$target" ]] || die "Unsafe installation directory: $target"
	if [[ -e $target ]]; then
		[[ -d $target && -O $target ]] || die "Invalid installation directory: $target"
		if [[ -n $(ls -A -- "$target") ]]; then
			verified "$target" || die 'Unmanaged or modified installation. Keep this copy and use an empty directory.'
			"$force" || die 'Already installed. Use --force to update.'
			verb=replace
		fi
	fi
}

download_deb() {
	local file_name

	if [[ -n "$deb_path" ]]; then
		[[ -f "$deb_path" ]] || die "deb file not found: $deb_path"
		deb_path=$(realpath -- "$deb_path")
		return 0
	fi

	require_command curl

	file_name=${deb_url##*/}
	[[ -n "$file_name" && "$file_name" == *.deb ]] || file_name="wps-office.deb"
	deb_path="${tmp_dir}/${file_name}"

	ui_warn "No pinned checksum for $deb_url"
	curl -L --fail --progress-bar -o "$deb_path" "$deb_url"
}

generate_clean_helper() {
	local target=$1

	cat >"$target" <<'CLEAN_SCRIPT_EOF'
#!/usr/bin/env bash
set -Eeuo pipefail

readonly OFFICE_ROOT="/opt/kingsoft/wps-office"
readonly DEFAULT_USER_NAME="${SUDO_USER:-${USER:-}}"

OFFICE6_DIR="${OFFICE_ROOT}/office6"
TARGET_USER_NAME="$DEFAULT_USER_NAME"
TARGET_USER_HOME=
DRY_RUN=false
SKIP_USER_CONFIG=false
USER_CONFIG_ONLY=false

readonly ROGUE_BINS=(
	wpscloudsvr
	wpscloudsrv
	wpsofd
	transerr
	wpslingxi
	ksolaunch
	EverythingDaemon
	KPacketInstall
	kccdelete
	wpsquery
	wpsEnvCheckTool
	wpsd
	promecefpluginhost
	ofd
	eptools
)

readonly ROGUE_ADDONS=(
	kaiaccompanywrite
	kaichatclient
	kaipushsdk
	kaiwpp
	kcopilotentry
	kcopilotentrylite
	kcopilotjsapi
	kcopilotsdk
	ketcopilot
	kwppcopilot
	kpdfcopilot
	kwpscopilot
	ktaskpanelcopilot
	kwebwpscopilot
	kwebaipdfinsight
	kwebaireport
	kwebaiaccompanywrite
	kwebaihistorysession
	kwebaireference
	kwebwpsainewfilepanel
	kwebwpsdoccomposing
	kwpsaigc
	kwpsaidoc2ppt
	kwpsaifindreplace
	kwpsaitablestyle
	kwpsaitypeset
	kwpsaiwritingsuggest
	kpdfaigcbox
	kpdfaisearch
	kpubaigcbox
	kwpslingxi
	ketaitoolbox
	ketaidataanalysis
	kwpsmathor
	kwppmathor
	kwpsformulaconverter
	kwebmultformulamatch
	kwpsincparser
	karticlewebcloudsummary
	kproofread
	ksoformatproof
	kwppbeautify
	wpsassistanttool
	cloudpushsdk
	messagepush
	kcloudadapter
	kclouddocs
	kcloudfiledialog
	kwpscloudmodule
	kwpscloudskin
	kwebclouddrivesetting
	kwebdoccloudsync
	kwebwpsyunboxdoccloudsync
	kwebdocscontrol
	kwebadaptersyncfolder
	qing
	yunbox
	yunkitapi
	kdocerbase
	kdocercore
	kdocercorelite
	kdocerjsapi20
	kdocerjsapilite20
	kdocerpage
	kdocerresapply
	kdocerresnetwork
	kdocerresource
	kdocfinalizedlist
	kdocfinalizedmgr
	konlinefonts
	kwebdashboard
	officespace
	wpsdoccenter
	kaccessbase
	kqingdlg
	kspostpay
	kusercenter
	kpromeaccountpanel
	kpromebrowser
	kpromechuangkit
	kpromeprocesson
	kpromeprocessonlocal
	kprometheusjsapi
	kpromewebapp
	kpromewebappruninfo
	kpromeworkarea
	kstartpage
	kappcenter
	kapplist
	kappmgr
	kappentryobject
	kappessbuiltinjsapi
	kappesscommon
	kappessdoccommon
	kappessframework
	kwebpromehelp
	kwebextensionlist
	khelp
	kwebeditioninfo
	kwebwpscustomtemplateconf
	kwebwpsdocofficial
	kwpsofficial
	kwebsuwellaidocument
	kwebwpsmarkdown
	kwpsmarkdown
	kwebwpsinstructioncenter
	khoneycomb
	kwhatsnew
	ktipsclientmanager
	ktipsmanager
	kwebintegratedpanel
	kapmsdk
	secanalyze
	ksphotokit
	kwebdoctranslate
	kwebocrtool
	kscreengrabocrent
	knetwork
	knetworkhook
	kappconnectivity
	kbasewebapi
	ketbasewebapi
	kdomainservice
	kentcloudconfig
	kmessagecentersdk
	kmessagecentersrv
	kwebmessagecenterpanel
	kfeedback
	kfeedbackcmds
	kqrcode
	knewshare
	shareplay
	kcooperatearea
	ksoftbus
	ksoftbuscore
	ksoftbusproxy
	kplugindistributer
	linkeddatatype
	kwebetpowerquery
	kwebetpowerquerysidepanel
	kwebettaskpane
	kpowerquery
	kccsdk
	cef
	kcef
	kcefwidgetpool
)

readonly ROGUE_PLUGINS=(
	khelp
	kwebpromehelp
	kwebeditioninfo
	kprometheusjsapi
	kwebdoccloudsync
	ksoftbusproxy
	ketcopilot
	kcopilotentrylite
	kcopilotjsapi
	kwebdoctranslate
	kwebsplitmerge
	kwebocrtool
	kwebmessagecenterpanel
	kmessagecentersdk
	kpromeworkarea
	kwebintegratedpanel
	kpromebrowser
	kwebwpsainewfilepanel
	kwebwpsinstructioncenter
	kwebaireport
	kwebdocscontrol
	kwpscloudmodule
	kpromewebappruninfo
	ketbasewebapi
	ketaitoolbox
	kwebettaskpane
	kwpsofficial
	kwebwpsdocofficial
	kwebwpscustomtemplateconf
	kwebsuwellaidocument
	kwppcopilot
	ktaskpanelcopilot
	kwpscopilot
	kwpsaitypeset
	kwebwpscopilot
	kwebaipdfinsight
	kwebwpsdoccomposing
	kcopilotentry
	kwpsaidoc2ppt
	kdocercore
	kdocerjsapi20
	kwebaireference
	kwebaihistorysession
	kwpsaiwritingsuggest
	kwpsaigc
	kwpsincparser
	kwpsmathor
	kwpsformulaconverter
	kwebmultformulamatch
	kwebetpowerquery
	kwebetpowerquerysidepanel
	kpowerquery
	kwebdashboard
	kpubaigcbox
	kpdfaigcbox
	kpdfcopilot
	karticlewebcloudsummary
	ketaidataanalysis
	kwebaiaccompanywrite
	kaiaccompanywrite
	kwebclouddrivesetting
	kwebwpsyunboxdoccloudsync
	kwebadaptersyncfolder
	kwpsaitablestyle
	kwpsserver
	ktipsmanager
	kwpsmarkdown
	kwebwpsmarkdown
	kmessagecentersrv
	kpromegovaffairs
	officespace
)

readonly HISTORY_PATTERNS=(
	RecentFiles
	openFile
	CloudFileDialog
	lastOpenDir
	FileDialog
	openfilelist
	AutoRecoverFilePath
)

readonly CLOUD_NUMERIC_FLAGS=(
	batchRemove
	supportPMoveFolder
	localsyncfolder
	showpanel
)

info() {
	printf '[i] %s\n' "$*"
}

warn() {
	printf '[!] %s\n' "$*" >&2
}

die() {
	printf '[x] %s\n' "$*" >&2
	exit 1
}

usage() {
	printf 'Usage: %s [--dry] [--office6 <dir>] [--user <name>] [--home <dir>] [--skip-user-config|--user-config-only] [clean|status|list]\n' "${0##*/}" >&2
}

resolve_user_home() {
	local user_name=${1:-}
	local home_override=${2:-}
	local user_home=

	if [[ -n "$home_override" ]]; then
		printf '%s\n' "$home_override"
		return 0
	fi

	if [[ -n "$user_name" && "$user_name" != "root" ]] && command -v getent >/dev/null 2>&1; then
		user_home=$(getent passwd "$user_name" | cut -d ':' -f 6 || true)
	fi

	if [[ -z "$user_home" ]]; then
		user_home=${HOME:-/root}
	fi

	printf '%s\n' "$user_home"
}

backup_once() {
	local path=$1

	[[ -f "$path" ]] || return 0
	[[ "$DRY_RUN" == false ]] || return 0
	[[ -f "$path.bak" ]] || cp -a -- "$path" "$path.bak"
}

sed_in_place() {
	local path=$1
	local expression=$2

	[[ -f "$path" ]] || return 0
	backup_once "$path"
	[[ "$DRY_RUN" == false ]] || return 0
	sed -i "$expression" "$path"
}

disable_path() {
	local path=$1
	local disabled_path="${path}.disabled"

	[[ -e "$path" ]] || return 1
	[[ ! -e "$disabled_path" ]] || return 1

	if [[ "$DRY_RUN" == false ]]; then
		mv -n -- "$path" "$disabled_path"
	fi

	return 0
}

write_noop_binary() {
	local path=$1

	[[ "$DRY_RUN" == false ]] || return 0
	printf '#!/usr/bin/env bash\nexit 0\n' >"$path"
	chmod 0755 "$path"
}

disable_cloud_server() {
	local count=0
	local binary path legacy_backup

	for binary in wpscloudsvr wpscloudsrv; do
		path="${OFFICE6_DIR}/${binary}"
		legacy_backup="${path}.shit"

		if [[ -e "$legacy_backup" && ! -e "${path}.disabled" ]]; then
			if [[ "$DRY_RUN" == false ]]; then
				mv -n -- "$legacy_backup" "${path}.disabled"
			fi
			count=$((count + 1))
		fi

		if [[ -e "$path" && ! -e "${path}.disabled" ]]; then
			if [[ "$DRY_RUN" == false ]]; then
				mv -n -- "$path" "${path}.disabled"
			fi
			count=$((count + 1))
		fi

		if [[ -e "${path}.disabled" ]]; then
			write_noop_binary "$path"
		fi
	done

	printf '%s\n' "$count"
}

disable_cloud_libraries() {
	local count=0
	local library
	local libraries=(
		"${OFFICE6_DIR}/addons/qing/libqingbangong.so"
		"${OFFICE6_DIR}/addons/khyperion/libkhyperion.so"
	)

	for library in "${libraries[@]}"; do
		if disable_path "$library"; then
			count=$((count + 1))
		fi
	done

	printf '%s\n' "$count"
}

disable_rogue_binaries() {
	local count=0
	local binary

	for binary in "${ROGUE_BINS[@]}"; do
		if disable_path "${OFFICE6_DIR}/${binary}"; then
			count=$((count + 1))
		fi
	done

	printf '%s\n' "$count"
}

disable_rogue_addons() {
	local count=0
	local addon

	for addon in "${ROGUE_ADDONS[@]}"; do
		if disable_path "${OFFICE6_DIR}/addons/${addon}"; then
			count=$((count + 1))
		fi
	done

	printf '%s\n' "$count"
}

count_plugin_lines() {
	local path=$1
	local count

	count=$(grep -c '<plugin' "$path" 2>/dev/null || true)
	printf '%s\n' "${count:-0}"
}

purge_plugin_registry() {
	local path="${OFFICE6_DIR}/setupplugincfg/setupplugin.plg"
	local before=0
	local after=0
	local plugin

	[[ -f "$path" ]] || {
		printf '0 -> 0\n'
		return 0
	}

	before=$(count_plugin_lines "$path")

	if [[ "$DRY_RUN" == false ]]; then
		backup_once "$path"
		for plugin in "${ROGUE_PLUGINS[@]}"; do
			sed -i "/<plugin .*name=\"$plugin\"/d" "$path"
		done
	fi

	after=$(count_plugin_lines "$path")
	if [[ "$DRY_RUN" == true ]]; then
		printf '%s -> preview\n' "$before"
	else
		printf '%s -> %s\n' "$before" "$after"
	fi
}

fix_component_mode() {
	local office_conf=$1

	[[ -f "$office_conf" ]] || return 0

	sed_in_place "$office_conf" 's/AppComponentModeInstall=prome_fushion/AppComponentModeInstall=prome_independ/g'

	if grep -q 'AppComponentMode=prome_fushion' "$office_conf"; then
		sed_in_place "$office_conf" 's/AppComponentMode=prome_fushion/AppComponentMode=prome_independ/g'
	elif ! grep -q 'AppComponentMode=prome_independ' "$office_conf" && grep -q 'AppComponentModeInstall' "$office_conf"; then
		backup_once "$office_conf"
		if [[ "$DRY_RUN" == false ]]; then
			sed -i '/AppComponentModeInstall/i wpsoffice\\Application%20Settings\\AppComponentMode=prome_independ' "$office_conf"
		fi
	fi
}

fix_window_geometry() {
	local office_conf=$1
	local app

	[[ -f "$office_conf" ]] || return 0

	for app in wps et wpp pdf wpsoffice; do
		sed_in_place "$office_conf" "s#^${app}\\\\Application%20Settings\\\\WindowPosX=.*#${app}\\\\Application%20Settings\\\\WindowPosX=0#"
		sed_in_place "$office_conf" "s#^${app}\\\\Application%20Settings\\\\WindowPosY=.*#${app}\\\\Application%20Settings\\\\WindowPosY=0#"
		sed_in_place "$office_conf" "s#^${app}\\\\Application%20Settings\\\\WindowWidth=-1#${app}\\\\Application%20Settings\\\\WindowWidth=1600#"
		sed_in_place "$office_conf" "s#^${app}\\\\Application%20Settings\\\\WindowHeight=-1#${app}\\\\Application%20Settings\\\\WindowHeight=1000#"
		sed_in_place "$office_conf" "s#^${app}\\\\Application%20Settings\\\\WindowIsMaximized=true#${app}\\\\Application%20Settings\\\\WindowIsMaximized=false#"
	done
}

clean_office_conf() {
	local config_dir=$1
	local office_conf="${config_dir}/Office.conf"
	local expression=

	[[ -f "$office_conf" ]] || return 0

	printf -v expression '%s\\|' "${HISTORY_PATTERNS[@]}"
	expression=${expression%\\|}
	sed_in_place "$office_conf" "/$expression/d"
	fix_component_mode "$office_conf"
	fix_window_geometry "$office_conf"
}

clean_cloud_conf() {
	local config_dir=$1
	local user_home=$2
	local cloud_conf="${config_dir}/WPSCloud.conf"
	local secret_conf="${config_dir}/WPSCloud\\usercenter\\secretFolder.conf"
	local document_path="${user_home}/document/WPS Cloud Files"
	local escaped_document_path
	local flag
	local old_blob
	local new_blob

	[[ -f "$cloud_conf" ]] || return 0

	escaped_document_path=${document_path//\//\\/}
	sed_in_place "$cloud_conf" 's/true$/false/g'

	for flag in "${CLOUD_NUMERIC_FLAGS[@]}"; do
		sed_in_place "$cloud_conf" "s/${flag}=1/${flag}=0/g"
	done

	sed_in_place "$cloud_conf" "s/${escaped_document_path}/\\/tmp\\/wps/g"

	old_blob='00000001=eyJRUHVzaCI6InRydWUiLCJjcnlwdGNvb2tpZSI6InRydWUiLCJtb2JpbGVQdXNoIjoiZmFsc2UiLCJxaW5pdSI6Im9wZW4iLCJyZXN1bHQiOiJvayIsInJvYW1Ib21lcGFnZVNldHRpbmdHdWlkIjoidHJ1ZSIsInNob3dndWlkZSI6ImZhbHNlIiwidXBkYXRlVGlwSW50ZXJ2YWwiOiIzNjAwMCJ9'
	new_blob='00000001=eyJRUHVzaCI6ImZhbHNlIiwiY3J5cHRjb29raWUiOiJmYWxzZSIsIm1vYmlsZVB1c2giOiJmYWxzZSIsInFpbml1Ijoib2ZmIiwicmVzdWx0Ijoib2siLCJyb2FtSG9tZXBhZ2VTZXR0aW5nR3VpZCI6InRydWUiLCJzaG93Z3VpZGUiOiJmYWxzZSIsInVwZGF0ZVRpcEludGVydmFsIjoiMzYwMDAwMDAwMDAwMDAifQ=='
	sed_in_place "$cloud_conf" "s/${old_blob}/${new_blob}/g"

	sed_in_place "$secret_conf" 's/supportSecretFolderFunc_tmp=true/supportSecretFolderFunc_tmp=false/g'
}

kill_rogue_processes() {
	local process

	[[ "$DRY_RUN" == false ]] || return 0
	command -v pkill >/dev/null 2>&1 || return 0

	for process in "${ROGUE_BINS[@]}"; do
		pkill -9 -x "$process" 2>/dev/null || true
	done
}

run_clean() {
	local user_home
	local config_dir
	local cloud_server_count=0
	local library_count=0
	local binary_count=0
	local addon_count=0
	local plugin_summary="0 -> 0"

	if [[ "$USER_CONFIG_ONLY" == false ]]; then
		[[ -d "$OFFICE6_DIR" ]] || die "WPS office6 directory not found: $OFFICE6_DIR"
		[[ -w "$OFFICE6_DIR" ]] || die "WPS office6 directory is not writable: $OFFICE6_DIR"
	fi

	user_home=$(resolve_user_home "$TARGET_USER_NAME" "$TARGET_USER_HOME")
	config_dir="${user_home}/.config/Kingsoft"

	info "Cleaning WPS Office at $OFFICE6_DIR"
	[[ "$DRY_RUN" == false ]] || info "Dry run mode; no files will be changed."

	if [[ "$SKIP_USER_CONFIG" == false ]]; then
		clean_office_conf "$config_dir"
		clean_cloud_conf "$config_dir" "$user_home"
	fi

	if [[ "$USER_CONFIG_ONLY" == false ]]; then
		cloud_server_count=$(disable_cloud_server)
		library_count=$(disable_cloud_libraries)
		binary_count=$(disable_rogue_binaries)
		addon_count=$(disable_rogue_addons)
		plugin_summary=$(purge_plugin_registry)

		if [[ "$OFFICE6_DIR" == "${OFFICE_ROOT}/office6" ]]; then
			kill_rogue_processes
		fi
	fi

	info "Cloud server stubs prepared: $cloud_server_count"
	info "Cloud libraries disabled: $library_count"
	info "Rogue binaries disabled: $binary_count"
	info "Rogue addons disabled: $addon_count"
	info "Plugin registry lines: $plugin_summary"
	info "WPS Office clean finished."
}

show_status() {
	local disabled_binaries=0
	local disabled_addons=0
	local active_addons=0
	local plugin_registry="${OFFICE6_DIR}/setupplugincfg/setupplugin.plg"

	[[ -d "$OFFICE6_DIR" ]] || die "WPS office6 directory not found: $OFFICE6_DIR"

	disabled_binaries=$(find "$OFFICE6_DIR" -maxdepth 1 -name '*.disabled' 2>/dev/null | wc -l)
	if [[ -d "${OFFICE6_DIR}/addons" ]]; then
		disabled_addons=$(find "${OFFICE6_DIR}/addons" -maxdepth 1 -mindepth 1 -type d -name '*.disabled' 2>/dev/null | wc -l)
		active_addons=$(find "${OFFICE6_DIR}/addons" -maxdepth 1 -mindepth 1 -type d ! -name '*.disabled' 2>/dev/null | wc -l)
	fi

	printf 'WPS office6: %s\n' "$OFFICE6_DIR"
	printf 'Disabled binaries: %s\n' "$disabled_binaries"
	printf 'Disabled addons: %s\n' "$disabled_addons"
	printf 'Active addons: %s\n' "$active_addons"

	if [[ -f "$plugin_registry" ]]; then
		printf 'Plugin registry lines: %s\n' "$(count_plugin_lines "$plugin_registry")"
	fi
}

list_targets() {
	printf 'Rogue binaries (%s):\n' "${#ROGUE_BINS[@]}"
	printf '  %s\n' "${ROGUE_BINS[@]}"
	printf 'Rogue addons (%s):\n' "${#ROGUE_ADDONS[@]}"
	printf '  %s\n' "${ROGUE_ADDONS[@]}"
	printf 'Rogue plugin registry entries (%s):\n' "${#ROGUE_PLUGINS[@]}"
	printf '  %s\n' "${ROGUE_PLUGINS[@]}"
}

main() {
	local command=clean

	while [[ $# -gt 0 ]]; do
		case "$1" in
		--dry)
			DRY_RUN=true
			shift
			;;
		--office6)
			[[ $# -ge 2 ]] || die "--office6 requires a directory."
			OFFICE6_DIR=$2
			shift 2
			;;
		--user)
			[[ $# -ge 2 ]] || die "--user requires a user name."
			TARGET_USER_NAME=$2
			shift 2
			;;
		--home)
			[[ $# -ge 2 ]] || die "--home requires a directory."
			TARGET_USER_HOME=$2
			shift 2
			;;
		--skip-user-config)
			SKIP_USER_CONFIG=true
			shift
			;;
		--user-config-only)
			USER_CONFIG_ONLY=true
			shift
			;;
		--help | -h)
			usage
			return 0
			;;
		clean | all | status | list)
			command=$1
			shift
			;;
		*)
			usage
			die "Unknown argument: $1"
			;;
		esac
	done

	case "$command" in
	clean | all)
		run_clean
		;;
	status)
		show_status
		;;
	list)
		list_targets
		;;
	esac
}

main "$@"
CLEAN_SCRIPT_EOF

	chmod 0755 "$target"
	bash -n "$target"
	grep -q -- '--office6' "$target" || die "generated clean.sh does not support --office6"
	grep -q -- '--skip-user-config' "$target" || die "generated clean.sh does not support --skip-user-config"
}

copy_if_dir_exists() {
	local source_dir=$1
	local target_dir=$2

	if [[ -d "$source_dir" ]]; then
		mkdir -p -- "$(dirname "$target_dir")"
		cp -a -- "$source_dir" "$target_dir"
	fi
}

resolve_icon() {
	local icon_base=$1
	local icon_name=$2
	local size

	for size in 512x512 256x256 128x128 96x96 64x64 48x48 32x32 24x24 16x16 scalable; do
		if [[ "$size" == "scalable" && -f "$icon_base/hicolor/$size/apps/$icon_name.svg" ]]; then
			printf '%s\n' "$icon_base/hicolor/$size/apps/$icon_name.svg"
			return 0
		fi

		if [[ "$size" != "scalable" && -f "$icon_base/hicolor/$size/apps/$icon_name.png" ]]; then
			printf '%s\n' "$icon_base/hicolor/$size/apps/$icon_name.png"
			return 0
		fi
	done

	printf '%s\n' "$icon_name"
}

emit_desktop() {
	local file=$1
	local exec_path=$2
	local name=$3
	local name_zh=$4
	local wm_class=$5
	local icon=$6
	local mime_type=$7
	local categories=$8

	cat >"$file" <<EOF
[Desktop Entry]
Type=Application
Name=$name
Name[zh_CN]=$name_zh
Exec="$exec_path" %U
Icon=$icon
MimeType=$mime_type
Categories=$categories
StartupNotify=false
Terminal=false
StartupWMClass=$wm_class
InitialPreference=3
EOF
}

generate_desktops() {
	local office6_dir=$1
	local icon_base=$2
	local applications_dir=$3
	local wps_icon
	local et_icon
	local wpp_icon
	local pdf_icon

	mkdir -p -- "$applications_dir"
	wps_icon=$(resolve_icon "$icon_base" wps-office2023-wpsmain)
	et_icon=$(resolve_icon "$icon_base" wps-office2023-etmain)
	wpp_icon=$(resolve_icon "$icon_base" wps-office2023-wppmain)
	pdf_icon=$(resolve_icon "$icon_base" wps-office2023-pdfmain)

	emit_desktop "$applications_dir/wps-office-wps.desktop" "$office6_dir/wps" "WPS Writer" "WPS 文字" wps "$wps_icon" \
		"application/wps-office.docx;application/wps-office.doc;application/vnd.openxmlformats-officedocument.wordprocessingml.document;application/msword;application/wps-office.wps;application/wps-office.dotx;application/wps-office.dot;application/rtf;application/wps-office.uot3;application/wps-office.uott3;application/wps-office.msg;application/wps-office.eml" "Office;WordProcessor;Qt;"
	emit_desktop "$applications_dir/wps-office-et.desktop" "$office6_dir/et" "WPS Spreadsheets" "WPS 表格" et "$et_icon" \
		"application/wps-office.xlsx;application/wps-office.xls;application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;application/vnd.ms-excel;application/wps-office.et;application/wps-office.ett;application/wps-office.uos;application/wps-office.uos3" "Office;Spreadsheet;Qt;"
	emit_desktop "$applications_dir/wps-office-wpp.desktop" "$office6_dir/wpp" "WPS Presentation" "WPS 演示" wpp "$wpp_icon" \
		"application/wps-office.pptx;application/wps-office.ppt;application/vnd.openxmlformats-officedocument.presentationml.presentation;application/vnd.ms-powerpoint;application/wps-office.dps;application/wps-office.dpt;application/wps-office.uop;application/wps-office.uop3" "Office;Presentation;Qt;"
	emit_desktop "$applications_dir/wps-office-pdf.desktop" "$office6_dir/wpspdf" "WPS PDF" "WPS PDF" wpspdf "$pdf_icon" \
		"application/pdf" "Office;Viewer;Qt;"
	emit_desktop "$applications_dir/wps-office-prometheus.desktop" "$office6_dir/wps" "WPS Office" "WPS Office" wps "$wps_icon" \
		"" "Office;Qt;"
}

generate_local_installer() {
	local installer_path="$install_dir/install-local.sh"

	cat >"$installer_path" <<'EOF'
#!/usr/bin/env bash
set -Eeuo pipefail

portable_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
applications_dir="$data_home/applications"
fonts_dir="$data_home/fonts"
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
ui_init
link_bin=false
yes=false
set_default=false
privacy_mode=ask

usage() {
	printf 'Usage: %s [--link-bin] [--set-default] [--privacy-mode|--no-privacy-mode] [--yes]\n' "${0##*/}" >&2
}

info() { ui_row WPS "$*"; }

resolve_icon() {
	local icon_base=$1
	local icon_name=$2
	local size

	for size in 512x512 256x256 128x128 96x96 64x64 48x48 32x32 24x24 16x16 scalable; do
		if [[ "$size" == "scalable" && -f "$icon_base/hicolor/$size/apps/$icon_name.svg" ]]; then
			printf '%s\n' "$icon_base/hicolor/$size/apps/$icon_name.svg"
			return 0
		fi

		if [[ "$size" != "scalable" && -f "$icon_base/hicolor/$size/apps/$icon_name.png" ]]; then
			printf '%s\n' "$icon_base/hicolor/$size/apps/$icon_name.png"
			return 0
		fi
	done

	printf '%s\n' "$icon_name"
}

emit_desktop() {
	local file=$1
	local exec_path=$2
	local name=$3
	local name_zh=$4
	local wm_class=$5
	local icon=$6
	local mime_type=$7
	local categories=$8

	cat >"$file" <<DESKTOP_EOF
[Desktop Entry]
Type=Application
Name=$name
Name[zh_CN]=$name_zh
Exec="$exec_path" %U
Icon=$icon
MimeType=$mime_type
Categories=$categories
StartupNotify=false
Terminal=false
StartupWMClass=$wm_class
InitialPreference=3
DESKTOP_EOF
}

generate_desktops() {
	local office6_dir=$1
	local icon_base=$2
	local desktop_dir=$3
	local wps_icon
	local et_icon
	local wpp_icon
	local pdf_icon

	mkdir -p -- "$desktop_dir"
	wps_icon=$(resolve_icon "$icon_base" wps-office2023-wpsmain)
	et_icon=$(resolve_icon "$icon_base" wps-office2023-etmain)
	wpp_icon=$(resolve_icon "$icon_base" wps-office2023-wppmain)
	pdf_icon=$(resolve_icon "$icon_base" wps-office2023-pdfmain)

	emit_desktop "$desktop_dir/wps-office-wps.desktop" "$office6_dir/wps" "WPS Writer" "WPS 文字" wps "$wps_icon" \
		"application/wps-office.docx;application/wps-office.doc;application/vnd.openxmlformats-officedocument.wordprocessingml.document;application/msword;application/wps-office.wps;application/wps-office.dotx;application/wps-office.dot;application/rtf;application/wps-office.uot3;application/wps-office.uott3;application/wps-office.msg;application/wps-office.eml" "Office;WordProcessor;Qt;"
	emit_desktop "$desktop_dir/wps-office-et.desktop" "$office6_dir/et" "WPS Spreadsheets" "WPS 表格" et "$et_icon" \
		"application/wps-office.xlsx;application/wps-office.xls;application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;application/vnd.ms-excel;application/wps-office.et;application/wps-office.ett;application/wps-office.uos;application/wps-office.uos3" "Office;Spreadsheet;Qt;"
	emit_desktop "$desktop_dir/wps-office-wpp.desktop" "$office6_dir/wpp" "WPS Presentation" "WPS 演示" wpp "$wpp_icon" \
		"application/wps-office.pptx;application/wps-office.ppt;application/vnd.openxmlformats-officedocument.presentationml.presentation;application/vnd.ms-powerpoint;application/wps-office.dps;application/wps-office.dpt;application/wps-office.uop;application/wps-office.uop3" "Office;Presentation;Qt;"
	emit_desktop "$desktop_dir/wps-office-pdf.desktop" "$office6_dir/wpspdf" "WPS PDF" "WPS PDF" wpspdf "$pdf_icon" \
		"application/pdf" "Office;Viewer;Qt;"
	emit_desktop "$desktop_dir/wps-office-prometheus.desktop" "$office6_dir/wps" "WPS Office" "WPS Office" wps "$wps_icon" \
		"" "Office;Qt;"
}

write_bin_wrappers() {
	local bin_dir="$HOME/.local/bin"

	mkdir -p -- "$portable_dir/bin"
	if "$link_bin"; then mkdir -p -- "$bin_dir"; fi

	cat >"$portable_dir/bin/wps" <<WRAPPER_EOF
#!/usr/bin/env bash
set -Eeuo pipefail

portable_dir=$(printf %q "$portable_dir")
privacy_mode=$privacy_mode

clean_after_exit() {
	if [[ "\$privacy_mode" == true && -x "\$portable_dir/clean.sh" ]]; then
		"\$portable_dir/clean.sh" --office6 "\$portable_dir/office6" --home "\$HOME" --user-config-only clean >/dev/null 2>&1 || true
	fi
}

run_app() {
	local status=0

	set +e
	"\$@"
	status=\$?
	set -e

	clean_after_exit
	exit "\$status"
}

if [[ \$# -gt 0 ]]; then
	first_arg=\${1#file://}
	extension=\${first_arg##*.}
	extension=\$(printf '%s' "\$extension" | tr '[:upper:]' '[:lower:]')

	case "\$extension" in
	xls | xlsx | xlsm | xlsb | csv | et | ett | xlt | xltx | xltm | uos | uos3)
		run_app "\$portable_dir/office6/et" "\$@"
		;;
	ppt | pptx | pptm | dps | dpt | pot | potx | potm | uop | uop3)
		run_app "\$portable_dir/office6/wpp" "\$@"
		;;
	pdf)
		run_app "\$portable_dir/office6/wpspdf" "\$@"
		;;
	esac
fi

run_app "\$portable_dir/office6/wps" "\$@"
WRAPPER_EOF

	cat >"$portable_dir/bin/et" <<WRAPPER_EOF
#!/usr/bin/env bash
set -Eeuo pipefail

portable_dir=$(printf %q "$portable_dir")
privacy_mode=$privacy_mode

set +e
"\$portable_dir/office6/et" "\$@"
status=\$?
set -e

if [[ "\$privacy_mode" == true && -x "\$portable_dir/clean.sh" ]]; then
	"\$portable_dir/clean.sh" --office6 "\$portable_dir/office6" --home "\$HOME" --user-config-only clean >/dev/null 2>&1 || true
fi

exit "\$status"
WRAPPER_EOF

	cat >"$portable_dir/bin/wpp" <<WRAPPER_EOF
#!/usr/bin/env bash
set -Eeuo pipefail

portable_dir=$(printf %q "$portable_dir")
privacy_mode=$privacy_mode

set +e
"\$portable_dir/office6/wpp" "\$@"
status=\$?
set -e

if [[ "\$privacy_mode" == true && -x "\$portable_dir/clean.sh" ]]; then
	"\$portable_dir/clean.sh" --office6 "\$portable_dir/office6" --home "\$HOME" --user-config-only clean >/dev/null 2>&1 || true
fi

exit "\$status"
WRAPPER_EOF

	cat >"$portable_dir/bin/wpspdf" <<WRAPPER_EOF
#!/usr/bin/env bash
set -Eeuo pipefail

portable_dir=$(printf %q "$portable_dir")
privacy_mode=$privacy_mode

set +e
"\$portable_dir/office6/wpspdf" "\$@"
status=\$?
set -e

if [[ "\$privacy_mode" == true && -x "\$portable_dir/clean.sh" ]]; then
	"\$portable_dir/clean.sh" --office6 "\$portable_dir/office6" --home "\$HOME" --user-config-only clean >/dev/null 2>&1 || true
fi

exit "\$status"
WRAPPER_EOF

	chmod 0755 "$portable_dir/bin/wps" "$portable_dir/bin/et" "$portable_dir/bin/wpp" "$portable_dir/bin/wpspdf"

	if [[ "$link_bin" == true ]]; then
		mkdir -p -- "$bin_dir"
		ln -sfn -- "$portable_dir/bin/wps" "$bin_dir/wps"
		ln -sfn -- "$portable_dir/bin/et" "$bin_dir/et"
		ln -sfn -- "$portable_dir/bin/wpp" "$bin_dir/wpp"
		ln -sfn -- "$portable_dir/bin/wpspdf" "$bin_dir/wpspdf"
	fi
}

register_mime_defaults() {
	local mime_type
	local writer_mimes=(
		application/wps-office.docx
		application/wps-office.doc
		application/vnd.openxmlformats-officedocument.wordprocessingml.document
		application/msword
		application/wps-office.wps
		application/wps-office.dotx
		application/wps-office.dot
		application/rtf
	)
	local spreadsheet_mimes=(
		application/wps-office.xlsx
		application/wps-office.xls
		application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
		application/vnd.ms-excel
		application/wps-office.et
		application/wps-office.ett
		text/csv
	)
	local presentation_mimes=(
		application/wps-office.pptx
		application/wps-office.ppt
		application/vnd.openxmlformats-officedocument.presentationml.presentation
		application/vnd.ms-powerpoint
		application/wps-office.dps
		application/wps-office.dpt
	)

	command -v xdg-mime >/dev/null 2>&1 || return 0
	mkdir -p -- "$HOME/.config"

	for mime_type in "${writer_mimes[@]}"; do
		xdg-mime default wps-office-wps.desktop "$mime_type"
	done

	for mime_type in "${spreadsheet_mimes[@]}"; do
		xdg-mime default wps-office-et.desktop "$mime_type"
	done

	for mime_type in "${presentation_mimes[@]}"; do
		xdg-mime default wps-office-wpp.desktop "$mime_type"
	done

	xdg-mime default wps-office-pdf.desktop application/pdf
}

prompt_privacy_mode() {
	local answer=

	if [[ "$privacy_mode" != ask ]]; then
		return 0
	fi

	if [[ ! -t 0 || $yes == true ]]; then
		privacy_mode=false
		return 0
	fi

	printf 'Enable privacy mode and clean WPS user data after each exit? (y/N) '
	read -r answer

	case "$answer" in
	y | Y | yes | YES)
		privacy_mode=true
		;;
	*)
		privacy_mode=false
		;;
	esac
}

while [[ $# -gt 0 ]]; do
	case "$1" in
	--yes) yes=true; shift ;;
	--set-default) set_default=true; shift ;;
	--link-bin)
		link_bin=true
		shift
		;;
	--privacy-mode)
		privacy_mode=true
		shift
		;;
	--no-privacy-mode)
		privacy_mode=false
		shift
		;;
	--help | -h)
		usage
		exit 0
		;;
	*)
		usage
		printf '[x] unknown argument: %s\n' "$1" >&2
		exit 1
		;;
	esac
done

ui_title WPS register
verified "$portable_dir" || { ui_error 'Unverified or modified portable build.'; exit 1; }
prompt_privacy_mode
for file in "$portable_dir/share/applications/"*.desktop; do
	dest="$applications_dir/${file##*/}"
	if [[ -L $dest || -e $dest ]] && ! { [[ ! -L $dest ]] && cmp -s "$file" "$dest"; }; then
		ui_error "Conflicting desktop entry: $dest"; exit 1
	fi
done
if "$link_bin"; then
	for cmd in wps et wpp wpspdf; do
		dest=$HOME/.local/bin/$cmd
		if [[ -e $dest || -L $dest ]] && [[ ! -L $dest || $(readlink "$dest") != "$portable_dir/bin/$cmd" ]]; then
			ui_error "Conflicting command: $dest"; exit 1
		fi
	done
fi
ui_heading Changes
ui_change create desktop "$applications_dir/wps-office-*.desktop"
if "$link_bin"; then ui_change create commands "$HOME/.local/bin/{wps,et,wpp,wpspdf}"; fi
if "$set_default"; then ui_change replace defaults 'Documents, spreadsheets, presentations and PDF'; fi
ui_row 'Privacy mode' "$privacy_mode"
ui_confirm "$yes"
write_bin_wrappers
generate_desktops "$portable_dir/bin" "$portable_dir/share/icons" "$portable_dir/share/applications"
snapshot "$portable_dir" | sha256sum > "$portable_dir/.wps-portable.sha256"
mkdir -p -- "$applications_dir"
cp -af -- "$portable_dir/share/applications/"*.desktop "$applications_dir/"
if "$set_default"; then register_mime_defaults; fi
if [[ -d "$portable_dir/share/fonts/wps-office" ]]; then
	mkdir -p -- "$fonts_dir"
	for file in "$portable_dir/share/fonts/wps-office/"*; do
		[[ -f $file ]] || continue
		dest="$fonts_dir/${file##*/}"
		if [[ ! -L $dest && ! -e $dest ]]; then ln -sT "$file" "$dest"; fi
	done
fi
if "$privacy_mode" && [[ -x "$portable_dir/clean.sh" ]]; then
	"$portable_dir/clean.sh" --office6 "$portable_dir/office6" --home "$HOME" --user-config-only clean
fi

if command -v update-desktop-database >/dev/null 2>&1; then
	update-desktop-database "$applications_dir" 2>/dev/null || true
fi

if command -v fc-cache >/dev/null 2>&1; then
	fc-cache -f "$fonts_dir" 2>/dev/null || true
fi

ui_ok "WPS portable desktop entries installed."
info "Run $portable_dir/install-local.sh again any time to change desktop, bin link, or privacy-mode choices."
info "Portable directory: $portable_dir"
EOF

	chmod 0755 "$installer_path"
}

generate_uninstaller() {
	cat >"$install_dir/uninstall.sh" <<'UNINSTALL_EOF'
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
UNINSTALL_EOF
	chmod 0755 "$install_dir/uninstall.sh"
}

prompt_register_desktop() {
	local answer=
	local local_installer="$install_dir/install-local.sh"

	if [[ ! -t 0 || $yes == true ]]; then
		return 0
	fi

	printf 'Register .desktop links now? (y/N) '
	read -r answer

	case "$answer" in
	y | Y | yes | YES)
		"$local_installer" --link-bin
		;;
	*)
		info "Skipped desktop registration."
		;;
	esac
}

build_portable() {
	local extract_dir
	local package_root
	local wps_root entry

	require_command dpkg-deb
	check_target
	ui_heading Changes
	ui_change "$verb" program "$target"
	ui_change keep data 'Settings and recovery files'
	ui_confirm "$yes"
	tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/wps-build.XXXXXXXX")
	mkdir -p -- "$(dirname "$target")"
	stage=$(mktemp -d "$(dirname "$target")/.wps-stage.XXXXXXXX")
	install_dir=$stage/new
	mkdir "$install_dir"
	download_deb

	extract_dir="$tmp_dir/extract"

	info "Extracting deb: $deb_path"
	dpkg-deb -x "$deb_path" "$extract_dir"

	package_root="$extract_dir"
	wps_root="$package_root/opt/kingsoft/wps-office"
	[[ -x $wps_root/office6/wps && -x $wps_root/office6/et && -x $wps_root/office6/wpp ]] || die "office6 not found in deb: $wps_root/office6"

	info "Copying WPS program files."
	cp -a -- "$wps_root/." "$install_dir/"
	[[ ! -e $install_dir/.wps-portable.sha256 && ! -L $install_dir/.wps-portable.sha256 ]] || die "Unexpected installation record."

	info "Copying icons and fonts."
	copy_if_dir_exists "$package_root/usr/share/icons" "$install_dir/share/icons"
	copy_if_dir_exists "$package_root/usr/share/fonts/wps-office" "$install_dir/share/fonts/wps-office"

	info "Generating desktop entries."
	generate_desktops "$target/office6" "$install_dir/share/icons" "$install_dir/share/applications"
	for entry in "$install_dir/share/applications/"*.desktop; do
		awk -v prefix="$install_dir" -v dest="$target" 'index($0,"Icon=" prefix)==1 {$0="Icon=" dest substr($0,length(prefix)+6)} {print}' "$entry" > "$tmp_dir/entry"
		mv -T "$tmp_dir/entry" "$entry"
	done

	info "Generating clean helper."
	generate_clean_helper "$install_dir/clean.sh"

	info "Purging portable office6."
	"$install_dir/clean.sh" --office6 "$install_dir/office6" --skip-user-config clean

	info "Generating target-machine installer."
	generate_local_installer

	info "Generating uninstall helper."
	generate_uninstaller

	# Preserve launchers and registered paths on an upgrade.
	if [[ $verb == replace && -f $target/bin/wps ]]; then
		cp -a -- "$target/bin" "$install_dir/"
		cp -a -- "$target/share/applications/." "$install_dir/share/applications/"
	fi
	snapshot "$install_dir" | sha256sum > "$install_dir/.wps-portable.sha256"
	check_target
	if [[ -d $target ]]; then mv -T "$target" "$stage/old"; fi
	mv -T "$install_dir" "$target"
	install_dir=$target
	ui_ok "Portable WPS is ready: $install_dir"
	prompt_register_desktop
}

main() {
	local verb=create
	ui_init
	while [[ $# -gt 0 ]]; do
		case "$1" in
		--url)
			[[ $# -ge 2 ]] || die "--url requires a value."
			deb_url=$2
			shift 2
			;;
		--deb)
			[[ $# -ge 2 ]] || die "--deb requires a path."
			deb_path=$2
			shift 2
			;;
		--yes) yes=true; shift ;;
		--uninstall) uninstall=true; shift ;;
		--dir|--path|--install-dir)
			[[ -z $install_dir && -z $parent_dir && -n ${2:-} && $2 != -* ]] || die 'Specify one directory.' 2
			if [[ $1 == --dir ]]; then parent_dir=$2; else install_dir=$2; fi
			shift 2
			;;
		--force)
			force=true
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

	if ! "$uninstall"; then ui_title WPS install; fi
	ui_location wps-office "$install_dir" "$parent_dir" "$DEFAULT_INSTALL_DIR" "$yes" "$uninstall"
	target=$ui_root
	local unsupported='[`"\\$%]'
	[[ ! $target =~ $unsupported && $(realpath -m "$target") == "$target" ]] || die 'Unsupported installation path'
	if "$uninstall"; then
		"$force" && die 'Choose --force or --uninstall.' 2
		[[ -d $target && -O $target ]] || die "Invalid portable build"
		tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/wps-check.XXXXXXXX")
		install_dir=$tmp_dir
		generate_uninstaller
		# Use our own helper, never execute an untrusted script in the target.
		local -a args=()
		if "$yes"; then args+=(--yes); fi
		bash -c "$(cat "$tmp_dir/uninstall.sh")" "$target/uninstall.sh" "${args[@]}"
		return
	fi
	build_portable
}

main "$@"

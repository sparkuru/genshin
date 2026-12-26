#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_NAME=$(basename "$0")
readonly SCRIPT_NAME
readonly DEFAULT_PORT="5555"
readonly DEFAULT_WINDOW_WIDTH="640"
readonly DEFAULT_WINDOW_HEIGHT="1400"
readonly DEFAULT_KEYBOARD_MODE="disabled"

readonly -a DEVICE_IDENTIFIER_PROPERTIES=(
	"ro.board.platform"
	"ro.product.board"
	"ro.product.device"
)
readonly -a DEVICE_PROFILES=(
	# identifier|window width|window height|keyboard mode
	"rk356x|1080|608|uhid"
)

usage() {
	printf 'Usage: %s [IP_ADDRESS[:PORT]]\n' "$SCRIPT_NAME" >&2
	printf '       %s --show [IP_ADDRESS[:PORT]]\n' "$SCRIPT_NAME" >&2
	printf 'Choose an available ADB device when several are connected, or supply an IP address.\n' >&2
	printf '  --show  print all parameters and resolved configuration without launching scrcpy.\n' >&2
}

die() {
	printf 'Error: %s\n' "$*" >&2
	exit 1
}

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

get_device_identifier() {
	local device property identifier

	device=$1
	for property in "${DEVICE_IDENTIFIER_PROPERTIES[@]}"; do
		if ! identifier=$(adb -s "$device" shell getprop "$property" 2>/dev/null); then
			continue
		fi

		identifier=${identifier//$'\r'/}
		if [[ -n "$identifier" && "$identifier" != "unknown" ]]; then
			printf '%s\n' "$identifier"
			return 0
		fi
	done

	return 1
}

find_device_profile() {
	local device_identifier profile profile_identifier profile_width profile_height profile_keyboard

	device_identifier=$1
	for profile in "${DEVICE_PROFILES[@]}"; do
		IFS='|' read -r profile_identifier profile_width profile_height profile_keyboard <<<"$profile"
		if [[ "$profile_identifier" == "$device_identifier" && -n "$profile_width" && -n "$profile_height" ]]; then
			printf '%s|%s|%s\n' "$profile_width" "$profile_height" "${profile_keyboard:-$DEFAULT_KEYBOARD_MODE}"
			return 0
		fi
	done

	return 1
}

stream_scrcpy_log() {
	local line status="" width=0
	local fps_pattern='^INFO:[[:space:]]+([0-9]+ fps( \(\+[0-9]+ frames? skipped\))?)[[:space:]]*$'

	trap 'printf "\n"; exit 130' INT
	while IFS= read -r line || [[ -n "$line" ]]; do
		line=${line%$'\r'}
		if [[ "$line" =~ $fps_pattern ]]; then
			status=${BASH_REMATCH[1]}
			printf '\r%-*s' "$width" "$status"
			width=${#status}
		else
			if ((width)); then
				printf '\r%*s\r' "$width" ''
				width=0
			fi
			printf '%s\n' "$line"
		fi
	done
	if ((width)); then
		printf '\n'
	fi
}

select_connected_device() {
	local adb_output serial state details selection index device_count=0
	local -a serials=() descriptions=()

	local attempt show_mode=$1
	# A cold ADB server may answer before USB registration finishes.
	for ((attempt = 0; attempt <= 10; attempt++)); do
		if ! adb_output=$(adb devices -l); then
			printf 'Error: failed to list ADB devices.\n' >&2
			return 2
		fi
		while read -r serial state details; do
			if [[ "$state" == "device" ]]; then
				serials+=("$serial")
				descriptions+=("$serial $state${details:+ $details}")
				device_count=$((device_count + 1))
			fi
		done <<<"${adb_output//$'\r'/}"
		if ((device_count || show_mode || attempt == 10)); then
			break
		fi
		sleep 0.2
	done

	if ((device_count == 0)); then
		return 1
	fi
	if ((device_count == 1)); then
		printf '%s\n' "${serials[0]}"
		return 0
	fi

	printf 'Available ADB devices:\n' >&2
	for index in "${!serials[@]}"; do
		printf '  %d) %s\n' "$((index + 1))" "${descriptions[index]}" >&2
	done

	while :; do
		printf 'Select a device [1-%d]: ' "$device_count" >&2
		if ! IFS= read -r selection; then
			printf '\nError: device selection cancelled.\n' >&2
			return 2
		fi

		for index in "${!serials[@]}"; do
			if [[ "$selection" == "$((index + 1))" ]]; then
				printf '%s\n' "${serials[index]}"
				return 0
			fi
		done
		printf 'Invalid selection. Enter a device number.\n' >&2
	done
}

main() {
	local device connected_device selection_status device_identifier profile_config window_width window_height keyboard_mode show_mode=0 device_arg=""
	local -a command_args video_options=(--max-size=1280 --max-fps=60 --video-bit-rate=3M)

	for arg in "$@"; do
		case "$arg" in
		--help | -h)
			usage
			return 0
			;;
		--show)
			show_mode=1
			;;
		*)
			if [[ -n "$device_arg" ]]; then
				die "expected at most one device argument"
			fi
			device_arg=$arg
			;;
		esac
	done

	require_command adb
	if ((!show_mode)); then
		require_command scrcpy
	fi

	if [[ -n "$device_arg" ]]; then
		device=$device_arg

		case "$device" in
		*:*) ;;
		*) device="$device:$DEFAULT_PORT" ;;
		esac

		if ((show_mode)); then
			printf 'Using supplied IP address: %s\n' "$device"
		else
			if ! adb connect "$device"; then
				return 1
			fi
			printf 'Using supplied IP address: %s\n' "$device"
		fi
	elif connected_device=$(select_connected_device "$show_mode"); then
		device=$connected_device
		printf 'Using connected device: %s\n' "$device"
	else
		selection_status=$?
		if ((selection_status != 1)); then
			return 1
		fi
		if ((show_mode)); then
			device="<none>"
			printf 'No available ADB device found.\n'
		else
			die "no available ADB device found; connect or authorize a device, or provide an IP address"
		fi
	fi

	window_width=$DEFAULT_WINDOW_WIDTH
	window_height=$DEFAULT_WINDOW_HEIGHT
	keyboard_mode=$DEFAULT_KEYBOARD_MODE
	if [[ "$device" != "<none>" ]] && device_identifier=$(get_device_identifier "$device"); then
		printf 'Detected device identifier: %s\n' "$device_identifier"
		if profile_config=$(find_device_profile "$device_identifier"); then
			IFS='|' read -r window_width window_height keyboard_mode <<<"$profile_config"
			video_options=()
			printf 'Using device profile: %s.\n' "$device_identifier"
		else
			printf 'Using default configuration.\n'
		fi
	else
		if [[ "$device" == "<none>" ]]; then
			printf 'No device to identify; using default configuration.\n'
		else
			printf 'Device identifier unavailable; using default configuration.\n'
		fi
	fi

	local live_fps=0
	if [[ -t 1 && -t 2 ]] && ((${#video_options[@]})); then
		video_options+=(--print-fps)
		live_fps=1
	fi
	command_args=(
		--serial "$device"
		--keyboard="$keyboard_mode"
		--turn-screen-off --stay-awake --no-audio --no-audio-playback
		--window-width="$window_width" --window-height="$window_height"
		"${video_options[@]}"
	)

	if ((show_mode)); then
		printf '\n========== All Parameters ==========\n'
		printf 'DEFAULT_PORT=%s\n' "$DEFAULT_PORT"
		printf 'DEFAULT_WINDOW_WIDTH=%s\n' "$DEFAULT_WINDOW_WIDTH"
		printf 'DEFAULT_WINDOW_HEIGHT=%s\n' "$DEFAULT_WINDOW_HEIGHT"
		printf 'DEFAULT_KEYBOARD_MODE=%s\n' "$DEFAULT_KEYBOARD_MODE"
		printf 'DEVICE_IDENTIFIER_PROPERTIES=(%s)\n' "${DEVICE_IDENTIFIER_PROPERTIES[*]}"
		printf 'DEVICE_PROFILES:\n'
		for profile in "${DEVICE_PROFILES[@]}"; do
			printf '  %s\n' "$profile"
		done
		printf -- '------------------------------------\n'
		printf 'Resolved device=%s\n' "$device"
		printf 'Resolved window_width=%s\n' "$window_width"
		printf 'Resolved window_height=%s\n' "$window_height"
		printf 'Resolved keyboard_mode=%s\n' "$keyboard_mode"
		if [[ -n "${device_identifier:-}" ]]; then
			printf 'Resolved device_identifier=%s\n' "$device_identifier"
		else
			printf 'Resolved device_identifier=<unknown>\n'
		fi
		printf -- '------------------------------------\n'
		printf 'scrcpy command:\n'
		printf '  scrcpy'
		printf ' %q' "${command_args[@]}"
		printf '\n====================================\n'
		return 0
	fi

	if ((live_fps)); then
		scrcpy "${command_args[@]}" 2>&1 | stream_scrcpy_log
	else
		exec scrcpy "${command_args[@]}"
	fi
}

main "$@"

#!/bin/sh
# First-run setup: write .env, create data directories, fix container ownership.
set -eu

SCRIPT_NAME=${0##*/}
readonly SCRIPT_NAME
readonly DEFAULT_HTTPS_PORT=8065

usage() {
	printf 'Usage: %s <host-or-ip> [https-port]\n' "$SCRIPT_NAME" >&2
}

die() {
	printf 'Error: %s\n' "$*" >&2
	exit 1
}

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

write_env() {
	host=$1
	port=$2

	if [ -f .env ]; then
		printf '%s\n' ".env already exists; keeping it (edit it to change host or port)"
		return 0
	fi

	require_command openssl
	umask 077
	{
		printf 'MATTERMOST_HOST=%s\n' "$host"
		printf 'MATTERMOST_PORT=%s\n' "$port"
		printf 'MATTERMOST_BIND_ADDRESS=0.0.0.0\n'
		printf 'POSTGRES_USER=mmuser\n'
		printf 'POSTGRES_DB=mattermost\n'
		printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 16)"
	} >.env
	printf '%s\n' "wrote .env"
}

prepare_volumes() {
	mkdir -p \
		volumes/app/mattermost/config \
		volumes/app/mattermost/data \
		volumes/app/mattermost/logs \
		volumes/app/mattermost/plugins \
		volumes/app/mattermost/client-plugins \
		volumes/db

	# The Mattermost container runs as uid 2000 and must be able to write here.
	docker run --rm -u 0 --entrypoint chown \
		-v "$PWD/volumes:/volumes" postgres:16-alpine \
		-R 2000:2000 /volumes/app/mattermost
}

main() {
	[ "$#" -ge 1 ] || {
		usage
		exit 1
	}

	cd "$(dirname "$0")"
	require_command docker

	write_env "$1" "${2:-$DEFAULT_HTTPS_PORT}"
	prepare_volumes

	printf '%s\n' "initialized; next: docker compose up -d"
}

main "$@"

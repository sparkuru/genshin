#!/usr/bin/env bash
# neohive container supervisor.
#
# Adapted from the BrowserOS neo Docker entrypoint (AGPL-3.0-or-later,
# https://github.com/browseros-ai/BrowserOS). It runs the same X server,
# noVNC and Neo stack, but binds the raw noVNC port to loopback, keeps Neo's
# MCP proxy loopback-only, and adds the neohive node process and nginx.
set -euo pipefail

: "${NEO_DATA_DIR:=/data/neo}"
: "${NEOHIVE_DATA_DIR:=/data/node}"
: "${NEOHIVE_CONFIG:=/etc/neohive/node.toml}"
: "${NEOHIVE_NOVNC_PORT:=7889}"
: "${NEOHIVE_GATEWAY_LISTEN:=0.0.0.0}"
export NEOHIVE_PEER_PORT="$NEOHIVE_NOVNC_PORT"
export NEOHIVE_GATEWAY=1
: "${NEO_MCP_PORT:=9010}"
: "${NEO_NOVNC_PORT:=6080}"
: "${NEOHIVE_NOVNC_UPSTREAM:=http://127.0.0.1:${NEO_NOVNC_PORT}}"
: "${NEOHIVE_HTPASSWD_PATH:=/run/neohive/htpasswd}"
: "${NEO_SCREEN:=1600x1000}"
: "${NEO_SANDBOX:=false}"
: "${NEO_SOFTWARE_GRAPHICS:=true}"
: "${NEO_ARGS:=}"
: "${PUID:=1000}" "${PGID:=1000}"
: "${BROWSERCLAW_HOSTED_MODE:=1}"

readonly PROFILE="$NEO_DATA_DIR/profile"
readonly DOWNLOADS="$NEO_DATA_DIR/downloads"
readonly OUTPUTS="$NEO_DATA_DIR/tool-output"
readonly CLAW_DATA="$NEO_DATA_DIR/browserclaw"
readonly NEO_HOME=/home/neo
readonly XDG_DIR=/tmp/neo-xdg
readonly MCP_URL=http://127.0.0.1:${NEO_MCP_PORT}
readonly CDP_PORT=9110
readonly SERVER_PORT=9210
readonly NODE_PYTHON=/opt/neohive/venv/bin/python

neo_pid=""
neo_signaled=0
configure_pid=""
xvnc_pid=""
vncconfig_pid=""
openbox_pid=""
websockify_pid=""
node_pid=""
nginx_pid=""
stopping=0

log() { printf '[neohive] %s\n' "$*"; }
die() { log "$*" >&2; exit 1; }

is_true() {
    case "${1,,}" in
        true | 1 | yes | on) return 0 ;;
        false | 0 | no | off) return 1 ;;
        *) die "expected true or false, got '$1'" ;;
    esac
}

spawn_as_neo() {
    (exec setpriv --reuid=neo --regid=neo --init-groups \
        env HOME="$NEO_HOME" USER=neo DISPLAY=:1 XDG_RUNTIME_DIR="$XDG_DIR" LANG=C.UTF-8 \
            BROWSERCLAW_DIR="$CLAW_DATA" BROWSERCLAW_HOSTED_MODE="$BROWSERCLAW_HOSTED_MODE" \
            BROWSEROS_OUTPUT_DIR="$OUTPUTS" "$@") &
}

apply_ids() {
    [[ "$PUID" =~ ^[0-9]+$ && "$PGID" =~ ^[0-9]+$ ]] || die "PUID and PGID must be numeric"
    [ "$(id -g neo)" = "$PGID" ] || groupmod -o -g "$PGID" neo
    [ "$(id -u neo)" = "$PUID" ] || usermod -o -u "$PUID" neo
    chown -R neo:neo "$NEO_HOME"
}

merge_json() {
    local file=$1 update=$2 tmp
    tmp=$(mktemp) || return 1
    if [ -s "$file" ]; then
        jq "$update" "$file" >"$tmp"
    else
        jq -n "$update" >"$tmp"
    fi && mv "$tmp" "$file" && chown neo:neo "$file" && return 0
    rm -f "$tmp"
    return 1
}

prepare_data() {
    mkdir -p "$PROFILE" "$DOWNLOADS" "$OUTPUTS" "$CLAW_DATA" "$XDG_DIR" "$NEOHIVE_DATA_DIR"
    chown neo:neo "$NEO_DATA_DIR" "$PROFILE" "$DOWNLOADS" "$OUTPUTS" "$CLAW_DATA" "$XDG_DIR"
    chmod 700 "$NEO_DATA_DIR" "$OUTPUTS" "$XDG_DIR"
    ln -sfn "$DOWNLOADS" "$NEO_HOME/Downloads"

    # The raw MCP proxy must stay loopback-only. This is the protection that
    # makes host networking acceptable: the proxy binds 0.0.0.0 but rejects
    # every non-loopback client when this preference is false.
    merge_json "$PROFILE/Local State" '.browseros.server.allow_remote_in_mcp = false' \
        || die "could not update $PROFILE/Local State"
    rm -f "$PROFILE"/SingletonLock "$PROFILE"/SingletonSocket "$PROFILE"/SingletonCookie
}

start_display() {
    mkdir -p /tmp/.X11-unix && chmod 1777 /tmp/.X11-unix
    spawn_as_neo Xvnc :1 -geometry "$NEO_SCREEN" -depth 24 -SecurityTypes None \
        -localhost -rfbport 5900 -AlwaysShared -nolisten tcp
    xvnc_pid=$!
    for _ in $(seq 1 100); do
        [ -S /tmp/.X11-unix/X1 ] && break
        kill -0 "$xvnc_pid" 2>/dev/null || die "Xvnc failed to start"
        sleep 0.1
    done
    [ -S /tmp/.X11-unix/X1 ] || die "Xvnc did not create display :1"

    spawn_as_neo vncconfig -nowin
    vncconfig_pid=$!
    spawn_as_neo openbox
    openbox_pid=$!
    # Loopback only: nginx is the only noVNC entry point exposed to the LAN.
    spawn_as_neo websockify --web /usr/share/novnc "127.0.0.1:${NEO_NOVNC_PORT}" localhost:5900 >/dev/null 2>&1
    websockify_pid=$!
}

sandbox_flags=(--no-sandbox)
is_true "$NEO_SANDBOX" && sandbox_flags=()

gpu_flags=()
if is_true "$NEO_SOFTWARE_GRAPHICS"; then
    gpu_flags=(--ignore-gpu-blocklist --disable-gpu-compositing)
fi

start_neo() {
    # shellcheck disable=SC2086  # NEO_ARGS is a flag list by design
    spawn_as_neo browserclaw \
        "${sandbox_flags[@]}" \
        "${gpu_flags[@]}" \
        --user-data-dir="$PROFILE" \
        --no-first-run \
        --no-default-browser-check \
        --password-store=basic \
        --browseros-proxy-port="$NEO_MCP_PORT" \
        --browseros-cdp-port="$CDP_PORT" \
        --browseros-server-port="$SERVER_PORT" \
        --disable-browseros-server-updater \
        --hide-crash-restore-bubble \
        --start-maximized \
        --disable-pinch \
        $NEO_ARGS
    neo_pid=$!
    neo_signaled=0
}

configure_neo() {
    for _ in $(seq 1 240); do
        curl -fsS "$MCP_URL/system/ready" >/dev/null 2>&1 && break
        sleep 0.5
    done
    curl -fsS "$MCP_URL/system/ready" >/dev/null 2>&1 || {
        log "Neo did not become ready"
        return 1
    }
    local human_help=false
    if is_true "${NEOHIVE_HUMAN_HELP:-true}"; then human_help=true; fi
    curl -fsS -X PUT "$MCP_URL/api/v1/settings/agent" -H 'Content-Type: application/json' \
        -d "{\"humanHelpEnabled\":$human_help}" >/dev/null || log "could not apply agent settings"
    log "Neo is ready"
}

term_neo() {
    if [ "$neo_signaled" = 0 ] && [ -n "$neo_pid" ]; then
        neo_signaled=1
        neo-quit "$CDP_PORT" || kill -TERM "$neo_pid" 2>/dev/null || true
    fi
}

# shellcheck disable=SC2317  # on_term is invoked by the TERM/INT trap
on_term() {
    stopping=1
    term_neo
}

shutdown() {
    local code=$1
    if [ -n "$neo_pid" ] && kill -0 "$neo_pid" 2>/dev/null; then
        log "Stopping Neo"
        term_neo
        for _ in $(seq 1 150); do
            kill -0 "$neo_pid" 2>/dev/null || break
            sleep 0.1
        done
        kill -KILL "$neo_pid" 2>/dev/null || true
    fi
    if [ -n "$configure_pid" ]; then
        kill -TERM "$configure_pid" 2>/dev/null || true
    fi
    for pid in "$node_pid" "$nginx_pid" "$websockify_pid" "$openbox_pid" "$vncconfig_pid" "$xvnc_pid"; do
        if [ -n "$pid" ]; then
            kill -TERM "$pid" 2>/dev/null || true
        fi
    done
    wait 2>/dev/null || true
    exit "$code"
}

trap on_term TERM INT

apply_ids
prepare_data
start_display
start_neo

configure_neo &
configure_pid=$!

mkdir -p /run/neohive
chown root:www-data /run/neohive 2>/dev/null || true
chmod 0750 /run/neohive

log "Starting neohive node"
"$NODE_PYTHON" -m multi_neo.node.cli serve &
node_pid=$!

# The node generates the TLS certificate and htpasswd file; nginx needs both.
for _ in $(seq 1 120); do
    [ -s "$NEOHIVE_DATA_DIR/identity/tls/cert.pem" ] && [ -s "$NEOHIVE_HTPASSWD_PATH" ] && break
    kill -0 "$node_pid" 2>/dev/null || die "neohive node exited during startup"
    sleep 0.5
done
[ -s "$NEOHIVE_DATA_DIR/identity/tls/cert.pem" ] || die "node TLS certificate was not created"
[ -s "$NEOHIVE_HTPASSWD_PATH" ] || die "noVNC htpasswd file was not created"

tls_paths=$("$NODE_PYTHON" -c '
from multi_neo.config import load_settings
from multi_neo.identity import gateway_tls
print(*gateway_tls(load_settings()), sep="|")
')
IFS='|' read -r gateway_cert gateway_key <<<"$tls_paths"
sed \
    -e "s|__GATEWAY_LISTEN__|${NEOHIVE_GATEWAY_LISTEN}:${NEOHIVE_NOVNC_PORT}|g" \
    -e "s|__ADMIN_PORT__|${NEOHIVE_ADMIN_PORT:-18080}|g" \
    -e "s|__LOCAL_PORT__|${NEOHIVE_LOCAL_PORT:-18081}|g" \
    -e "s|__NOVNC_UPSTREAM__|${NEOHIVE_NOVNC_UPSTREAM}|g" \
    -e "s|__HTPASSWD__|${NEOHIVE_HTPASSWD_PATH}|g" \
    -e "s|__CERT__|$gateway_cert|g" \
    -e "s|__KEY__|$gateway_key|g" \
    /usr/share/neohive/nginx.conf.template >/run/neohive/nginx.conf

log "Starting nginx HTTPS gateway on port $NEOHIVE_NOVNC_PORT"
nginx -c /run/neohive/nginx.conf -g 'daemon off;' &
nginx_pid=$!

while [ "$stopping" = 0 ]; do
    for name in xvnc openbox websockify; do
        pid_var="${name}_pid"
        if ! kill -0 "${!pid_var}" 2>/dev/null; then
            log "$name exited; stopping the container"
            shutdown 1
        fi
    done
    if ! kill -0 "$node_pid" 2>/dev/null; then
        log "neohive node exited; stopping the container"
        shutdown 1
    fi
    if ! kill -0 "$nginx_pid" 2>/dev/null; then
        log "nginx exited; stopping the container"
        shutdown 1
    fi
    if ! kill -0 "$neo_pid" 2>/dev/null; then
        wait "$neo_pid" 2>/dev/null || true
        log "Neo exited; restarting"
        sleep 2
        [ "$stopping" = 0 ] && start_neo
    fi
    sleep 1 &
    wait $! 2>/dev/null || true
done

shutdown 0

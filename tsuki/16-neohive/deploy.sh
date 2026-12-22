#!/usr/bin/env bash
# neohive deployment entry point: start, status, pairing, tokens and noVNC.
set -Eeuo pipefail

export NEOHIVE_CALLER_DIR="$PWD"
SCRIPT_PATH=$(realpath -- "${BASH_SOURCE[0]}")
SCRIPT_DIR=$(dirname -- "$SCRIPT_PATH")
cd "$SCRIPT_DIR"

readonly SERVICE="neohive"
readonly CLI_MODULE="multi_neo.node.cli"
readonly CONTAINER_PYTHON="/opt/neohive/venv/bin/python"

if [ -t 1 ]; then
    C_RESET=$'\033[0m'
    C_RED=$'\033[31m'
    C_GREEN=$'\033[32m'
    C_YELLOW=$'\033[33m'
    C_CYAN=$'\033[36m'
else
    C_RESET="" C_RED="" C_GREEN="" C_YELLOW="" C_CYAN=""
fi

info() { printf '%s%s%s\n' "$C_CYAN" "$*" "$C_RESET"; }
ok() { printf '%s%s%s\n' "$C_GREEN" "$*" "$C_RESET"; }
warn() { printf '%s%s%s\n' "$C_YELLOW" "$*" "$C_RESET" >&2; }
die() {
    printf '%s%s%s\n' "$C_RED" "$*" "$C_RESET" >&2
    exit 1
}

usage() {
    cat <<'EOF'
Usage: ./deploy.sh [command]

No command starts (or reuses) the single neohive service.

  link                  create ~/.local/bin/neohive
  doctor [--fix] [--browser]  check service and clients, optionally repair or test tabs
  install CLIENT        register MCP and skills for codex, opencode, claude or --all
  open [--code]         open dashboard, optionally issue a one-use code
  assist [--password]   open the current browser desktop for human assistance
  update [--source DIR] upgrade the installed deployment, preserving state
  peers                 show paired and discovered nodes
  restart               restart the existing service
  status                local node, discovery and pairing status
  logs                  follow node and Neo logs
  setup-code            one-use dashboard login code (5 minutes)
  certificate           print the public node trust anchor (PEM)
  gateway-certificate   print the HTTPS server certificate (PEM)
  admin-token           print the local administrator token
  admin-set             enter a replacement administrator token interactively
  admin-reset           rotate the administrator token (local container access)
  novnc-password        set or reset the noVNC password interactively
  pairing-code          create a one-time pairing code for this node
  pair                  pair with a peer (address, fingerprint, code)
  token create --agent --ttl 1h --once
  token list
  token revoke <token-id>
  client-config [codex|https] print JSON or Codex TOML for this directory
  mcp                   start stdio MCP with a supplied or single-use token
  build                 build the image only
  start                 start or update the service
  identity              print this node's id and TLS fingerprint
  stop                  stop the container
  down                  remove the container (keeps ./data)
  --help                this message

The first start creates .env and config/node.toml from their examples, builds the
container, and prompts for an administrator token in a terminal.
Unattended deployments generate a random administrator token. Re-running never
overwrites node identity, pairing, tokens or browser data.
EOF
}

require_docker() {
    command -v docker >/dev/null 2>&1 || die "docker is not installed"
    docker info >/dev/null 2>&1 || die "cannot access the Docker daemon (check permissions)"
    docker compose version >/dev/null 2>&1 || die "docker compose plugin is not available"
    case "$(uname -m)" in
        x86_64 | amd64 | aarch64 | arm64) ;;
        *) die "unsupported architecture: $(uname -m)" ;;
    esac
}

container_exists() {
    [ -n "$(docker compose ps -q "$SERVICE" 2>/dev/null || true)" ]
}

require_container() {
    container_exists || die "the neohive container is not running; run ./deploy.sh first"
}

ensure_env() {
    if [ ! -f .env ]; then
        cp .env.example .env
        info "created .env from .env.example"
    fi
}

ensure_files() {
    ensure_env
    if [ ! -f config/node.toml ]; then
        cp config/node.example.toml config/node.toml
        info "created config/node.toml from config/node.example.toml"
    fi
    mkdir -p data
}

port_in_use() {
    ss -ltnH "sport = :$1" 2>/dev/null | grep -q .
}

check_ports() {
    local ports=(
        "${NEOHIVE_PORT:-${NEOHIVE_NOVNC_PORT:-7889}}"
        "${NEOHIVE_ADMIN_PORT:-18080}"
        "${NEOHIVE_LOCAL_PORT:-18081}"
        "${NEO_MCP_PORT:-9010}"
        "${NEO_NOVNC_PORT:-6080}"
    )
    local port
    for port in "${ports[@]}"; do
        if port_in_use "$port"; then
            die "TCP port $port is already in use; stop the other service or change the port settings"
        fi
    done
}

load_env() {
    if [ -f .env ]; then
        set -a
        # shellcheck disable=SC1091
        . ./.env
        set +a
    fi
}

node_cli() {
    docker compose exec -T "$SERVICE" "$CONTAINER_PYTHON" -m "$CLI_MODULE" "$@"
}

build_image() {
    if docker buildx version >/dev/null 2>&1; then
        docker compose build "$SERVICE"
    else
        local image
        image=$(docker compose config --images "$SERVICE")
        local args=()
        if [[ -n "${NEO_IMAGE:-}" ]]; then
            args+=(--build-arg "NEO_IMAGE=$NEO_IMAGE")
        fi
        DOCKER_BUILDKIT=0 docker build -t "$image" "${args[@]}" .
    fi
}

start() {
    require_docker
    ensure_files
    load_env
    local mode=host address="${NEOHIVE_BIND:-127.0.0.1}"
    if [[ "${COMPOSE_FILE:-}" == *compose.local.yaml* ]]; then
        mode=local
    elif ! container_exists; then
        check_ports
    fi
    local image="${NEOHIVE_IMAGE:-neohive:local}" admin_init
    admin_init=$(docker image inspect --format '{{index .Config.Labels "neohive.admin-init"}}' "$image" 2>/dev/null || true)
    if [[ "$admin_init" != 1 ]]; then
        build_image
    fi
    if [ -t 0 ] && [ -t 1 ] && ! container_exists; then
        docker compose run --rm --no-deps --entrypoint "$CONTAINER_PYTHON" \
            "$SERVICE" -m "$CLI_MODULE" admin-init
    fi
    info "starting neohive ($mode)"
    if ! docker compose up -d --wait --wait-timeout 300; then
        docker compose logs --tail=120 "$SERVICE" >&2 || true
        die "neohive did not become healthy"
    fi
    ok "neohive is running"
    docker compose ps "$SERVICE"

    local origin="https://$address:${NEOHIVE_PORT:-${NEOHIVE_NOVNC_PORT:-7889}}"
    if [[ -t 0 && -t 1 ]]; then
        local code
        code=$(node_cli setup-code)
        printf '\n  管理台（点击登录，5 分钟内有效一次，请勿分享）\n  %s/#%s\n' "$origin" "$code"
        printf '\n  直接打开浏览器    neohive assist\n  查看备用账密      neohive assist --password\n'
    else
        printf '  Dashboard: %s/\n' "$origin"
    fi
    printf '  MCP: %s/mcp\n' "$origin"
}

cmd_status() {
    require_docker
    require_container
    node_cli status
}

cmd_logs() {
    require_docker
    docker compose logs -f --tail=200 "$SERVICE"
}

cmd_admin_token() {
    require_docker
    require_container
    node_cli admin-token
}

cmd_admin_reset() {
    require_docker
    require_container
    if [ -t 0 ]; then
        local answer
        read -r -p "rotate the administrator token? [y/N] " answer
        case "$answer" in
            y | Y | yes | YES) ;;
            *) die "cancelled" ;;
        esac
    fi
    node_cli admin-reset
}

cmd_novnc_password() {
    require_docker
    require_container
    local first second
    read -r -s -p "new noVNC password: " first
    printf '\n'
    read -r -s -p "repeat noVNC password: " second
    printf '\n'
    [ "$first" = "$second" ] || die "passwords do not match"
    [ -n "$first" ] || die "password is empty"
    printf '%s\n' "$first" | node_cli novnc-password --stdin
}

cmd_pairing_code() {
    require_docker
    require_container
    node_cli pairing-code
}

cmd_pair() {
    require_docker
    require_container
    node_cli pair "$@"
}

cmd_token() {
    require_docker
    require_container
    node_cli token "$@"
}

cmd_client_config() {
    require_docker
    require_container
    if [[ "${1:-}" == https ]]; then
        load_env
        local address="${2:-${NEOHIVE_BIND:-127.0.0.1}}"
        [[ "$address" =~ ^[a-zA-Z0-9.-]+$ && "$address" != 0.0.0.0 ]] ||
            die "provide a reachable DNS name or IPv4 address: ./deploy.sh client-config https HOST"
        node_cli client-config --format https | sed "s|https://127.0.0.1:|https://$address:|"
    else
        node_cli client-config --project-dir "$SCRIPT_DIR" --format "${1:-json}"
    fi
}

cmd_mcp() {
    local options=()
    if [[ -n "${NEOHIVE_AGENT_TOKEN_FILE:-}" ]]; then
        NEOHIVE_AGENT_TOKEN=$(<"$NEOHIVE_AGENT_TOKEN_FILE")
        export NEOHIVE_AGENT_TOKEN
    fi
    if [[ -v NEOHIVE_AGENT_TOKEN ]]; then
        [[ -n "$NEOHIVE_AGENT_TOKEN" ]] || die "empty agent token"
    else
        options=(--issue-once)
        if [[ -z "${NEOHIVE_TARGET_NODE:-}${NEOHIVE_LABELS:-}" && -f config/default-node ]]; then
            NEOHIVE_TARGET_NODE=$(<config/default-node)
            [[ -n "$NEOHIVE_TARGET_NODE" ]] || die "empty config/default-node"
            export NEOHIVE_TARGET_NODE
        fi
    fi
    exec docker compose exec -T -e NEOHIVE_AGENT_TOKEN -e NEOHIVE_TARGET_NODE \
        -e NEOHIVE_LABELS "$SERVICE" "$CONTAINER_PYTHON" -m "$CLI_MODULE" proxy "${options[@]}"
}

cmd_identity() {
    require_docker
    require_container
    node_cli identity
}

cmd_stop() {
    require_docker
    docker compose stop "$SERVICE"
}

cmd_down() {
    require_docker
    docker compose down
    ok "container removed; ./data was kept"
}

cmd_link() {
    local target="$HOME/.local/bin/neohive"
    mkdir -p -- "$HOME/.local/bin"
    if [[ ! -e "$target" && ! -L "$target" ]]; then
        ln -s -- "$SCRIPT_DIR/deploy.sh" "$target"
    fi
    [[ "$target" -ef "$SCRIPT_DIR/deploy.sh" ]] || die "$target already exists"
    ok "Linked $target"
    [[ ":$PATH:" == *":$HOME/.local/bin:"* ]] || warn 'Add ~/.local/bin to PATH'
}

cmd_open() {
    local mode=$1
    shift
    case "$mode" in
        open) [[ $# == 0 || ($# == 1 && $1 == --code) ]] || die "usage: neohive open [--code]" ;;
        assist)
            [[ $# == 0 || ($# == 1 && $1 == --password) ]] || die "usage: neohive assist [--password]"
            if [[ $# == 1 && ! -t 1 ]]; then die "use --password only in a trusted terminal"; fi
            ;;
    esac
    require_docker
    require_container
    load_env
    local host="${NEOHIVE_BIND:-127.0.0.1}" url
    if [[ "$host" == 0.0.0.0 ]]; then host=127.0.0.1; fi
    url="https://$host:${NEOHIVE_PORT:-${NEOHIVE_NOVNC_PORT:-7889}}/"
    if [[ "$mode" == assist ]]; then
        if [[ $# == 1 ]]; then
            printf '用户名：neohive\n密码：'
            docker compose exec -T "$SERVICE" cat /data/node/novnc.password
            printf '\n'
        fi
        if [[ -t 1 || -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" || "$OSTYPE" == darwin* ]]; then
            local code
            code=$(node_cli desktop-code)
            url+="#$code"
            info "浏览器桌面将自动连接，无需输入账号密码。"
            if [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] && command -v xdg-open >/dev/null; then
                xdg-open "$url" && return 0
            elif [[ "$OSTYPE" == darwin* ]]; then
                open "$url" && return 0
            fi
            [[ -t 1 ]] || die "请在私人终端运行 neohive assist"
            info "请打开以下链接，仅限本人使用，90 秒内有效一次。"
            printf '%s\n' "$url"
            return 0
        else
            url+="vnc/vnc.html?autoconnect=true&resize=scale&path=vnc%2Fwebsockify"
        fi
    elif [[ $# == 1 ]]; then
        node_cli setup-code
    fi
    printf '%s\n' "$url"
    if [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] && command -v xdg-open >/dev/null; then
        xdg-open "$url" || warn "Open the dashboard URL manually"
    elif [[ "$OSTYPE" == darwin* ]]; then
        open "$url" || warn "Open the dashboard URL manually"
    fi
}

main() {
    local command=${1:-start}
    case "$command" in
        link) cmd_link ;;
        doctor | install)
            export PATH="$PATH:$HOME/.local/bin"
            command -v uv >/dev/null || die "install uv for client management and diagnostics"
            load_env
            exec uv run --no-project --script "$SCRIPT_DIR/manage.py" "$@"
            ;;
        open | assist) cmd_open "$@" ;;
        update)
            shift
            exec bash "$SCRIPT_DIR/bootstrap.sh" update "$@"
            ;;
        peers)
            require_docker
            require_container
            node_cli peers
            ;;
        restart)
            require_docker
            docker compose restart "$SERVICE"
            ;;
        start) start ;;
        build)
            require_docker
            ensure_env
            load_env
            build_image
            ;;
        status) cmd_status ;;
        logs) cmd_logs ;;
        setup-code) node_cli setup-code ;;
        certificate) docker compose exec -T "$SERVICE" cat /data/node/identity/tls/cert.pem ;;
        gateway-certificate)
            docker compose exec -T "$SERVICE" sh -ec '
                cd /data/node/identity/tls
                if [ -f gateway.pem ]; then cat gateway.pem; else cat cert.pem; fi'
            ;;
        admin-token) cmd_admin_token ;;
        admin-set)
            require_docker
            require_container
            docker compose exec "$SERVICE" "$CONTAINER_PYTHON" -m "$CLI_MODULE" admin-set
            ;;
        admin-reset) cmd_admin_reset ;;
        novnc-password) cmd_novnc_password ;;
        pairing-code) cmd_pairing_code ;;
        pair) cmd_pair "${@:2}" ;;
        token)
            shift
            cmd_token "$@"
            ;;
        client-config) cmd_client_config "${@:2}" ;;
        mcp) cmd_mcp ;;
        identity) cmd_identity ;;
        stop) cmd_stop ;;
        down) cmd_down ;;
        -h | --help | help) usage ;;
        *) die "unknown command: $command (try --help)" ;;
    esac
}

main "$@"

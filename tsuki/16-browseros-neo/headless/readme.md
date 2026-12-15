# browseros-neo in no-gui host with docker

for no gui host, like ubuntu server, pve, ...;

use noVNC to offer the browseros-neo;

all services in docker compose, require dirs mount only.

```text
headless/
├── compose.yaml
├── config/
│   ├── desktop.sh
│   ├── neo.toml
│   └── mcp-nginx.conf
└── data/                 # mount to Neo:/data, include browseros-neo's profile, cookie, downloads and agent records, it might contain login tokens.
```

## usage

```sh
docker compose up -d --wait
docker compose ps
```

noVNC: `http://HOST_IP:6080`, for human.
MCP: `http://HOST_IP:9010/mcp`

## Browser interface

The noVNC desktop keeps BrowserOS extensions and the full browser controls.
`config/desktop.sh` skips the minimal UI settings in the upstream entrypoint.
Keep this file alongside `neo.toml` when deploying. After an image upgrade,
check the toolbar, new tab page, bookmark bar settings and window buttons.

## agents' registration

```sh
codex mcp add browseros-neo --url http://127.0.0.1:9010/mcp
opencode mcp add --global browseros-neo --url http://127.0.0.1:9010/mcp
codex mcp get browseros-neo
opencode mcp list
```

check mcp handshake:

```sh
curl --noproxy '*' -sS \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"diagnostic","version":"1.0"}}}' \
  http://127.0.0.1:9010/mcp
```

## nginx

allow lan's hosts use this MCP: `agent → HOST_IP:9010 → nginx → browseros-neo MCPs in docker`

## proxy

Inside a container `127.0.0.1` is the container itself, not the Docker host. 

To let the neo browser use a proxy running on the host, map the host gateway and point both Neo and the environment at it:

```yaml
services:
  neo:
    extra_hosts:
      - "host.docker.internal:host-gateway"
    environment:
      NEO_ARGS: "--proxy-server=http://host.docker.internal:1080"
      HTTP_PROXY: "http://host.docker.internal:1080"
      HTTPS_PROXY: "http://host.docker.internal:1080"
      NO_PROXY: "localhost,127.0.0.1,::1"
```

- `NEO_ARGS=--no-proxy-server` explicitly disables the browser proxy; replace it instead of stacking both flags.
- `HTTP_PROXY`/`HTTPS_PROXY` cover tools that honour the environment; Chromium itself reads `--proxy-server`.
- `docker pull` uses the Docker daemon proxy (`/etc/systemd/system/docker.service.d/proxy.conf`), not these variables.
- `docker build` needs `--build-arg HTTP_PROXY=... HTTPS_PROXY=...`.

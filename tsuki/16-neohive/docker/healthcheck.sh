#!/usr/bin/env bash
# Container health check: node surfaces, noVNC auth entry, and raw-port isolation.
set -euo pipefail

NOVNC_PORT="${NEOHIVE_NOVNC_PORT:-7889}"
ADMIN_PORT="${NEOHIVE_ADMIN_PORT:-18080}"
gateway="${NEOHIVE_GATEWAY_LISTEN:-0.0.0.0}"
if [ "$gateway" = 0.0.0.0 ]; then gateway=127.0.0.1; fi
MCP_PORT="${NEO_MCP_PORT:-9010}"
RAW_NOVNC_PORT="${NEO_NOVNC_PORT:-6080}"

fail() { printf 'healthcheck: %s\n' "$*" >&2; exit 1; }

# The node is alive and its local Neo readiness is visible.
health=$(curl -fsS --max-time 3 "http://127.0.0.1:${ADMIN_PORT}/healthz") \
    || fail "node administration health endpoint is unreachable"
printf '%s' "$health" | jq -e '.neo.ready == true' >/dev/null \
    || fail "local Neo is not ready"

# Peer HTTPS answers with the node identity.
curl --noproxy "*" -fsSk --max-time 3 "https://${gateway}:${NOVNC_PORT}/peer/v1/identity" \
    | jq -e '.node_id and .fingerprint' >/dev/null \
    || fail "peer HTTPS identity endpoint is not working"

# noVNC is reachable only with desktop credentials.
code=$(curl --noproxy "*" -ksS -o /dev/null -w '%{http_code}' --max-time 3 \
    "https://${gateway}:${NOVNC_PORT}/vnc/vnc.html")
[ "$code" = "401" ] || fail "noVNC entry returned HTTP $code without credentials (expected 401)"

# Raw noVNC must listen on loopback only.
listeners=$(ss -ltnH "sport = :${RAW_NOVNC_PORT}" 2>/dev/null || true)
[ -n "$listeners" ] || fail "raw noVNC is not listening"
if printf '%s\n' "$listeners" | grep -Eq "(^|[[:space:]])(0\.0\.0\.0|\[::\]|\*):${RAW_NOVNC_PORT}"; then
    fail "raw noVNC is listening on a non-loopback address"
fi

# Raw Neo MCP must reject non-loopback clients. A non-loopback address is
# chosen without sending traffic; if none exists the check is skipped.
ip=$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9]+(\.[0-9]+){3}$' | head -1)
if [ -n "$ip" ]; then
    if curl -fsS --max-time 2 "http://${ip}:${MCP_PORT}/system/ready" >/dev/null 2>&1; then
        fail "raw Neo MCP accepted a non-loopback request"
    fi
fi

exit 0

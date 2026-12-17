# syntax=docker/dockerfile:1
#
# One neohive container: BrowserOS neo + the node process + nginx.
# The Neo digest is pinned so a rebuild cannot silently change the browser.
ARG NEO_IMAGE=ghcr.io/browseros-ai/neo@sha256:9f6302905f4db0d7d58a13e00b74cfc5c4448c5a7517a36700581a48e102d72e
FROM ${NEO_IMAGE}

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    NEOHIVE_DATA_DIR=/data/node \
    NEOHIVE_CONFIG=/etc/neohive/node.toml \
    NEOHIVE_HTPASSWD_PATH=/run/neohive/htpasswd \
    NEOHIVE_NGINX_CONFIG=/run/neohive/nginx.conf \
    PATH=/opt/neohive/venv/bin:$PATH

RUN apt-get -o Acquire::Retries=3 update \
 && apt-get install -y --no-install-recommends \
      nginx python3 python3-venv iproute2 \
 && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /opt/neohive/venv
COPY app/pyproject.toml app/uv.lock /opt/neohive/app/
# Use the committed lock so a rebuild cannot pick up a different MCP SDK shape.
RUN /opt/neohive/venv/bin/pip install --no-cache-dir uv==0.8.17 \
 && cd /opt/neohive/app \
 && /opt/neohive/venv/bin/uv export --frozen --no-dev --no-emit-project -o /tmp/neohive-requirements.txt \
 && /opt/neohive/venv/bin/pip install --no-cache-dir -r /tmp/neohive-requirements.txt \
 && /opt/neohive/venv/bin/pip uninstall -y uv

COPY app /opt/neohive/app
RUN /opt/neohive/venv/bin/pip install --no-cache-dir --no-deps /opt/neohive/app

COPY docker/nginx.conf /usr/share/neohive/nginx.conf.template
COPY docker/entrypoint.sh /usr/local/bin/neohive-entrypoint
COPY docker/healthcheck.sh /usr/local/bin/neohive-healthcheck
RUN chmod 0755 /usr/local/bin/neohive-entrypoint /usr/local/bin/neohive-healthcheck

# Debian omits the version metadata requested by the noVNC UI.
RUN if [ ! -f /usr/share/novnc/package.json ]; then \
      dpkg-query -W -f='{"version":"${Version}"}' novnc > /usr/share/novnc/package.json; \
    fi

LABEL neohive.admin-init="1"
EXPOSE 7889

HEALTHCHECK --interval=30s --timeout=10s --start-period=180s --retries=3 \
    CMD ["/usr/local/bin/neohive-healthcheck"]

ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/neohive-entrypoint"]

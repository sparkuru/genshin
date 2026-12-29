ARG BASE=node:22.23.4-bookworm@sha256:63538dfe497cc29dfafdda25ada09b46db68a3f4cc205abf1f5d6bf0913f3384
FROM node:22.23.4-bookworm@sha256:63538dfe497cc29dfafdda25ada09b46db68a3f4cc205abf1f5d6bf0913f3384 AS node
COPY sample.c /tmp/sample.c
RUN cc -O0 -o /tmp/rea-sample /tmp/sample.c
FROM ${BASE} AS common
USER root
COPY --from=node /usr/local/ /usr/local/
WORKDIR /opt/reahive
COPY --from=node /tmp/rea-sample ./sample
RUN command -v ps && command -v tar && node --version
ENV HOME=/tmp NO_COLOR=1
ENTRYPOINT ["/bin/sh", "/opt/reahive/entry.sh"]
COPY entry.sh .
FROM common AS release
ARG VERSION
RUN npm install --ignore-scripts --no-fund --no-audit --engine-strict "rea-agents@${VERSION}" && npm cache clean --force
RUN ln -s node_modules/rea-agents upstream && ln -s upstream/skills/reverse-engineer-anything guide && test -s guide/SKILL.md
FROM node AS compiler
WORKDIR /opt/reahive/upstream
ADD source.tar .
RUN npm ci --no-audit --no-fund --engine-strict && npm run compile && npm prune --omit=dev --ignore-scripts && npm cache clean --force
FROM common AS source
COPY --from=compiler /opt/reahive/upstream ./upstream
RUN ln -s upstream/.agents/skills/reverse-engineer-anything guide && test -s guide/SKILL.md

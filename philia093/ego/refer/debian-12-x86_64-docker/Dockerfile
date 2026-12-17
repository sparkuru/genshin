ARG BASE=debian:bookworm-slim
FROM ${BASE}
RUN apt-get update && apt-get install -y --no-install-recommends bash git ripgrep tmux openssh-client ca-certificates && rm -rf /var/lib/apt/lists/*
USER 65534:65534
WORKDIR /tmp

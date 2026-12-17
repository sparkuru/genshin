ARG BASE=arm64v8/alpine:3.23
FROM ${BASE}
RUN apk add --no-cache bash git ripgrep tmux openssh-client coreutils ca-certificates
USER 65534:65534
WORKDIR /tmp

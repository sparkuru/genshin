#!/usr/bin/env bash
set -euo pipefail
id=alpine-3.23-arm64-docker
arch=arm64
base=${BASE:-arm64v8/alpine:3.23}
tag=${TAG:-ego/$id:local}
platform=linux/$arch
cd "$(dirname "$0")"
case ${1:-} in
  fetch) docker pull --platform "$platform" "$base" ;;
  build) docker build --platform "$platform" -t "$tag" --build-arg "BASE=$base" - < Dockerfile ;;
  smoke|run|shell)
    action=$1
    shift
    image=$tag
    opts=()
    if [[ $action == smoke ]]; then
      image=$base
      set -- sh -ec 'uname -m; cat /etc/os-release; id; echo OK > test; grep -x OK test'
    elif [[ $action == shell ]]; then
      opts+=(-it)
      set -- /bin/bash
    fi
    [[ $(docker image inspect -f '{{.Architecture}}' "$image") == "$arch" ]]
    if [[ -n ${INPUT:-} ]]; then
      [[ $INPUT == /* && -d $INPUT ]]
      opts+=(--mount "type=bind,src=$INPUT,dst=/input,readonly")
    fi
    exec docker run --rm --platform "$platform" --network none --cap-drop ALL \
      --security-opt no-new-privileges --user 65534:65534 \
      --tmpfs "/work:exec,mode=1777,size=${SIZE:-64m}" -w /work "${opts[@]}" "$image" "$@" ;;
  *) echo 'fetch | smoke | build | run command ... | shell'; exit 2 ;;
esac

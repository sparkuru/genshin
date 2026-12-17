#!/bin/bash
set -euo pipefail
umask 077
[[ $(uname -sm) == "Darwin arm64" ]] || { echo "Apple Silicon macOS required" >&2; exit 1; }
root=${EGO_HOME:-$HOME/.local/share/ego}/macos-14-arm64-tart
[[ $root == /* ]] || exit 2
export TART_HOME="$root/state" TART_NO_AUTO_PRUNE=1 TART_NO_TELEMETRY=1
mkdir -p "$root" "$TART_HOME"
t="$root/tart.app/Contents/MacOS/tart"
image=ghcr.io/cirruslabs/macos-sonoma-base@sha256:e2ebdfc4d354b336fe00d729c11a8136a019b8046f41cc183a2fe51b85d18f49
work=ego-work-${RUN_ID:-01}
[[ $work =~ ^ego-work-[a-zA-Z0-9_-]+$ ]] || exit 2
flags=(--no-graphics --no-audio --no-clipboard --no-usb-accessories)
case ${1:-} in
  install)
    cd "$root"
    [[ ! -e tart.app ]] || { echo "tart.app exists" >&2; exit 1; }
    curl -fL --retry 3 https://github.com/openai/tart/releases/download/2.43.0/tart.tar.gz -o tart.tar.gz
    echo '5816bc7d7c292bea1255a0f6a394d3765b07fe776ed899cf8e8de4459a2c1411  tart.tar.gz' | shasum -a 256 -c -
    tar xzf tart.tar.gz
    codesign --verify --deep --strict tart.app
    "$t" --version ;;
  base)
    [[ ! -e $root/key && ! -e $root/key.pub ]] || exit 1
    ssh-keygen -q -t ed25519 -C macos-aarch64 -N '' -f "$root/key"
    "$t" clone "$image" ego-base
    "$t" set ego-base --cpu "${CPU:-2}" --memory "${MEMORY:-4096}" ;;
  boot-base) exec "$t" run ego-base "${flags[@]}" ;;
  configure)
    "$t" exec -i ego-base sudo -n /bin/bash -c "$(cat "$(dirname "$0")/guest.sh")" lab ego-mac01 <"$root/key.pub"
    key=$("$t" exec ego-base sudo -n cat /etc/ssh/ego_lab_ed25519.pub)
    printf '%s\n' "$key" | ssh-keygen -lf -
    (set -C; printf 'ego-mac01 %s\n' "$key" >"$root/known_hosts") ;;
  halt-base) "$t" exec ego-base sudo -n /sbin/shutdown -h now ;;
  clone) "$t" clone ego-base "$work" ;;
  start) exec "$t" run "$work" "${flags[@]}" ;;
  ip) "$t" ip "$work" ;;
  ssh)
    shift
    ip=$("$t" ip "$work")
    exec ssh -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -o IdentityAgent=none \
      -o StrictHostKeyChecking=yes -o HostKeyAlias=ego-mac01 -o UserKnownHostsFile="$root/known_hosts" \
      -i "$root/key" "tester@$ip" "$@" ;;
  stop) "$t" exec "$work" sudo -n /sbin/shutdown -h now ;;
  list) "$t" list ;;
  *) echo 'install | base | boot-base | configure | halt-base | list | clone | start | ip | ssh [command] | stop' >&2; exit 2 ;;
esac

#!/usr/bin/env bash
set -euo pipefail
umask 077
root=${EGO_HOME:-$HOME/.local/share/ego}/windows-11-x86_64-kvm
[[ $root == /* && $root != *,* ]] || exit 2
mkdir -p "$root/media"
exec 9>"$root/lock"
flock -n 9 || exit 1
base=$root/base
iso=${TINY11_ISO:-$root/media/tiny11.iso}
digest=${ISO_SHA256:-dc4931454eb0aa19bea1bf39550af7d9c6e3f7f04ddbc643bcf16d99fa122a1c}
id=${2:-work01}
[[ $id =~ ^[a-zA-Z0-9_-]+$ ]] || exit 2
work=$root/run-$id
fetch() {
  local file=$root/media/${1##*/}
  if [[ ! -f $file ]]; then
    curl -fL --retry 2 --output "$file.part" "https://github.com/$1"
    printf '%s  %s\n' "$2" "$file.part" | sha256sum -c -
    mv "$file.part" "$file"
  fi
  printf '%s  %s\n' "$2" "$file" | sha256sum -c -
  cp "$file" "$stage/"
}
case ${1:-} in
  tools)
    stage=$(mktemp -d "$root/tools.XXXXXXXX")
    fetch PowerShell/Win32-OpenSSH/releases/download/10.4.0.0p1-Preview/OpenSSH-Win64.zip b67ff8becd203502190ec42ac7787c24c2cd3325ed7700485fe7a1c83d2a7957
    fetch git-for-windows/git/releases/download/v2.56.1.windows.2/MinGit-2.56.1.2-64-bit.zip e9a9cad9be796c049d2bf709aadb728d85615011675b8e0c67548bda66f30d28
    fetch BurntSushi/ripgrep/releases/download/16.0.0/ripgrep-16.0.0-x86_64-pc-windows-msvc.zip f418ae83e63046a94a7b5f3a44bf3a169f66e689164856ecee02547131c73931
    if [[ ! -e $root/key ]]; then ssh-keygen -q -t ed25519 -N '' -f "$root/key"; fi
    ssh-keygen -y -f "$root/key" > "$stage/tester.pub"
    cp "$(dirname "$0")/guest.ps1" "$stage/"
    xorriso -as mkisofs -J -r -V EGOTOOLS -o "$stage.iso" "$stage"
    mv "$stage.iso" "$root/tools.iso"
    exit ;;
  verify|install)
    [[ $digest =~ ^[a-fA-F0-9]{64}$ && $iso == /* && $iso != *,* ]] || exit 2
    printf '%s  %s\n' "$digest" "$iso" | sha256sum -c -
    if [[ $1 == verify ]]; then exit 0; fi
    [[ -f $root/tools.iso ]]
    mkdir "$base" "$base/tpm"
    cp "${OVMF_VARS:-/usr/share/OVMF/OVMF_VARS_4M.fd}" "$base/vars.fd"
    cp "${OVMF_CODE:-/usr/share/OVMF/OVMF_CODE_4M.fd}" "$base/code.fd"
    cat /proc/sys/kernel/random/uuid > "$base/uuid"
    qemu-img create -f qcow2 "$base/os.qcow2" "${DISK:-80G}" ;;
  setup) [[ ! -e $base/sealed ]] || exit 2 ;;
  seal)
    [[ ! -e $base/sealed ]]
    qemu-img check "$base/os.qcow2"
    touch "$base/sealed"
    exit ;;
  clone)
    [[ -f $base/sealed ]]
    mkdir "$work"
    cp -a "$base/vars.fd" "$base/tpm" "$work/"
    qemu-img create -f qcow2 -F qcow2 -b "$base/os.qcow2" "$work/os.qcow2"
    exit ;;
  start) [[ -f $base/sealed && -f $work/os.qcow2 ]] ;;
  *) echo 'tools | verify | install | setup | seal | clone ID | start ID'; exit 2 ;;
esac
extra=()
if [[ $1 == start ]]; then
  active=$work
else
  active=$base
  if [[ $1 == install ]]; then
    extra+=(-drive "file=$iso,media=cdrom,readonly=on" -boot once=d)
  fi
  extra+=(-drive "file=$root/tools.iso,media=cdrom,readonly=on")
fi
sock=$(mktemp -d /tmp/ego-tpm.XXXXXXXX)
swtpm socket --tpm2 --tpmstate "dir=$active/tpm" --ctrl "type=unixio,path=$sock/tpm" &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true; rmdir "$sock" 2>/dev/null || true' EXIT
for i in {1..100}; do [[ -S $sock/tpm ]] && break; sleep 0.05; done
[[ -S $sock/tpm ]]
qemu-system-x86_64 -machine q35,accel=kvm -cpu host -smp "${CPU:-4}" -m "${RAM:-6144}" \
  -uuid "$(cat "$base/uuid")" \
  -drive "if=pflash,format=raw,unit=0,readonly=on,file=$base/code.fd" \
  -drive "if=pflash,format=raw,unit=1,file=$active/vars.fd" \
  -drive "file=$active/os.qcow2,format=qcow2,if=ide" "${extra[@]}" \
  -chardev "socket,id=chrtpm,path=$sock/tpm" -tpmdev emulator,id=tpm0,chardev=chrtpm \
  -device tpm-crb,tpmdev=tpm0 -vga std -display none -vnc "127.0.0.1:${DISPLAY_ID:-7}" \
  -nic "user,model=e1000e,ipv6=off,restrict=${RESTRICT:-on},hostfwd=tcp:127.0.0.1:${PORT:-49272}-:22"

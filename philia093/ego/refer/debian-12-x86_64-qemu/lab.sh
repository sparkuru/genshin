#!/usr/bin/env bash
set -euo pipefail
umask 077
id=debian-12-x86_64-qemu
root=${EGO_HOME:-$HOME/.local/share/ego}/$id
[[ $root == /* ]] || exit 2
port=${SSH_PORT:-49271}
url=${IMAGE_URL:-https://cloud.debian.org/images/cloud/bookworm/20261209-2687/debian-12-generic-amd64-20261209-2687.qcow2}
digest=${IMAGE_SHA512:-8798aa4d5fcda63ffe818fd6bc3b8ee5d8837fe2a7346bebc3bf21fc7ee3935094417e649bb08a5678fb9303b30b2bf18d147da56c2447563f2a21471c5a6adf}
mkdir -p "$root"
cd "$root"
verify() { printf '%s  %s\n' "$digest" "$1" | sha512sum -c -; }
case ${1:-} in
fetch)
  if [[ ! -e base.qcow2 ]]; then
    curl -fL --retry 2 -o base.part "$url"
    verify base.part
    mv base.part base.qcow2
    chmod 400 base.qcow2
  fi
  verify base.qcow2 ;;
new)
  verify base.qcow2
  mkdir work
  cd work
  ssh-keygen -q -t ed25519 -N '' -f key
  ssh-keygen -q -t ed25519 -N '' -f host
  printf '[127.0.0.1]:%s %s\n' "$port" "$(cat host.pub)" > known_hosts
  echo "$port" > port
  printf 'instance-id: ego-%s\nlocal-hostname: ego-debian\n' "$(cat /proc/sys/kernel/random/uuid)" >meta-data
  cat >user-data <<CLOUD
#cloud-config
users:
  - name: tester
    shell: /bin/bash
    lock_passwd: true
    sudo: ["ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff"]
    ssh_authorized_keys:
      - $(cat key.pub)
ssh_pwauth: false
disable_root: true
ssh_keys:
  ed25519_private: |
$(sed 's/^/    /' host)
  ed25519_public: $(cat host.pub)
CLOUD
  xorriso -as mkisofs -quiet -V cidata -J -r -o seed.iso user-data meta-data
  qemu-img create -f qcow2 -F qcow2 -b "$root/base.qcow2" disk.qcow2
  qemu-img resize disk.qcow2 "${DISK:-12G}" ;;
start)
  cd work
  accel=(-accel tcg -cpu max)
  if [[ -w /dev/kvm && ${ACCEL:-auto} != tcg ]]; then accel=(-accel kvm -cpu host); fi
  exec qemu-system-x86_64 "${accel[@]}" -m "${RAM:-1536}" -smp "${CPUS:-2}" \
    -drive file=disk.qcow2,format=qcow2,if=virtio -cdrom seed.iso \
    -nic "user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:$(cat port)-:22" \
    -display none -serial stdio -monitor none -no-reboot ;;
ssh|stop)
  cd work
  action=$1
  shift
  if [[ $action == stop ]]; then set -- "sudo -n /usr/bin/systemctl poweroff"; fi
  exec ssh -F /dev/null -o IdentitiesOnly=yes -o BatchMode=yes -o HostKeyAlgorithms=ssh-ed25519 \
    -o StrictHostKeyChecking=yes -o UserKnownHostsFile=known_hosts -i key -p "$(cat port)" tester@127.0.0.1 "$@" ;;
archive)
  qemu-img check work/disk.qcow2
  mv -T work "saved-$(date +%s)-$$" ;;
*) echo 'bash lab.sh fetch|new|start|ssh [command]|stop|archive'; exit 2 ;;
esac

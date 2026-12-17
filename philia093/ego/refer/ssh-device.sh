#!/usr/bin/env bash
# Run from the selected Docker platform directory after lab.sh build.
set -euo pipefail
umask 077
id=$(basename "$PWD")
case $id in
  debian-12-x86_64-docker) arch=amd64; install='apt-get update && apt-get install -y openssh-server && useradd -m -s /bin/bash tester' ;;
  alpine-3.23-*-docker) arch=amd64; [[ $id != *arm64* ]] || arch=arm64
    install='apk add --no-cache openssh-server && adduser -D -s /bin/bash tester' ;;
  *) echo 'Enter a supported Docker platform directory' >&2; exit 2 ;;
esac
base=${TAG:-ego/$id:local}
root=${EGO_HOME:-$HOME/.local/share/ego}/$id
[[ $root == /* ]] || exit 2
mkdir -p "$root"
cd "$root"
exec 9>lock
flock -n 9 || exit 1
verify() {
  cid=$(cat active/cid)
  [[ $cid =~ ^[a-f0-9]{64}$ ]]
  [[ $(docker inspect -f '{{index .Config.Labels "ego.owner"}}' "$cid") == "$(cat active/owner)" ]]
}
case ${1:-} in
  build)
    docker build --platform "linux/$arch" -t "$base-ssh" - <<DOCKER
FROM $base
USER root
RUN $install && passwd -d tester && mkdir -p /run/sshd /home/tester/.ssh && rm -f /etc/ssh/ssh_host_*
ENTRYPOINT ["/usr/sbin/sshd","-D","-e","-f","/dev/null","-h","/etc/ssh/ssh_host_ed25519_key","-o","AllowUsers=tester","-o","AuthenticationMethods=publickey","-o","PasswordAuthentication=no","-o","PermitEmptyPasswords=no","-o","Subsystem=sftp internal-sftp"]
DOCKER
    ;;
  start)
    mkdir active
    cd active
    ssh-keygen -q -t ed25519 -N '' -f key
    cat /proc/sys/kernel/random/uuid > owner
    docker create --platform "linux/$arch" --hostname ego-docker --label "ego.owner=$(cat owner)" \
      -p "127.0.0.1:${SSH_PORT:-}:22" "$base-ssh" > cid
    cid=$(cat cid)
    chmod 644 key.pub
    docker cp key.pub "$cid:/home/tester/.ssh/authorized_keys"
    ssh-keygen -q -t ed25519 -N '' -f host
    docker cp host "$cid:/etc/ssh/ssh_host_ed25519_key"
    docker start "$cid"
    docker port "$cid" 22/tcp | sed -n 's/^127\.0\.0\.1://p' > port
    [[ $(cat port) =~ ^[0-9]+$ ]]
    printf '[127.0.0.1]:%s %s\n' "$(cat port)" "$(cat host.pub)" > known_hosts
    printf 'Host ego-device\n  HostName 127.0.0.1\n  Port %s\n  User tester\n  IdentityFile "%s/key"\n  UserKnownHostsFile "%s/known_hosts"\n  IdentitiesOnly yes\n  StrictHostKeyChecking yes\n' "$(cat port)" "$PWD" "$PWD" >config
    echo "$PWD/config" ;;
  ssh)
    verify
    shift
    exec ssh -F "$root/active/config" ego-device "$@" ;;
  stop)
    verify
    docker rm -fv "$cid"
    rm -f active/key active/host
    mv -T active "closed-$(cat active/owner)" ;;
  *) echo 'build | start | ssh [command] | stop'; exit 2 ;;
esac

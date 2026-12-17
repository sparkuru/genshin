#!/bin/bash
# Run via Tart Guest Agent as root in a fresh, isolated Sonoma base clone.
set -eu
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
if [[ $EUID != 0 || $(uname -m) != arm64 || $(sysctl -n hw.model) != VirtualMac* ||
      $(sw_vers -productVersion) != 14.* || ${1:-} != ego-mac01 ]]; then
    echo 'Expected a disposable Apple Silicon Sonoma VM' >&2
    exit 1
fi
home=/Users/tester
policy=/etc/ssh/sshd_config.d/000-ego-lab.conf
hostkey=/etc/ssh/ego_lab_ed25519
[[ ! -e $hostkey && ! -L $hostkey && ! -e $hostkey.pub && ! -L $hostkey.pub ]]
if id tester >/dev/null 2>&1 || [[ -e $home || -L $home || -e $policy || -L $policy ]]; then
    echo 'Expected a fresh guest' >&2
    exit 1
fi
IFS= read -r key
[[ $key =~ ^ssh-ed25519\ [A-Za-z0-9+/]{68}\ macos-aarch64$ ]]
printf '%s\n' "$key" | ssh-keygen -lf - >/dev/null
for name in ComputerName HostName LocalHostName; do
    scutil --set "$name" "$1"
done
sysadminctl -addUser tester -fullName 'Ego Lab' -password "$(openssl rand -hex 32)" -shell /bin/zsh
id tester
[[ " $(id -Gn tester) " != *' admin '* ]]
dseditgroup -o edit -a tester -t user com.apple.access_ssh
install -d -m 700 -o tester -g staff "$home" "$home/.ssh" "$home/repo"
printf '%s\n' "$key" >"$home/.ssh/authorized_keys"
printf 'RemoteDemo Mac\n' >"$home/repo/README.md"
chown tester:staff "$home/.ssh/authorized_keys" "$home/repo/README.md"
ssh-keygen -q -t ed25519 -N '' -f "$hostkey"
printf '%s\n' "HostKey $hostkey" 'AllowUsers tester' 'AuthenticationMethods publickey' >"$policy"
/usr/sbin/sshd -t
[[ $(/usr/sbin/sshd -T | grep '^hostkey ') == "hostkey $hostkey" ]]
/usr/sbin/sshd -T | grep -qx 'authenticationmethods publickey'
/usr/sbin/sshd -T | grep -qx 'allowusers tester'
cat "$hostkey.pub"

#!/bin/bash
set -euo pipefail
umask 077
[[ $(uname -sm) == 'Darwin arm64' && $(sw_vers -productVersion) == 14.* ]]
root=${EGO_HOME:-$HOME/.local/share/ego}/macos-14-x86_64-qemu
[[ $root == /* && $root != *,* ]]
mkdir -p "$root/utmvol"
cd "$root"
[[ $(stat -f '%u:%Lp' .) == "$(id -u):700" ]]
app=$PWD/utmvol/UTM.app
fetch() {
  if [[ ! -f $1 ]]; then
    curl -fL --retry 3 -o "$1.part" "$2"
    printf '%s  %s\n' "$3" "$1.part" | shasum -a 256 -c -
    mv "$1.part" "$1"
  fi
  printf '%s  %s\n' "$3" "$1" | shasum -a 256 -c -
}
case ${1:-} in
  fetch)
    fetch UTM.dmg https://github.com/utmapp/UTM/releases/download/v4.7.5/UTM.dmg a8435c93cfb5f8bbfeea4b134cfad1ac66b67632b75e438c63b1a8ae043bef0e
    fetch macrecovery.py https://raw.githubusercontent.com/acidanthera/OpenCorePkg/81e12068234515f2baf2fb2bc338358dc2de1fcc/Utilities/macrecovery/macrecovery.py 3023a9b4ca79a5255d93c00f25ab5df37e6f938b729b797d9ecea56184b17aff
    if [[ ! -f com.apple.recovery.boot/BaseSystem.dmg ]]; then
      python3 macrecovery.py -b Mac-827FAC58A8FDFA22 -m 00000000000000000 download
    fi ;;
  mount)
    echo 'a8435c93cfb5f8bbfeea4b134cfad1ac66b67632b75e438c63b1a8ae043bef0e  UTM.dmg' | shasum -a 256 -c -
    hdiutil attach -readonly -nobrowse -mountpoint "$PWD/utmvol" UTM.dmg
    codesign --verify --deep --strict "$app"
    exit ;;
  detach) hdiutil detach "$PWD/utmvol"; exit ;;
  start) ;;
  *) echo 'fetch | mount | start | detach'; exit 2 ;;
esac
echo '591f07a9a4a58d855a2e53b86a5f5da854a250000a66a9382adaf106c20f839b  com.apple.recovery.boot/BaseSystem.dmg' | shasum -a 256 -c -
if [[ $1 == fetch ]]; then exit; fi
shasum -a 256 -c verbose.sha256
codesign --verify --deep --strict "$app"
frameworks=$app/Contents/Frameworks
fw=$app/Contents/Resources/qemu
[[ ! -e intel.pid && ! -L intel.pid ]]
session=$(mktemp -d boot.XXXXXXXX)
echo "Session: $PWD/$session"
cd "$session"
cat >runner.c <<'C'
extern void qemu_init(int argc, char **argv);
extern int qemu_main_loop(void);
extern void qemu_cleanup(int);
int main(int argc, char **argv) {
    qemu_init(argc, argv);
    int status = qemu_main_loop();
    qemu_cleanup(status);
    return status;
}
C
clang -arch arm64 -F"$frameworks" -framework qemu-x86_64-softmmu \
  -Wl,-rpath,"$frameworks" runner.c -o qemu-system-x86_64
cp "$fw/edk2-i386-vars.fd" vars.fd
hdiutil convert ../com.apple.recovery.boot/BaseSystem.dmg -format UDRW -o recovery.dmg
set --
if [[ -n ${DISPLAY_ID:-} ]]; then set -- -vnc "127.0.0.1:$DISPLAY_ID"; fi
if [[ -n ${INPUT:-} ]]; then
  [[ $INPUT == /* && -d $INPUT ]]
  hdiutil create -srcfolder "$INPUT" -fs HFS+ -volname EGO -format UDRW payload.dmg
  set -- "$@" -drive if=none,id=payload,format=raw,readonly=on,file=payload.dmg -device usb-storage,drive=payload
fi
exec ./qemu-system-x86_64 -L "$fw" -nodefaults -no-user-config -machine q35,accel=tcg \
  -cpu max,vendor=GenuineIntel,family=6,model=60,stepping=3,-la57,-x2apic,-monitor \
  -smp 1 -m 4096 -no-reboot -display none -nic none -serial file:serial.log \
  -device VGA -device qemu-xhci -device usb-kbd -device usb-tablet \
  -drive if=pflash,unit=0,format=raw,readonly=on,file="$fw/edk2-x86_64-code.fd" \
  -drive if=pflash,unit=1,format=qcow2,file=vars.fd \
  -drive if=none,id=loader,format=qcow2,snapshot=on,file=../verbose.qcow2 \
  -device ide-hd,drive=loader,bus=ide.0,bootindex=1 \
  -drive if=none,id=macrec,format=raw,snapshot=on,file=recovery.dmg \
  -device ide-hd,drive=macrec,bus=ide.1 \
  "$@" -monitor unix:monitor.sock,server=on,wait=off -pidfile ../intel.pid

#!/usr/bin/env bash
# Build the verbose OpenCore copy on Linux or macOS.
set -euo pipefail
umask 077
mkdir -p "${1:?output directory required}"
cd "$1"
[[ ! -e verbose.qcow2 ]]
tmp=$(mktemp -d build.XXXXXXXX)
cd "$tmp"
curl -fL --retry 2 -o OpenCore.qcow2 https://raw.githubusercontent.com/kholia/OSX-KVM/4c378a4b5e0b219783683012bec680325eb40719/OpenCore/OpenCore.qcow2
echo '6ed36c0c2a4206ccc695f6b1a734a1cc6f94d288b0517c705d351c63cb92a6f3  OpenCore.qcow2' | shasum -a 256 -c -
qemu-img convert -O raw OpenCore.qcow2 disk.raw
mcopy -i disk.raw@@1048576 ::EFI/OC/config.plist .
python3 - <<'PY'
from pathlib import Path
import plistlib
p = Path('config.plist')
raw = p.read_bytes()
assert raw.count(b'<string>keepsyms=1</string>') == 1
raw = raw.replace(b'<string>keepsyms=1</string>', b'<string>-v keepsyms=1</string>')
assert any(v.get('boot-args') == '-v keepsyms=1' for v in plistlib.loads(raw)['NVRAM']['Add'].values())
p.write_bytes(raw)
PY
mcopy -o -i disk.raw@@1048576 config.plist ::EFI/OC/config.plist
mcopy -i disk.raw@@1048576 ::EFI/OC/config.plist check.plist
cmp config.plist check.plist
qemu-img convert -f raw -O qcow2 disk.raw verbose.qcow2
qemu-img check verbose.qcow2
mv verbose.qcow2 ..
cd ..
shasum -a 256 verbose.qcow2 > verbose.sha256

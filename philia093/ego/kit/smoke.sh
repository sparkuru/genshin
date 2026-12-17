#!/bin/sh
set -eu
mkdir repo plain
printf '%s\n' RemoteDemo > repo/README.md
cp repo/README.md plain/copy
cmp repo/README.md plain/copy
grep -Fx RemoteDemo plain/copy

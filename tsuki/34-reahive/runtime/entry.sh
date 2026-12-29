#!/bin/sh
set -eu
cd /opt/reahive
case "$1" in
  guide) exec cat "guide/$2" ;;
  run) shift ;;
  *) exit 64 ;;
esac
umask 077
mkdir /tmp/inputs
tar --ignore-zeros -xf - -C /tmp/inputs
exec node /opt/reahive/upstream/scripts/rea.mjs "$@"

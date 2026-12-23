#!/usr/bin/env bash
# Builds the ISO in the container, after build-packages.sh:
#
#   build-tools/env.sh build-tools/build-iso.sh          the ISO
#   build-tools/env.sh build-tools/build-iso.sh clean    any target of iso/Makefile
#
# Result: ~/.cache/luxos-build/iso/luxos/24.04/amd64/luxos_24.04_amd64.iso
# To install newer packages into it, run the "clean" target first. That keeps the
# Ubuntu base system, which only "distclean" removes.
set -euo pipefail
cd /src/iso
exec python3 /src/build-tools/nosync.py make "$@"

#!/usr/bin/env bash
# Runs a command in an Ubuntu 24.04 build container, without root or Docker.
#
#   build-tools/env.sh                 a shell
#   build-tools/env.sh make -C iso     a command, run from the top of this repo
#
# Uses unprivileged user namespaces: "root" inside is you outside, so nothing in
# there can change the host beyond this repo and the build folder. Needs
# util-linux 2.38+, newuidmap and an entry for you in /etc/subuid and /etc/subgid.
#
#   LUXOS_BUILD_DIR   where the container and results go
#                     (default ~/.cache/luxos-build; needs about 50 GB)
#   LUXOS_ORACLE_SRC  a checkout of Oracle to package, seen read-only as /oracle
#   LUXOS_CRANE_SRC   a folder with checkouts of CraneTUI, Crane-Desktop and Crane, seen
#                     read-only as /crane (both default to the folder this repo is in)
#   LUXOS_CRANETUI_SRC, LUXOS_CRANE_DESKTOP_SRC, LUXOS_CRANE_SERVER_SRC
#                     one of those checkouts somewhere else, or under another name
#
# This computer's own paths can go in build-tools/local.env, which git ignores.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -f "$REPO/build-tools/local.env" ]; then . "$REPO/build-tools/local.env"; fi
BUILD="${LUXOS_BUILD_DIR:-$HOME/.cache/luxos-build}"
ORACLE="${LUXOS_ORACLE_SRC:-$REPO/../Oracle}"
CRANE="${LUXOS_CRANE_SRC:-$REPO/..}"
ROOT="$BUILD/root"
BASE_URL=https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release
BASE=ubuntu-base-24.04.5-base-amd64.tar.gz
BASE_SHA256=e77b6f10c2590cef872b33ee9f635a0e3fd1f57fb074c0e52b5c7f56147a0c86

NS=(unshare --user --map-auto --map-root-user --mount --pid --fork --kill-child)

if [ ! -e "$ROOT/.ready" ]; then
  mkdir -p "$BUILD/dl" "$ROOT"
  [ -f "$BUILD/dl/$BASE" ] || curl -fL "$BASE_URL/$BASE" -o "$BUILD/dl/$BASE"
  echo "$BASE_SHA256  $BUILD/dl/$BASE" | sha256sum -c --quiet
  "${NS[@]}" tar -C "$ROOT" --numeric-owner -xpzf "$BUILD/dl/$BASE"
  touch "$ROOT/.ready"
fi
mkdir -p "$BUILD/out" "$BUILD/iso"

export LUXOS_ROOT="$ROOT" LUXOS_REPO="$REPO" LUXOS_BUILD="$BUILD" LUXOS_ORACLE="$ORACLE"
export LUXOS_CRANE_CraneTUI="${LUXOS_CRANETUI_SRC:-$CRANE/CraneTUI}" \
       LUXOS_CRANE_Crane_Desktop="${LUXOS_CRANE_DESKTOP_SRC:-$CRANE/Crane-Desktop}" \
       LUXOS_CRANE_Crane="${LUXOS_CRANE_SERVER_SRC:-$CRANE/Crane}"
for name in CraneTUI Crane_Desktop Crane; do
  where="LUXOS_CRANE_$name"
  [ -d "${!where}/.git" ] || echo "Note: no ${name/_/-} checkout at ${!where}; its packages won't build." >&2
done
if [ $# -eq 0 ]; then set -- bash; fi

exec "${NS[@]}" bash -euc '
  R="$LUXOS_ROOT"
  mount --bind "$R" "$R"
  mount -t proc proc "$R/proc"
  mount --rbind /sys "$R/sys"
  mount --rbind /dev "$R/dev"
  mount --make-rslave "$R/sys"; mount --make-rslave "$R/dev"
  mount -t tmpfs run "$R/run"
  mkdir -p "$R/src" "$R/out" "$R/oracle"
  mount --bind "$LUXOS_REPO" "$R/src"
  mount --bind "$LUXOS_BUILD/out" "$R/out"
  # The ISO is assembled outside the source tree: it is large, and its files
  # belong to users that only exist in here.
  mkdir -p "$R/src/iso/build"
  mount --bind "$LUXOS_BUILD/iso" "$R/src/iso/build"
  if [ -d "$LUXOS_ORACLE" ]; then
    mount --bind "$LUXOS_ORACLE" "$R/oracle"
    mount -o remount,bind,ro "$R/oracle"
  fi
  for name in CraneTUI Crane-Desktop Crane; do
    where="LUXOS_CRANE_${name/-/_}"; from="${!where}"
    if [ -d "$from" ]; then
      mkdir -p "$R/crane/$name"
      mount --bind "$from" "$R/crane/$name"
      mount -o remount,bind,ro "$R/crane/$name"
    fi
  done
  cp -L /etc/resolv.conf "$R/etc/resolv.conf"
  exec env -i HOME=/root USER=root LANG=C.UTF-8 TERM="${TERM:-dumb}" LUXOS_ROOTLESS=1 \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    chroot "$R" bash -c '\''cd /src && exec "$@"'\'' - "$@"
' - "$@"

#!/usr/bin/env bash
# Checks that an ISO holds the packages build-packages.sh made, at the versions it made: the release
# check's "are the packages the same". Reads the ISO without mounting it (bsdtar).
#
#   build-tools/check-iso.sh [ISO]     default: the ISO build-iso.sh made
#
# For each of LuxOS's own packages (out/repo): the version installed in the live system
# (filesystem.manifest) or kept in the ISO's pool for the installer. Fails if any differs.
set -euo pipefail
BUILD="${LUXOS_BUILD:-$HOME/.cache/luxos-build}"
ISO="${1:-$BUILD/iso/luxos/24.04/amd64/luxos_24.04_amd64.iso}"
REPO="$BUILD/out/repo"
[ -f "$ISO" ] || { echo "No ISO at $ISO" >&2; exit 1; }
command -v bsdtar >/dev/null || { echo "Needs bsdtar (libarchive-tools)" >&2; exit 1; }

manifest=$(bsdtar -tf "$ISO" | grep -m1 '/filesystem.manifest$')
installed=$(bsdtar -xOf "$ISO" "$manifest")
# The pool: drivers and what the installer adds, as file names NAME_VERSION_ARCH.deb.
pool=$(bsdtar -tf "$ISO" | grep '^pool/.*\.deb$' | sed 's#.*/##; s/\.deb$//' | awk -F_ '{print $1, $2}' | sed 's/%3a/:/g')

bad=0 missing=()
printf '%-26s %-28s %s\n' PACKAGE BUILT "ON THE ISO"
while read -r name version; do
    case "$name" in *-dev|*-dbgsym) continue ;; esac
    on=$(awk -v n="$name" '$1 == n {print $2; exit}' <<< "$installed")
    where=installed
    if [ -z "$on" ]; then on=$(awk -v n="$name" '$1 == n {print $2; exit}' <<< "$pool"); where=pool; fi
    if [ -z "$on" ]; then missing+=("$name"); continue; fi
    if [ "$on" = "$version" ]; then mark=ok; else mark="DIFFERENT"; bad=1; fi
    printf '%-26s %-28s %-28s %s\n' "$name" "$version" "$on ($where)" "$mark"
done < <(awk '/^Package:/{n=$2} /^Version:/{print n, $2}' "$REPO/Packages" | sort -u)

if [ ${#missing[@]} -gt 0 ]; then
    echo
    echo "Built, but not on the ISO (fine for packages only offered later, such as in Extras):"
    printf '  %s\n' "${missing[@]}"
fi
echo
if [ $bad = 0 ]; then echo "The ISO has every package at the version built."; else echo "Some versions differ: rebuild the ISO." >&2; fi
exit $bad

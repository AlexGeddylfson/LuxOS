#!/usr/bin/env bash
# Lets a chroot install the packages LuxOS builds itself, for as long as it is
# being set up:  local-repo.sh add|remove [chroot directory] [repository]

set -e -x

CHROOT="$(realpath "$2")"
SOURCE=/etc/apt/sources.list.d/luxos-local.sources
PIN=/etc/apt/preferences.d/luxos-local
# If the build is interrupted it starts over, so there's no need to wait for
# every file to reach the disk.
FAST=/etc/dpkg/dpkg.cfg.d/luxos-local

case "$1" in
add)
    if [ ! -s "$3/Packages" ]
    then
        echo "No packages in $3. Run build-tools/build-packages.sh first."
        exit 1
    fi
    sudo rm -rf "$CHROOT/iso/local"
    sudo mkdir -p "$CHROOT/iso/local"
    sudo cp "$3"/* "$CHROOT/iso/local/"
    sudo chmod -R a+rX "$CHROOT/iso"
    printf 'Types: deb\nURIs: file:/iso/local\nSuites: ./\nTrusted: yes\n' | sudo tee "$CHROOT$SOURCE"
    # Above the 1001 that Pop's repository gets.
    printf 'Package: *\nPin: release o=LuxOS\nPin-Priority: 1002\n' | sudo tee "$CHROOT$PIN"
    echo force-unsafe-io | sudo tee "$CHROOT$FAST"
    # Only this source: the others are updated when the build asks for it.
    sudo chroot "$CHROOT" /usr/bin/apt-get update \
        -o Dir::Etc::sourcelist="$SOURCE" -o Dir::Etc::sourceparts=/dev/null -o APT::Get::List-Cleanup=0
    ;;
remove)
    sudo rm -rf "$CHROOT/iso/local" "$CHROOT$SOURCE" "$CHROOT$PIN" "$CHROOT$FAST"
    sudo sh -c "rm -f '$CHROOT'/var/lib/apt/lists/*_iso_local_*"
    ;;
esac

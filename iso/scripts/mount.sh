#!/bin/bash -e

set -e -x

if [ -z "$1" ]
then
    echo "$0 [chroot directory]"
    exit 1
fi
CHROOT="$(realpath "$1")"

if [ -d "$CHROOT" ]
then
    if [ -n "$LUXOS_ROOTLESS" ]
    then
        # In a user namespace, these can only be passed on whole
        sudo mount --rbind /dev "$CHROOT/dev"
        sudo mount --make-rslave "$CHROOT/dev"
        sudo mount --rbind /sys "$CHROOT/sys"
        sudo mount --make-rslave "$CHROOT/sys"
    else
        sudo mount --bind /dev "$CHROOT/dev"
        sudo mount -t sysfs sys "$CHROOT/sys" -o nosuid,nodev,noexec,ro
    fi
    sudo mount -t tmpfs run "$CHROOT/run" -o mode=0755,nosuid,nodev
    sudo mount -t proc proc "$CHROOT/proc" -o nosuid,nodev,noexec
fi

#!/usr/bin/env bash
# Prepares the build container, once:  build-tools/env.sh build-tools/setup.sh
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
echo force-unsafe-io > /etc/dpkg/dpkg.cfg.d/unsafe-io   # it can be made again
apt-get update -q
apt-get install -y -q --no-install-recommends \
  build-essential devscripts debhelper dh-python fakeroot sudo git curl ca-certificates gnupg dirmngr \
  apt-utils debootstrap germinate isolinux syslinux-common mtools dosfstools squashfs-tools xorriso zsync \
  rsync cpio file unzip zstd desktop-file-utils \
  grub-common grub2-common grub-pc-bin grub-efi-amd64-bin grub-efi-amd64-signed shim-signed \
  python3-all python3-pip python3-tk python3-wheel python3-setuptools python3-dbus python3-evdev python3-gi python3-distro python3-systemd \
  pyflakes3 xbacklight gir1.2-gtk-3.0 gir1.2-notify-0.7 \
  cmake ninja-build meson sassc valac gettext libglib2.0-dev-bin libglib2.0-dev libgtk-3-dev libgranite-dev libgee-0.8-dev \
  libjson-glib-dev libpwquality-dev libxml2-dev libxml2-utils libgnomekbd-dev libei-dev golang-go libxkbcommon-dev scdoc \
  dotnet-sdk-10.0 intltool libnss3-tools python3-cairo fonts-b612 fonts-jetbrains-mono fontconfig \
  qt6-base-dev qt6-declarative-dev qt6-tools-dev libpoppler-qt6-dev libqpdf-dev qpdf fonts-noto-core \
  qml6-module-qtquick qml6-module-qtquick-controls qml6-module-qtquick-layouts qml6-module-qtquick-window qml6-module-qtquick-dialogs \
  qml6-module-qtquick-templates qml6-module-qtqml-workerscript libgl-dev \
  libparted-dev libdbus-1-dev clang libclang-dev pkg-config rustup dotnet-sdk-10.0 libicu74 python3-seccomp \
  libwayland-dev wayland-protocols libpixman-1-dev libdrm-dev libgbm-dev libjansson-dev libgnutls28-dev nettle-dev libgmp-dev \
  libturbojpeg0-dev zlib1g-dev libpam0g-dev

# The key Pop!_OS signs its packages with.
POP=63C46DF0140D738961429F4E204DD8AEC33A7AFF
gpg --batch --list-keys "$POP" >/dev/null 2>&1 ||
  curl -fsSL "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x$POP" | gpg --batch --import
gpg --batch --list-keys "$POP"

# The ISO's own package pool has to be signed. "root" is what iso/Makefile
# looks for in here. Make a real key before giving ISOs to anyone else.
gpg --batch --list-secret-keys root >/dev/null 2>&1 ||
  gpg --batch --passphrase '' --quick-generate-key 'root (LuxOS local build)' rsa4096 sign never

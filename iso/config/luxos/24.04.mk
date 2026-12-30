DISTRO_NAME=LuxOS
# What people see (the USB stick's name, the disc's info); DISTRO_VERSION stays Ubuntu's, for the build
LUXOS_RELEASE=27

ifeq ($(NVIDIA),1)
DISTRO_VOLUME_LABEL=$(DISTRO_NAME) $(LUXOS_RELEASE) $(DISTRO_ARCH) NVIDIA
else
DISTRO_VOLUME_LABEL=$(DISTRO_NAME) $(LUXOS_RELEASE) $(DISTRO_ARCH)
endif

# Show splash screen
DISTRO_PARAMS+=quiet splash
ifeq ($(DISTRO_ARCH),arm64)
	# ARM systems do not default to using the graphical console
	DISTRO_PARAMS+=console=tty0
endif

GNOME_INITIAL_SETUP_STAMP=21.04

# DEB822 format system repositories
DEB822:=1

# Proprietary packages (NVIDIA drivers, etc.)
APPS_URI:=http://apt.pop-os.org/proprietary
APPS_KEY=/etc/apt/trusted.gpg.d/pop-keyring-2017-archive.gpg

# Repositories to be present in installed system
RELEASE_URI:=http://apt.pop-os.org/release
RELEASE_KEY=/etc/apt/trusted.gpg.d/pop-keyring-2017-archive.gpg

# Use proposed repositories instead, if requested
ifeq ($(PROPOSED),1)
RELEASE_URI:=http://apt.pop-os.org/staging/master
endif

# Packages to install
# Those named luxos-*, and oracle, are built by build-tools/build-packages.sh,
# as is what's in apps/. What apps/prebuilt lists is its makers' own packages.
# The rest are Pop!_OS packages from apt.pop-os.org.
DISTRO_PKGS=\
	systemd \
	cosmic-term \
	linux-system76 \
	pop-desktop \
	luxos-settings \
	luxos-looks \
	luxos-welcome \
	luxos-remote \
	luxos-icons \
	luxos-plymouth-theme \
	luxos-mcp \
	oracle

# luxos-driver (System76's driver, renamed) is not here: distinst installs it from the pool on
# System76 computers only. Elsewhere its firmware daemon and HiDPI daemon fail at each start.

# Pop recommends these. The "-" keeps them out.
DISTRO_PKGS+=\
	libreoffice-common- \
	libreoffice-core-

# Packages to install after (to avoid dependency issues)
POST_DISTRO_PKGS=system76-io-dkms
ifeq ($(DISTRO_ARCH),amd64)
POST_DISTRO_PKGS+=\
	system76-acpi-dkms \
	system76-dkms
endif

# DKMS packages on Pop try to build with gcc-12, and it needs to be installed
POST_DISTRO_PKGS+=gcc-14

# AI and games
POST_DISTRO_PKGS+=\
	crane-desktop \
	crane-server \
	luxos-crane \
	luxos-extras \
	luxos-safety \
	crane-tui
ifeq ($(DISTRO_ARCH),amd64)
POST_DISTRO_PKGS+=\
	dotool \
	gamemode \
	google-chrome-stable \
	goverlay \
	mangohud \
	ollama \
	steam-installer
endif

# Making software
POST_DISTRO_PKGS+=\
	btop \
	exfatprogs \
	nvtop \
	smartmontools \
	fzf \
	jq \
	ripgrep \
	tmux \
	zoxide
ifeq ($(DISTRO_ARCH),amd64)
POST_DISTRO_PKGS+=\
	gh
endif

# Pictures, video, notes, and other computers
POST_DISTRO_PKGS+=\
	mpv \
	transmission-gtk \
	pinta
ifeq ($(DISTRO_ARCH),amd64)
POST_DISTRO_PKGS+=\
	luxos-webapps \
	signed
endif

# rsync is needed by distinst for syncing the recovery partition
POST_DISTRO_PKGS+=rsync

# systemd-boot broken out from systemd package for 24.04
POST_DISTRO_PKGS+=systemd-boot

ifeq ($(NVIDIA),1)
DISTRO_PARAMS+=modules_load=nvidia
DISTRO_PARAMS+=nvidia-drm.modeset=1
POST_DISTRO_PKGS+=nvidia-driver-595
ifeq ($(DISTRO_ARCH),amd64)
POST_DISTRO_PKGS+=amd-ppt-bin
endif
endif

# Staging branches to use when building ISO
STAGING_BRANCHES=

# Packages to have in live instance
LIVE_PKGS=\
	casper \
	cosmic-initial-setup-casper \
	distinst \
	expect \
	gparted \
	luxos-installer \
	luxos-installer-casper

# Packages to remove from installed system (usually installed as Recommends)
RM_PKGS=\
	ibus-mozc \
	imagemagick-6.q16 \
	irqbalance \
	mozc-utils-gui \
	luxos-installer-session \
	snapd \
	thunderbird \
	ubuntu-advantage-tools \
	ubuntu-minimal \
	ubuntu-session \
	ubuntu-wallpapers \
	xul-ext-ubufox \
	yaru-theme-gnome-shell

# Packages not installed, but that may need to be discovered by the installer
MAIN_POOL=\
	at \
	dfu-programmer \
	efibootmgr \
	ethtool \
	grub-efi-$(DISTRO_ARCH) \
	grub-efi-$(DISTRO_ARCH)-bin \
	grub-efi-$(DISTRO_ARCH)-signed \
	hdparm \
	kernelstub \
	libfl2 \
	lm-sensors \
	pm-utils \
	pop-hp-vendor \
	pop-hp-vendor-dkms \
	pop-hp-wallpapers \
	postfix \
	powermgmt-base \
	python3-debian \
	python3-distro \
	python3-evdev \
	python3-systemd \
	luxos-driver \
	ncurses-term \
	openssh-server \
	openssh-sftp-server \
	luxos-parental \
	system76-firmware-daemon \
	system76-wallpapers \
	xbacklight
MAIN_POOL+=\
	firmware-manager \
	firmware-manager-notify \
	firmware-manager-shared \
	gir1.2-notify-0.7 \
	gnome-shell-extension-system76-power \
	hidpi-daemon \
	python3-pydbus \
	python3-xlib \
	system76-power
ifeq ($(DISTRO_ARCH),amd64)
MAIN_POOL+=\
	grub-gfxpayload-lists \
	grub-pc \
	grub-pc-bin \
	libx86-1 \
	system76-oled \
	vbetool
endif

ifeq ($(NVIDIA),1)
MAIN_POOL+=\
	luxos-driver-nvidia
endif

# Additional pool packages from the restricted set of packages
ifeq ($(DISTRO_ARCH),amd64)
RESTRICTED_POOL=\
	amd64-microcode \
	intel-microcode \
	iucode-tool
else
RESTRICTED_POOL=
endif

# Extra packages to install in the pool for use by iso creation
POOL_PKGS=\
	grub-efi-$(DISTRO_ARCH)-bin \
	grub-efi-$(DISTRO_ARCH)-signed \
	shim-signed

ifeq ($(HP),1)
DISTRO_VOLUME_LABEL=$(DISTRO_NAME) $(LUXOS_RELEASE) $(DISTRO_ARCH) HP
POST_DISTRO_PKGS+=\
	pop-hp-vendor \
	pop-hp-vendor-dkms \
	pop-hp-wallpapers
RM_PKGS+=\
	pop-wallpapers
LIVE_PKGS+=\
	dbus-x11
endif

DISTRO_NAME=LuxOS

ifeq ($(NVIDIA),1)
DISTRO_VOLUME_LABEL=$(DISTRO_NAME) $(DISTRO_VERSION) $(DISTRO_ARCH) NVIDIA
else
DISTRO_VOLUME_LABEL=$(DISTRO_NAME) $(DISTRO_VERSION) $(DISTRO_ARCH)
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
# Note: these are real Pop!_OS package names from apt.pop-os.org
# The rebranding is visual (themes, boot splash) - packages remain pop/system76
DISTRO_PKGS=\
	systemd \
	cosmic-term \
	linux-system76 \
	pop-desktop \
	luxos-mcp # LuxOS MCP server (local .deb - must be present in the ISO package pool)

# Packages to install after (to avoid dependency issues)
POST_DISTRO_PKGS=system76-io-dkms
ifeq ($(DISTRO_ARCH),amd64)
POST_DISTRO_PKGS+=\
	system76-acpi-dkms \
	system76-dkms
endif

# DKMS packages on Pop try to build with gcc-12, and it needs to be installed
POST_DISTRO_PKGS+=gcc-14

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
	pop-installer \
	pop-installer-casper

# Packages to remove from installed system (usually installed as Recommends)
RM_PKGS=\
	ibus-mozc \
	imagemagick-6.q16 \
	irqbalance \
	mozc-utils-gui \
	pop-installer-session \
	snapd \
	ubuntu-advantage-tools \
	ubuntu-minimal \
	ubuntu-session \
	ubuntu-wallpapers \
	unattended-upgrades \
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
	system76-driver \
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
	system76-driver-nvidia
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
DISTRO_VOLUME_LABEL=$(DISTRO_NAME) $(DISTRO_VERSION) $(DISTRO_ARCH) HP
POST_DISTRO_PKGS+=\
	pop-hp-vendor \
	pop-hp-vendor-dkms \
	pop-hp-wallpapers
RM_PKGS+=\
	pop-wallpapers
LIVE_PKGS+=\
	dbus-x11
endif

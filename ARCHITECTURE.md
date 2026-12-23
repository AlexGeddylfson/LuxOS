# LuxOS Architecture

## Overview

LuxOS is a Linux distribution derived from Pop!\_OS / Ubuntu, with a complete rebranding of the ISO build pipeline, installer, boot themes, and desktop theming. This document describes the architecture and data flow of each component.

---

## 1. ISO Build System (`iso/`)

The ISO build system is responsible for assembling the final live/install image.

### Key Files
- **`Makefile`** — Entry point. Orchestrates base image extraction, package installation, overlay mounting, and ISO finalization.
- **`config/luxos/`** — Default packages and repository sources.
- **`data/grub/`**, **`data/isolinux/`** — Boot configuration for the live environment.
- **`scripts/local-repo.sh`** — Offers the packages built from this repository to the image while it's being made.

### Build Flow
```
debootstrap → chroot (Pop!_OS + LuxOS packages) → live (+ installer) → squashfs → ISO image
                                               ↘ pool (packages the installer may need)
```

### Customization
The default packages are in `config/luxos/24.04.mk`, the name and version in `../luxos-settings/files/`, and the live boot menu in `data/grub/`.

---

## 2. Installer (`distinst/` + `installer/`)

The installer has two parts.

### distinst (Backend)
- Written in Rust. Handles low-level operations: disk detection, partitioning, formatting, package selection, and writing the OS to disk.
- Provides a D-Bus API for the frontend to call.
- Key source: `distinst/src/`

### installer (Frontend)
- GTK 3 application in Vala. Provides the graphical installation wizard.
- Connects to distinst over D-Bus to execute installation steps.
- Key source: `installer/src/`

### Installation Flow
```
User launches installer → GTK UI starts → D-Bus connection to distinst → 
Disk selection → Partitioning → Package selection → Writing → Reboot
```

---

## 3. Boot Themes

### GRUB Theme (`grub-theme/`)
Controls the appearance of the boot menu. Includes background images, fonts, colors, and layout definitions.

### Plymouth Theme (`plymouth-theme/`)
Controls the boot splash screen animation shown during kernel and initramfs loading. Uses .script and .theme files with image assets.

Both themes were rebranded from "Pop!\_OS" to "LuxOS" with updated text labels, logos, and color schemes.

---

## 4. Desktop Theme (`gtk-theme/`)

The GTK theme provides the desktop visual identity: window chrome, button styles, colors, and icon themes. Built as a variant of the upstream Pop theme with LuxOS branding applied.

---

## 5. Hardware Driver Package (`luxos-driver/`)

A Python-based hardware driver package (renamed from `system76-driver`). Provides:
- Hardware detection and model identification
- Driver installation for supported devices
- System restore functionality

---

## Rebranding Strategy

All references to "Pop!\_OS", "system76", and "Pop" were replaced with "LuxOS" or "luxos" across:
- ISO build Makefiles and config
- Installer source code and Debian packaging
- GRUB and Plymouth theme files
- GTK theme metadata
- Driver package metadata and Python source

This ensures a consistent brand identity from boot to desktop.

# LuxOS

A custom Linux distribution built on the Pop!\_OS / Ubuntu foundation, rebranded and customized under the LuxOS identity.

## Project Structure

```
luxos/
├── iso/              # ISO build system (Makefile, distro config, boot config)
├── distinst/         # Installer backend (Rust)
├── installer/        # Installer frontend (GTK/Rust)
├── grub-theme/       # GRUB boot menu theme
├── plymouth-theme/   # Boot splash screen theme
├── gtk-theme/        # Desktop GTK theme (Pop / LuxOS variant)
├── luxos-driver/     # Hardware driver package (renamed from system76-driver)
└── README.md         # This file
```

## Build Instructions

### ISO Image

```bash
cd iso/
make
```

### Installer Components

```bash
cd distinst/
cargo build --release

cd installer/
cargo build --release
```

## Customization Points

| Component | What to change | Where |
|---|---|---|
| ISO metadata | Name, version, maintainer | `iso/Makefile`, `iso/distro-config/` |
| Boot config | GRUB/Plymouth settings | `iso/boot-config/` |
| Installer branding | App name, logo, distro ID | `distinst/src/`, `installer/src/` |
| GRUB theme | Background, colors, fonts | `grub-theme/` |
| Plymouth theme | Splash animation, logo | `plymouth-theme/` |
| Desktop theme | GTK CSS, icons, cursor | `gtk-theme/` |
| Driver package | Package name, hardware support | `luxos-driver/` |

## Architecture

LuxOS follows a modular approach to distribution building:

1. **ISO Build System** — Assembles the live/install image from Ubuntu base, Pop!\_OS packages, and custom overlays.
2. **Installer** — A two-part system: `distinst` (Rust backend handling partitioning, package selection, and writing) and `installer` (GTK frontend driving the UI).
3. **Branding Layer** — GRUB, Plymouth, and GTK themes provide visual identity across boot, install, and desktop.
4. **Hardware Support** — `luxos-driver` provides hardware-specific enhancements and restore functionality.

## Branding Decisions

| Asset | Name kept | Rationale |
|---|---|---|
| GTK theme (`themes/Pop`) | "Pop" | Visual asset, not a functional package identity; renaming would break `gtk_theme_name` references in the installer and user configs. ISO config: *"The rebranding is visual (themes, boot splash) - packages remain pop/system76"* |
| Icon theme ("Pop") | "Pop" | Same rationale as the GTK theme — it's a visual asset referenced by name in user configs; no icon-theme package ships in this repo to rename |
| Sound theme (`pop-sound-theme`) | "Pop" | Part of the `pop-gtk-theme` source package, which stays under its upstream name (see above) |
| Plymouth theme dir (`pop-basic/`) | "Pop" | Visual asset; the *package* is fully rebranded to `luxos-plymouth-theme` |
| GRUB theme assets | **renamed** to `themes/luxos/` | The ISO's `grub.cfg` loads `/boot/grub/themes/luxos/`, so the install path had to match; package renamed to `luxos-grub-theme` |
| Installer translations (`installer/po/`) | **kept**, domain = `io.luxos.installer` | Functional localization, already rebranded via the meson project name. Remaining "elementary" strings are translator credits / Weblate URLs in `.po` headers — attribution metadata, not LuxOS branding; no user-visible string references elementary |

## License

See individual component directories for their respective licenses. Most components inherit from their upstream Pop!\_OS / Ubuntu licensing.

## Repository

<https://git.obsrh.life/stephen/LuxOS>

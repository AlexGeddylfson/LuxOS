# LuxOS

A custom Linux distribution built on the Pop!\_OS / Ubuntu foundation, rebranded and customized under the LuxOS identity.

It's for AI on your own computer, games and everything else: the COSMIC desktop with eight looks of
its own, [Oracle](https://git.obsrh.life/stephen/Oracle) for files, and
[Crane](https://git.obsrh.life/stephen/Crane) as the assistant, with its server and Ollama on the
computer itself.

> **Status:** [Beta 1.0](https://git.obsrh.life/stephen/LuxOS/releases/tag/beta-1.0), the first release:
> the ISO is on that page. Still young: expect rough edges, and see its known issues.

| | |
| --- | --- |
| ![The login screen](docs/screenshots/login.png) | ![The looks](docs/screenshots/looks.png) |
| The login screen, in the look Mission control | Eight looks to choose from |
| ![Crane's bar](docs/screenshots/crane-bar.png) | ![The look Blueprint](docs/screenshots/blueprint.png) |
| Super+C asks Crane, from anywhere | The look Blueprint |
| ![The installer](docs/screenshots/installer.png) | ![Extras](docs/screenshots/extras.png) |
| The installer | Extras: Crane's picks, installed for you, and more to get when you want them |
| ![Your other drives](docs/screenshots/installer-drives.png) | ![Crane](docs/screenshots/crane-app.png) |
| The installer finds AI models, Steam games and ComfyUI on other drives | Crane, the AI that runs on this computer |
| ![Oracle](docs/screenshots/oracle.png) | |
| Oracle, the file manager that searches what's inside files | |

The Starship in Blueprint is made from an [illustration by FloraFallenrose](https://commons.wikimedia.org/wiki/File:Starship_Super_Heavy_V3_illustration_(2025-11-21).png),
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), and so are its two pictures here.

## Project Structure

```
build-tools/      # Build everything, without root (start here)
iso/              # ISO build system (Makefiles; package lists in config/luxos/)
luxos-settings/   # The system's name, and priorities over Pop!_OS packages
installer/        # Installer frontend (Vala, GTK 3)
distinst/         # Installer backend (Rust)
grub-theme/       # Boot menu theme
plymouth-theme/   # Boot splash
gtk-theme/        # Pop GTK theme
luxos-driver/     # Hardware driver package (renamed from system76-driver)
luxos-mcp/        # Lets AI agents manage the system (MCP), and gaming mode
apps/             # Packages of the included apps, and the looks
```

## Build Instructions

Any Linux with unprivileged user namespaces will do. Everything happens in an
Ubuntu 24.04 container in `~/.cache/luxos-build`, which needs about 50 GB.

```bash
build-tools/env.sh build-tools/setup.sh            # once: compilers and tools
build-tools/env.sh build-tools/build-packages.sh   # LuxOS's packages and apps
build-tools/env.sh build-tools/build-iso.sh NVIDIA=1   # the ISO; without NVIDIA=1 for others
```

[Oracle](https://git.obsrh.life/stephen/Oracle),
[CraneTUI](https://git.obsrh.life/stephen/CraneTUI),
[Crane-Desktop](https://git.obsrh.life/stephen/Crane-Desktop) and
[Crane](https://git.obsrh.life/stephen/Crane) are expected next to
this folder; otherwise set `LUXOS_ORACLE_SRC` and `LUXOS_CRANE_SRC`, or one checkout at a time with
`LUXOS_CRANETUI_SRC`, `LUXOS_CRANE_DESKTOP_SRC` and `LUXOS_CRANE_SERVER_SRC`. A computer's own paths
can go in `build-tools/local.env`, which git ignores. What's committed in Crane's checkouts is what's
packaged; Oracle is packaged at the commit in `build-tools/oracle-commit`.

Computers that have LuxOS get new versions of its own packages from this Gitea, once they are uploaded:
`build-tools/publish.sh`. Raise the version in `debian/changelog` first.

To see it start in a virtual machine, on the host: `build-tools/boot-iso.py --help`.

After changing a component, rebuild it by name, then the ISO:

```bash
build-tools/env.sh build-tools/build-packages.sh installer
build-tools/env.sh build-tools/build-iso.sh clean
build-tools/env.sh build-tools/build-iso.sh
```

## Customization Points

| What | Where |
|---|---|
| Packages in the ISO, and removed from it | `iso/config/luxos/24.04.mk` |
| System name, version, links | `luxos-settings/files/` |
| Live boot menu and kernel options | `iso/data/grub/grub.cfg` |
| What opens folders | `luxos-settings/files/cosmic-mimeapps.list` |
| Dock, for everyone | `luxos-settings/files/dock-favorites` |
| What agents may do | `luxos-mcp/files/` |
| The main AI model's settings | `apps/ollama/model.conf` |
| Live session: dock, installer autostart | `installer/debian/99luxos-installer` |
| Logo, everywhere | `branding/luxos-logo.svg`, then `branding/make-pictures.sh` |
| Boot menu, splash and GTK looks | `grub-theme/`, `plymouth-theme/`, `gtk-theme/` |

## Looks

`luxos-look`, or Looks in the app list, changes the whole desktop between Mission control, Dragon, Launch,
Webcast, Starship, Mars, Blueprint and Starlink. Everything is in `apps/luxos-looks`:

| What | Where |
| --- | --- |
| Colors, bars, fonts, and the one a new person gets (`DEFAULT`) | `luxos_looks/looks.py` |
| Status cards, gauges, tiles and home screens | `luxos_looks/draw.py`, shown by `luxos-overlay` |
| Wallpapers and previews | `make-art.py` draws them |

## Included apps

| App | From | Not in the ISO |
|---|---|---|
| Ollama, with `luxos-model`, which keeps the computer awake while it runs | `apps/ollama` | models: `sudo luxos-model import FILE.gguf` |
| Steam and its 32-bit libraries | Pop!_OS | the client itself, which Steam downloads at first start |
| GameMode, MangoHud, GOverlay | Ubuntu, Pop!_OS | |
| Crane, `crane` and `crane-app` | `apps/crane-tui`, `apps/crane-desktop` | an AI model |
| The Crane server of this computer | `apps/crane-server`, on `localhost:8888`; another one can be set in `luxos-settings/files/crane.json` | |
| Crane's bar (Super+C), the corner that shows what Crane is doing while it works, and `ask` | `apps/luxos-crane` | |
| dotool, for Crane's screen control | `apps/dotool` | |
| Chrome, the default browser | Pop!_OS | |
| `gh` | Its maker's package, listed in `apps/prebuilt/deb` | |
| Pinta, Signed | `apps/pinta` (2.1, the last for GTK 3), `apps/signed` | |
| YouTube, Google Photos, Messages, Maps, X | `apps/luxos-webapps` | |
| Extras. Recommended: an AI model, Discord, Proton-GE, coding agents and terminal tools, VS Code, OBS, Kdenlive, Obsidian. Optional: ComfyUI, Blender (which Crane can work in), GPU unlock (RTX 30 cards), Flutter, Ghidra, .NET, Android tools, Docker, virtual machines and others | `apps/luxos-extras`; `extras.ini` is the list, with the addresses and hashes | all of them: they're chosen in the installer or the app Extras, and downloaded once LuxOS runs |
| Updates, snapshots (`luxos-snapshot`), the firewall | `apps/luxos-safety`: LuxOS's own updates, security updates that install themselves, a snapshot before updates with Timeshift, and ufw | |
| AI models, Steam games and ComfyUI on other drives (`luxos-drives`) | `apps/luxos-extras`, and the installer's page Extras: used where they are | |
| Pictures from Crane | `luxos-mcp/luxos_mcp/pictures.py`, only for LuxOS's own Crane: its model makes room for ComfyUI and comes back | |
| Oracle, the only file manager | its own repository | |
| SSH, and logging in by itself (`luxos-autologin`) | options on the installer's account page; `luxos-settings` | |

To update one, change the hash and address in its `sources` or `deb` and the version in
`debian/changelog`. For Crane's libraries:
`uv pip compile --generate-hashes --python-version 3.12 --python-platform linux --no-header --no-annotate ../CraneTUI/pyproject.toml -o apps/crane-tui/requirements.txt`

Steam, Discord and the NVIDIA driver may be used but not passed on freely: check
their licenses before publishing an ISO.

## Names that must stay

Much of the system is Pop!_OS packages, which find each other by name. Don't
rename `com.system76.*` (D-Bus services and COSMIC settings), `system76-*` or
`pop-*` packages that aren't built here, `pop-os-release` (Pop's repository) or
the `pop-os-*.sources` files.

## Architecture

LuxOS follows a modular approach to distribution building:

1. **ISO Build System** — Assembles the live/install image from Ubuntu base, Pop!\_OS packages, and custom overlays.
2. **Installer** — A two-part system: `distinst` (Rust backend handling partitioning, package selection, and writing) and `installer` (GTK frontend driving the UI).
3. **Branding Layer** — GRUB, Plymouth, and GTK themes provide visual identity across boot, install, and desktop.
4. **Hardware Support** — `luxos-driver` (System76's driver) is installed on System76 computers only.

More in [ARCHITECTURE.md](ARCHITECTURE.md).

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

The Blueprint wallpaper is CC BY-SA 4.0. Its Starship is by
[FloraFallenrose, on Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Starship_Super_Heavy_V3_illustration_(2025-11-21).png);
the credit in the picture and in `apps/luxos-looks/debian/copyright` has to stay.

## Repository

<https://git.obsrh.life/stephen/LuxOS>

# LuxOS

A Linux for AI on your own computer, games and everything else. It's built on Pop!\_OS and Ubuntu
24.04, with the COSMIC desktop in eight looks of its own, and an AI that runs on the computer itself:
[Crane](https://git.obsrh.life/stephen/Crane) as the assistant, with its server and the model on
your graphics card, and [Poly](https://git.obsrh.life/stephen/Polyrhythm) from your home server.

> **Status:** [Beta 2.1](https://git.obsrh.life/stephen/LuxOS/releases/tag/beta-2.1), with the ISO
> and what's new on that page. A beta: expect rough edges, and read its known issues. Already on
> LuxOS? Updates arrive by themselves from LuxOS's own feed (or `sudo apt full-upgrade`).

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

## What's in it

**AI on the computer**
- **Crane**, the assistant: Super+C from anywhere, the desktop app, `crane` in a terminal, and `ask`.
  It can work in your files, run commands, use apps through the screen (Ctrl+Alt+Escape stops it at
  once), and make pictures with ComfyUI. Each account on the PC has its own Crane server; the apps
  can also sign in to a Crane server on another computer.
- **The model** runs on the graphics card with `luxos-model`, which keeps the computer awake while
  it works. The status strip switches between AI, General and Gaming modes and between models.
- **Poly** (in Extras): your home server's Poly in a window of its own, Super+P. Ask by typing or
  voice, or call it and talk; past chats, every agent, and voices you clone yourself.

**Everyday**
- Eight looks (`luxos-look`), LuxOS's own icons, pointer and sounds.
- **Oracle**, the file manager that searches what's inside files.
- **Welcome**: the tour and help, **Backups** to another drive, and **Report a problem**.
- **Remote control** from another computer or a phone, with any VNC viewer.
- **Parental controls** (in Extras, or ticked in the installer): a parent's lock from a phone,
  screen time, apps and games, a website filter and a family AI model, for a child's own account.

**Games and making things**
- Steam with Proton, GameMode, MangoHud; gaming mode gives the model's graphics card to the game.
- In Extras: Blender (Crane can work in it), ComfyUI, pen tablets and pen displays, Android apps
  (Waydroid), Roblox, Discord, OBS, Kdenlive, VS Code, coding agents and more.

**Moving in**
- The installer finds AI models, Steam games and ComfyUI on other drives and uses them where they
  are, and can bring over each person's Windows files and Steam games.
- Updates come from LuxOS's own feed, with a snapshot before each (Timeshift); Crane and Oracle
  update themselves.

## Building it

Any Linux with unprivileged user namespaces will do. Everything happens in an Ubuntu 24.04
container in `~/.cache/luxos-build`, which needs about 50 GB, without root.

```bash
build-tools/env.sh build-tools/setup.sh                # once: compilers and tools
build-tools/env.sh build-tools/build-packages.sh       # LuxOS's packages and apps (and their tests)
build-tools/env.sh build-tools/build-iso.sh NVIDIA=1   # the ISO with NVIDIA's driver; without NVIDIA=1 for others
build-tools/check-iso.sh                               # the ISO's packages against the ones built
```

After changing a component, rebuild it by name, then the ISO from clean:

```bash
build-tools/env.sh build-tools/build-packages.sh luxos-poly
build-tools/env.sh build-tools/build-iso.sh clean
build-tools/env.sh build-tools/build-iso.sh NVIDIA=1
```

To see an ISO start in a virtual machine, on the host: `build-tools/boot-iso.py --help`.

[Oracle](https://git.obsrh.life/stephen/Oracle),
[CraneTUI](https://git.obsrh.life/stephen/CraneTUI),
[Crane-Desktop](https://git.obsrh.life/stephen/Crane-Desktop) and
[Crane](https://git.obsrh.life/stephen/Crane) are expected next to this folder; otherwise set
`LUXOS_ORACLE_SRC` and `LUXOS_CRANE_SRC`, or one checkout at a time with `LUXOS_CRANETUI_SRC`,
`LUXOS_CRANE_DESKTOP_SRC` and `LUXOS_CRANE_SERVER_SRC`. A computer's own paths can go in
`build-tools/local.env`, which git ignores. What's committed in Crane's checkouts is what's
packaged; Oracle is packaged at the commit in `build-tools/oracle-commit`.

### Releasing

| Step | Command |
| --- | --- |
| New versions of LuxOS's packages for computers that have it (raise the version in `debian/changelog` first) | `build-tools/publish.sh` |
| A release: checks, the ISO and its checksum, the tag; nothing goes online | `build-tools/release.sh prepare TAG` |
| Push, upload the ISO and packages, make the release page | `build-tools/release.sh publish TAG` |

The notes are `docs/releases/TAG.md`. Steam, Discord and the NVIDIA driver may be used but not
passed on freely: check their licenses before publishing an ISO.

## Where things are

```
build-tools/      Building, checking and releasing, without root (start here)
iso/              The ISO (Makefiles; package lists in config/luxos/)
installer/        The installer's window (Vala, GTK 3)
distinst/         The installer's backend (Rust)
luxos-settings/   The system's name, links, and priorities over Pop!_OS packages
luxos-mcp/        Lets AI agents manage the system (MCP), gaming mode, pictures from Crane
luxos-driver/     System76's hardware driver, for System76 computers only
luxos-icons/      LuxOS's icons, pointer and sounds
grub-theme/ plymouth-theme/ gtk-theme/   Boot menu, splash and GTK looks
branding/         The logo, and the script that makes its pictures
apps/             The included apps, one package each (below)
docs/             Release notes, plans, and notes on parts like parental controls
```

| App | Folder |
| --- | --- |
| Crane: the terminal app, the desktop app, the server for each account | `apps/crane-tui`, `apps/crane-desktop`, `apps/crane-server` |
| Crane's bar (Super+C), the corner that shows what it's doing, `ask`, `crane-stop` | `apps/luxos-crane` |
| Poly (Super+P) | `apps/luxos-poly` |
| The model, Ollama and `luxos-model` | `apps/ollama` (settings: `model.conf`) |
| Looks (`luxos-look`), the status strip and cards | `apps/luxos-looks` |
| Extras: the list with addresses and hashes, and other drives (`luxos-drives`) | `apps/luxos-extras` (`extras.ini`) |
| Updates, snapshots (`luxos-snapshot`), the firewall | `apps/luxos-safety` |
| Welcome, help, backups, report a problem | `apps/luxos-welcome` |
| Parental controls | `apps/luxos-parental` ([how it works](docs/parental-controls.md)) |
| Remote control | `apps/luxos-remote` |
| Pen tablets | `apps/luxos-pen` |
| Web apps: YouTube, Google Photos, Messages, Maps, X | `apps/luxos-webapps` |
| dotool (Crane's typing), Pinta, Signed, `gh` | `apps/dotool`, `apps/pinta`, `apps/signed`, `apps/prebuilt` |

To update one that comes from elsewhere, change the hash and address in its `sources` or `deb` and
the version in `debian/changelog`. For Crane's libraries:
`uv pip compile --generate-hashes --python-version 3.12 --python-platform linux --no-header --no-annotate ../CraneTUI/pyproject.toml -o apps/crane-tui/requirements.txt`

| To change | Where |
| --- | --- |
| Packages in the ISO, and removed from it | `iso/config/luxos/24.04.mk` |
| System name, version, links | `luxos-settings/files/` |
| Live boot menu and kernel options | `iso/data/grub/grub.cfg` |
| What opens folders | `luxos-settings/files/cosmic-mimeapps.list` |
| Dock, for everyone | `luxos-settings/files/dock-favorites` |
| What agents may do | `luxos-mcp/files/` |
| Live session: dock, installer autostart | `installer/debian/99luxos-installer` |
| Logo, everywhere | `branding/luxos-logo.svg`, then `branding/make-pictures.sh` |
| Colours, bars and fonts of the looks, and a new person's (`DEFAULT`) | `apps/luxos-looks/luxos_looks/looks.py` |

More on how it fits together in [ARCHITECTURE.md](ARCHITECTURE.md).

## Names that must stay

Much of the system is Pop!\_OS packages, which find each other by name. Don't rename
`com.system76.*` (D-Bus services and COSMIC settings), `system76-*` or `pop-*` packages that aren't
built here, `pop-os-release` (Pop's repository) or the `pop-os-*.sources` files. The GTK, icon and
sound themes keep the name "Pop" for the same reason; the boot menu theme is LuxOS's own
(`luxos-grub-theme`), and so is the splash's package (`luxos-plymouth-theme`).

## License

See each component's folder for its license; most follow their upstream Pop!\_OS and Ubuntu ones.

The Blueprint wallpaper is CC BY-SA 4.0. Its Starship is by
[FloraFallenrose, on Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Starship_Super_Heavy_V3_illustration_(2025-11-21).png);
the credit in the picture and in `apps/luxos-looks/debian/copyright` has to stay.

## Repository

<https://git.obsrh.life/stephen/LuxOS>, with issues there. The maintainer is lux@obsrh.life.

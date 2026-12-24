# LuxOS Architecture

LuxOS is Pop!\_OS 24.04 (Ubuntu 24.04 underneath, the COSMIC desktop) with its own looks, an AI
model and the Crane assistant on the computer itself, games, and its own installer pages. Most of
the system is Pop!\_OS's packages, unchanged; what LuxOS adds is in this repository and in the
Crane and Oracle repositories next to it.

---

## 1. Building (`build-tools/`, `iso/`)

Everything is built without root, in an Ubuntu 24.04 container (`build-tools/env.sh`).

```
build-packages.sh   this repo's packages, apps/*, Oracle and Crane  →  a local package repository
build-iso.sh        debootstrap → Pop!_OS + LuxOS packages → live system + installer → squashfs → ISO
                                                          ↘ pool: packages the installer may add
publish.sh          uploads new versions to the package repository that installed computers use
```

- `iso/config/luxos/24.04.mk` lists what's installed everywhere, what's only in the live system,
  what's removed, and what waits in the ISO's pool (SSH, System76's driver, boot loaders).
- Crane is packaged from what's committed in its checkouts, not from the working trees. Oracle is
  packaged from the commit in `build-tools/oracle-commit`.
- Each computer's own paths can go in `build-tools/local.env`, which git ignores.

## 2. Installer (`installer/` + `distinst/`)

- `installer` is the GTK 3 frontend, in Vala. It links `libdistinst` and calls it directly.
- `distinst` is the Rust backend: disks, partitions, copying the system, the user account, the
  boot loader, and the packages from the pool that this computer needs (by its hardware, and by
  what was chosen).
- LuxOS's own pages and options: Extras (which apps and AI model to get once it's running), other
  drives (AI models, Steam games and ComfyUI found on them are used where they are), SSH, and
  logging in by itself. The frontend leaves the choices in `/run/luxos/`; distinst acts on them.

## 3. The AI model (`apps/ollama`)

- `luxos-model` runs one model with llama.cpp's server, on port 1234, OpenAI-style. Its settings
  are in `/etc/luxos/model.conf`; models are imported with `luxos-model import`.
- Ollama (port 11434) is there for other models and tools.
- While the model runs, `luxos-model-awake` keeps the computer from sleeping.

## 4. Crane (`apps/crane-*`, `apps/luxos-crane`, `luxos-mcp`)

```
crane-server (localhost:8888, or another computer's)  ←→  crane-app --service  ←→  $XDG_RUNTIME_DIR/crane.sock
      ↑ the model                                         (tools on this computer)     ↑ crane-app's window, `crane`,
                                                                                         the bar, the corner, `ask`
```

- `crane-server` is the Crane server of this computer, started when something connects.
  `/etc/crane/config.json` says which server Crane uses; each person can choose another.
- `crane-app --service` stays connected to the server and runs Crane's tools here, screen control
  included (with `dotool`). Programs talk to it over its socket.
- `luxos-crane`: the bar (Super+C, and the panel's button), the corner that shows what Crane is
  doing while it works, and `ask` for the terminal.
- MCP servers for Crane: `/etc/crane/config.json` lists LuxOS's own; packages and Extras add theirs
  in `/etc/crane/mcp.d/` (Blender's, for example). Crane's service starts them on this computer.
- `luxos-mcp` lets agents manage the system within the limits in `luxos-mcp/files/`, switches
  between AI mode and gaming mode, and lends the model's graphics memory to ComfyUI.

## 5. The looks (`apps/luxos-looks`)

Eight looks change COSMIC's colours, panels, dock, fonts, wallpaper and login screen together
(`luxos-look`). `luxos-overlay` draws the readouts in the panel and on the desktop: mode, Crane,
model, graphics memory, temperatures. The boot menu, splash and GTK theme are in `grub-theme/`,
`plymouth-theme/` and `gtk-theme/`.

## 6. Apps and the rest

- `apps/luxos-extras`: Extras, downloaded and installed once LuxOS runs, from `extras.ini`, each
  with its address and hash. Some are only offered for certain graphics cards; some are built on
  the computer (GPU unlock, whose NVIDIA firmware may not be passed on).
- `apps/luxos-safety`: LuxOS's own updates, security updates that install themselves, a snapshot
  before updates, and the firewall.
- `luxos-settings`: the system's name, package priorities, the dock, Crane's default server,
  autologin, and fixes to Pop!\_OS's defaults.
- `luxos-driver`: System76's driver, renamed; installed only on System76 computers.

## Names

The rebranding is what people see: names, logos, themes, boot. Packages, D-Bus names and settings
that Pop!\_OS's own packages look for keep their names (see "Names that must stay" in the README),
and so do the copyright notices of the code LuxOS builds on.

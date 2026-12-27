# LuxOS Beta 2: plan

Written 24 December 2026, while Beta 1 was being tested. Nothing here is built yet.

Three parts: **LuxOS's own icons** (the big job), **what else is missing**, collected from Beta 1's
work and testing, and **updates from LuxOS's own Gitea**.

---

## Part 1: LuxOS's own icons

### What there is now

COSMIC draws its icons from a chain of themes. Each one fills in what the one before it lacks:

| Theme | Files | From | Used for |
|---|---|---|---|
| **Cosmic** | 665 icons | `cosmic-icons` | first choice: set by `apps/luxos-looks/make-themes.py` (`put('icon_theme', '"Cosmic"')`) |
| **Pop** | 6,535 files | `pop-icon-theme` | everything Cosmic doesn't have |
| **hicolor** | 688 | apps themselves | each app's own icon |

The 665 Cosmic icons, by kind:

| Kind | Icons | What they are |
|---|---|---|
| actions | 173 | buttons: copy, paste, back, search, close… |
| status | 125 | top bar and notifications: network, volume, battery, Bluetooth… |
| apps | 123 | the COSMIC apps and common tools |
| devices | 85 | drives, printers, cameras, headsets… |
| mimetypes | 82 | file kinds in Files: picture, text, archive… |
| places | 40 | folders: Home, Documents, Downloads, Trash… |
| categories | 25 | the app library's groups |
| emblems | 19 | small badges on files: shared, link, locked… |

Nearly every icon comes in two forms: **full colour** (`name.svg`) and **symbolic** (`name-symbolic.svg`,
one colour that COSMIC paints to match the theme).

The cursor is still **Pop's**, and so are the sounds (`/usr/share/sounds/Pop`).

### What to build

**A new theme, `LuxOS`, in a new package `luxos-icons`** (built from `icons/` in this repo).

- `Inherits=Cosmic,Pop,hicolor`. Anything not drawn yet falls back to what's there today, so the
  icons can ship in waves and nothing is ever missing.
- `make-themes.py` sets `icon_theme` to `"LuxOS"` for every look.
- `luxos-looks` depends on `luxos-icons`.

### The style

Taken from what LuxOS already looks like: the logo, the Mission control strip, Blueprint's drawing.

- **Line drawings, not glossy pictures.** Thin, even strokes, like a technical drawing or a control
  panel. Square ends, few curves, a 45° angle where something leans.
- **One grid.** Symbolic icons on 16×16, 2 px strokes snapped to whole pixels so they're sharp in the
  top bar. Full-colour icons on 64×64, 4 px strokes.
- **Symbolic icons stay one colour.** COSMIC paints them, so they follow each look's accent by
  themselves, light looks like Starlink included.
- **Full-colour app icons:** a dark rounded-square tile (`#080c11`, the splash colour) with the line
  drawing in the accent blue (`#3fa9f5`) and one highlight colour per app. It's recognisable on the
  dock and matches the splash and the login screen.
- **Optional, later:** a version of the full-colour icons per look (Mars in rust, Blueprint white on
  blue), made by `make-themes.py` recolouring the same drawings. Only if the first set looks right.

### How they get made

**As built (Beta 2):** instead of drawing by hand, the drawings are [Lucide](https://lucide.dev)'s
(ISC licence), the set Oracle already draws with, so LuxOS, Oracle and Crane match. `luxos-icons/names.py`
maps each icon name to a drawing; `make-icons.py` makes the tiles (dark, white drawing, corner brackets
in the accent), line drawings and symbolic icons; `check-icons.py` draws the contact sheet with resvg.
The plan below was the first idea.

Drawing 665 icons by hand isn't realistic for a beta. Proposed:

1. **About 40 drawn by hand:** the ones on screen all the time (wave 1 below). They set the style.
2. **A small library of shared parts** (folder outline, document outline, arrow, badge corner, screen,
   drive body) as SVG pieces on the grid.
3. **A generator, `icons/make-icons.py`**, like `make-art.py`, that builds the rest from those parts
   plus a short description per icon. For example, `folder-download` = folder + down arrow.
   This keeps 600 icons consistent, and a style change is one rerun.
4. **A check, `icons/check-icons.py`**, that renders every icon at 16, 24, 32 and 64 px on dark and
   light backgrounds onto one contact sheet, so a bad one is easy to spot.

### Waves

| Wave | What | About | Why first |
|---|---|---|---|
| 1 | The dock and LuxOS's own apps: Crane, Oracle, Extras, Looks, Gaming mode, Settings, Terminal, Text editor, Files, Store. The top bar: network, volume, battery, Bluetooth, power, notifications. Folders: places, 40 | 100 | seen every minute |
| 2 | The rest of `apps`, `devices`, `mimetypes`, `categories` | 315 | seen often |
| 3 | `actions`, `emblems`, the rest of `status` | 250 | small, mostly symbolic, generated |
| 4 | Cursor theme `LuxOS` (about 30 cursors) and a sound theme `LuxOS` (login, notification, error, done, about 12 sounds) | 42 | finishes the job |

Wave 1 alone already makes it look like LuxOS. Waves 2 to 4 can come in later betas.

### What not to redraw

- **Other companies' logos:** Chrome, Steam, Discord, Blender, VS Code, Obsidian. They're trademarks,
  and people look for them. They keep their own icons, from `hicolor`.
- **Icons apps ship themselves** that aren't COSMIC's, apart from those in the table above.

### Done when

- A tool (`icons/check-coverage.py`) lists, on a running LuxOS, every icon name the dock, top bar,
  app library, Settings and Files ask for, and which theme answered. **No answer comes from Pop or
  Cosmic** in waves 1 and 2.
- The contact sheet looks right in all eight looks, the light Starlink included.
- Cursor and sounds are LuxOS's.

### Names, while we're at it

COSMIC's apps call themselves "COSMIC Terminal", "COSMIC Text Editor", "COSMIC Store" and so on, in
the app library and the dock. With LuxOS icons they should be plainly "Terminal", "Text editor",
"Store", "System monitor"… Do it with copies of their `.desktop` files in `luxos-settings`, under
`/usr/share/applications` names that override them, or with `dpkg-divert`. Never edit COSMIC's
packages, so its updates still apply.

---

## Part 2: what else is missing

Collected from Beta 1's work. ✱ = found during Beta 1's testing or audit.

### Safety and reliability

- **`system_overview` hangs when the NVIDIA driver hangs.** ✱ `nvidia-smi` gets stuck along with the
  driver, and the tool waits forever. Give every `nvidia-smi` call in luxos-mcp a timeout (5 s), and
  report "the graphics driver isn't answering" instead.
- **Tell the person when the driver has hung.** ✱ When the card locks up, as with Blender's EEVEE
  preview on 24 December, the PC won't shut down and needs the power button. A small watcher could
  see processes stuck on the driver and say so: "The graphics card has stopped answering. Save what
  you can; a restart needs the power button." It could also offer the kernel's emergency sync first,
  so files aren't lost.
- **Multi-GPU.** See `docs/multi-gpu-ideas.md`. Once there's a second card: the model on one, Blender
  and games on the other, and none of today's software-only Blender.
- **Test the ISO without NVIDIA** (the non-NVIDIA build) and on AMD and Intel graphics: does the model
  run on Vulkan? Does Extras suggest the right models?
- **Test a BIOS (not UEFI) install.** ✱ The first real PC boots by BIOS; the VM tests UEFI.

### Crane

- **"Always allow" that lasts**, remembered across chats per tool, and undoable in settings
  (offered during Beta 1, not built).
- **A Blender API lookup tool**, so the model checks Blender's Python API instead of guessing
  (offered, not built).
- **A rule in Crane's instructions:** restart services with `systemctl`, never by killing and
  starting processes.
- **`hub.conf` on the server at .88:** look at it again (left for later on 24 December).

### Installer and first start

- **The keyring option** (no password prompt with autologin) went into Beta 1's installer. Check it
  on the test install.
- **A real first-run welcome.** Today's welcome only picks a look. It could also: introduce Crane
  (Super+C), show where Extras is, and offer the models that fit the card.
- **Help:** a short "how LuxOS works" page or app. Super+C, gaming mode, looks, Extras, where the
  model lives, what to do if the card hangs.

### Found while testing Beta 1 in a virtual machine

- **COSMIC's first-start setup switches the screen reader on** (`cosmic-initial-setup`, page `a11y`:
  on connecting to the accessibility bus it sends "screen reader on", whatever the state). It stays on
  after setup unless switched off, so a new install talks at first login on any PC with speakers.
  It's COSMIC's own choice, so blind people can set up alone.
  **Decided 24 December: Beta 1 shipped with it as it is (in its known issues). Fix it in Beta 2.**
  Proposed fix: start the screen reader off and leave COSMIC's setup running, for example a LuxOS
  user service that, before `cosmic-initial-setup` first starts, sets the accessibility bus to
  "screen reader off" and turns it back off once if setup turned it on. Super+Alt+S still turns it
  on. Test on a PC with speakers.
- **The installer's window opens at its smallest width** (840 px, though it asks for 950). The
  language page is wider than that and its right edge is cut off.
- **The installer's Extras page hides most of its list.** Six recommended apps were ticked and
  installed, but only the model showed. The rest were below, with no visible scrollbar. Show a
  scrollbar, or make the window taller, or say "and 5 more".
- **"pop-system-updater"** signs the first update notification. Rename it, or replace the name.
- **XTerm and UXTerm** are in the app list. Hide them (NoDisplay), since LuxOS has its own terminal.

### Things a daily OS usually has

- **Backups of people's own files.** System snapshots already exist: `luxos-snapshot` (luxos-safety)
  makes a Timeshift snapshot before programs are installed or updated, once a day at most, and keeps
  three. Check it works on the test install. What's missing is backing up the home folder (Déjà Dup,
  or Timeshift's home option) to another drive.
- **"Report a problem":** collects the relevant logs (without passwords or home-folder contents) into
  one file, or a ready Gitea issue for the person to look at and send.
- **Recovery:** check what Pop's recovery partition does in LuxOS's installer, and that it says LuxOS.

### Release and updates

- **One branch.** ✱ There were three (`rebrand-luxos`, the default, 27 commits behind;
  `iso-local-packages`; `luxos-mcp-server`). At Beta 1's release they became one, `main`. Keep it that
  way: work and release from `main`, and merge short-lived branches back into it.
- **Test upgrading Beta 1 → Beta 2** through LuxOS's own package repository: see Part 3.
- **Turn Beta 1's test into a script:** build, boot the ISO in QEMU, install with the options ticked,
  compare package versions with the expected list, take the README pictures. Then every beta gets the
  same check.
- **Build fixes from Beta 1** ✱ (all done: the downloads folder, `zstd`, the text splash missing from
  its package). Keep the first build on a fresh computer as part of the release check: that's what
  found them.
- **Extras' README picture** comes from a real PC: the VM has no graphics card.

### Leftovers of Pop and Ubuntu's names

- ✱ Ubuntu's purple text splash: fixed in Beta 1 (`luxos-text`).
- COSMIC app names: see Part 1.
- Cursor and sounds: Pop's (Part 1, wave 4).
- Packages still named `pop-*` (`pop-gtk-theme`, `pop-sound-theme`, `pop-desktop`). Invisible to
  most people; rename only if it's cheap.
- Search the live session and the installed system for "Pop!_OS" and "Ubuntu" in anything a person
  can see: Settings → About, the boot menu, error messages, `/etc/issue`.

---

## Part 3: updates from LuxOS's own Gitea

**Wanted:** computers with LuxOS get new versions of everything LuxOS builds or includes from
`git.obsrh.life`. That covers Crane, the TUI, the desktop app, Oracle, Extras, the looks, the
installer, the themes, Ollama and the rest of `build-packages.sh`'s list. Ubuntu and Pop keep supplying
everything else.

### Already there

- **The source:** `luxos-safety` puts `/etc/apt/sources.list.d/luxos.sources` on every install, pointing
  at `https://git.obsrh.life/api/packages/stephen/debian` (noble, main), signed with
  `/usr/share/keyrings/luxos.asc`.
- **The switch:** `luxos-updates` (a timer) turns that source on only once the feed has something in it,
  because apt treats an empty source as an error and then no update works at all.
- **The upload:** `build-tools/publish.sh` uploads each package whose version isn't on the feed yet.
  It asks for a Gitea token with "package: read and write", and never stores it.
- **The safety net:** `luxos-snapshot` takes a snapshot before every install or update.

### Missing

1. **The feed is empty.** On 24 December it answered 404: nothing has ever been uploaded, so every
   LuxOS computer has the source turned off. **First step: upload Beta 1's packages when Beta 1 is
   released.** From then on, Beta 1 computers can get updates.
2. **Priority.** The feed has no pin. Where Ubuntu or Pop have a package with the same name (`pinta`,
   `ollama`, `gh`, the `pop-*` themes, `plymouth-theme-pop-basic`), apt picks whichever has the higher
   version, and Pop's own pin is high. Add to `luxos-settings/files/apt-preferences`:
   ```
   Package: *
   Pin: origin "git.obsrh.life"
   Pin-Priority: 1001
   ```
   with a check that Gitea's `Release` file really says that, and lower it to 600 if 1001 proves too
   strong. 1001 even downgrades: useful for pulling a broken update back, risky otherwise.
3. **The signing key.** Gitea signs the feed with a key of its own for the owner `stephen`. Check that
   `luxos.asc` is exactly that key (`/api/packages/stephen/debian/repository.key`) once the feed
   exists, or apt refuses the whole source.
4. **Versions.** `publish.sh` only uploads a version that's new, so every change needs its
   `debian/changelog` raised. The Crane apps' versions come from LuxOS's `apps/crane-*` folders, not
   from the Crane repos, so a Crane change alone doesn't make a new version. Fix: put the Crane
   commit into the version (`0.1.0+luxos6+git1917991`), or raise it in the same step that builds.
5. **One command for a release:** `build-tools/release.sh`:
   1. raise the versions of what changed since the last release (the Crane, TUI, desktop and Oracle
      commits included);
   2. build;
   3. run the test (Part 2, "Turn Beta 1's test into a script");
   4. `publish.sh`;
   5. tag.
6. **Later, maybe:** Gitea Actions building and publishing on its own when Crane, Oracle or LuxOS gets
   a tag. It needs a runner with about 50 GB. Your own PC or .88 could be that runner.
7. **How people see updates:** the source is ordinary apt, so COSMIC Store's updates page and
   `sudo apt upgrade` both pick them up. Only Ubuntu's security updates install themselves
   (`52luxos-safety`). Decide whether LuxOS's own should too. Suggestion: yes for Crane and Oracle,
   never for the installer, drivers and kernel.
8. **The test:** install Beta 1, publish Beta 2's packages, and run `apt update && apt upgrade` on the
   Beta 1 install. Every LuxOS package should come from the feed, and nothing from Pop should replace
   one.

---

## Order for Beta 2

Beta 1's packages went onto the feed with Beta 1's release (Part 3, item 1).

1. ~~Start the screen reader off at first login~~ **Done:** luxos-settings 1.10, `luxos-quiet-first-start`.
2. ~~The feed's priority pin~~ **Done:** luxos-settings 1.10, priority 999 (1000 and up downgrade: tested).
3. ~~luxos-icons, and COSMIC's app names~~ **Done:** luxos-icons 1.0 (waves 1 to 3: every COSMIC icon
   name, its apps' and top bar's own, in Lucide's drawings as Oracle uses them; one colour per look),
   luxos-settings 1.10 (plain app names, "LuxOS" at the login screen, XTerm hidden). Wave 4,
   cursor and sounds, is still to do.
4. ~~The `nvidia-smi` timeouts and the hung-driver warning~~ **Done:** luxos-mcp 2.2.5, luxos-looks 1.4,
   luxos-extras 1.4. The cause was subprocess.run waiting for an unkillable nvidia-smi after its timeout.
5. `release.sh`, the release test script, and the upgrade test from Beta 1. **Partly done:**
   `build-tools/release.sh prepare|publish TAG` and `build-tools/check-iso.sh` (the ISO's packages against
   those built). Upgrade test, by hand: a fresh Beta 1 install, upgraded from the new packages, found two
   bugs a fresh install hides (icons not reaching people with a look, the screen reader coming on a
   second time), both fixed. Still to do: script the install and the upgrade (`boot-iso.py --iso`).
   Note: `apt-get upgrade` holds back luxos-looks, which needs the new luxos-icons; `apt upgrade`,
   `apt-get dist-upgrade` and the Store install it.
6. Whatever of the rest fits.

### Also done in Beta 2 (not in the first plan)

- The status strip: every figure opens something (mode, presets, models by card, GPU watch, System
  Monitor); General mode; `luxos-model list | use | card`. luxos-looks 1.5.1, luxos-mcp 2.3.0, ollama.
- Draft-ahead (MTP) for models that have the layer: ollama +luxos10 (`docs/mtp-draft-ahead-report.md`).
- Crane: crane-server from Crane 6a7657f; `MALLOC_ARENA_MAX=2`; `docs/crane-memory.md` for the rest.
- Pop's release-upgrade offer masked (luxos-settings 1.11).
- `build-tools/test-update-live.sh`: the update tested on the first real computer (Beta 1 stopgaps to
  Beta 2): passed, after one stopgap-only problem (the old ollama package stopped the model).

### Done after the walkthrough (25 December)

- "LuxOS Updates" on the updater's notices, and the LuxOS logo (luxos-settings 1.12, luxos-icons 1.1).
- The sweep for Pop and Ubuntu names: the boot menu, os-release, login message and partitions were
  already LuxOS; the only notice left was the updater's (fixed).
- Wave 4: the pointer and the sounds (luxos-icons 1.1).
- luxos-welcome 1.0: the tour and Help, Backups, Report a problem.
- The bars on the main screen only, for a screen on its side (luxos-looks 1.6).
- Feed: the Crane commit in versions; Crane and Oracle updating themselves (luxos-safety 1.3); a
  Gitea Actions workflow (needs a runner and a secret: see .gitea/workflows/packages.yml).
- Crane: "always" that lasts, and undoable (CraneTUI, Crane-Desktop, Crane's web page);
  blender_api (luxos-mcp 2.3.1).

### Done on 26 December

- Crane's computer control: accessibility elements on Linux, macOS and Windows, a permissions page,
  the stop key, and each chat only on its own computer (Crane 4a0257b, 6f13c4a; luxos-crane 1.2).
- The prompt cache sized from the computer's memory (ollama +luxos12, CACHE_RAM=auto).
- Pen tablets (luxos-pen) and Android apps (Waydroid) in Extras 1.11, tested with the XPPen Artist
  12 3rd on the first real computer (the pen in Android apps; Prisma3D itself not yet confirmed).

### Still open

- Rebuild the ISO with all of it, check-iso.sh, then release.sh prepare beta-2.0.
- Script the install and the Beta 1 → Beta 2 upgrade in the VM; test a BIOS install (Pop's
  systemd-boot package warns on every kernel update there: harmless) and an ISO without NVIDIA.
- Register a runner for the Actions build (your PC or .88).
- Crane: the systemctl rule in its instructions; hub.conf on .88.
- Gaming mode that keeps the AI (docs/multi-gpu-ideas.md).
- Android apps: does pen pressure reach Prisma3D; the Android files folder on a fresh install.

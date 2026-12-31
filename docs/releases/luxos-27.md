# LuxOS 27

The first full release of LuxOS: the graphics card seen and chosen, backups you can get back from,
NVIDIA drivers held until tested, "Hey Poly", and a much faster AI model on an RTX 3090.

## Download

Two ISOs. Choose by the graphics in the computer:

| File | For | Size |
|---|---|---|
| [luxos-27-amd64-nvidia.iso](https://git.obsrh.life/api/packages/stephen/generic/luxos/luxos-27/luxos-27-amd64-nvidia.iso) | A computer with an NVIDIA graphics card (desktops, and laptops with an RTX card) | 4.7 GiB |
| [luxos-27-amd64.iso](https://git.obsrh.life/api/packages/stephen/generic/luxos/luxos-27/luxos-27-amd64.iso) | Everything else: laptops and computers with Intel or AMD graphics | 4.2 GiB |

SHA-256:
- `luxos-27-amd64-nvidia.iso`: `be40e91ee984bcd413ee55fb3b763ef080de86530bd4a4acf579d8f2702f12d1`
- `luxos-27-amd64.iso`: `d422d701cd138c89b1c9ada946029d2c783d70305dd3ec0ddefa91267bd38933`

(Also as [nvidia.iso.sha256](https://git.obsrh.life/api/packages/stephen/generic/luxos/luxos-27/luxos-27-amd64-nvidia.iso.sha256)
and [iso.sha256](https://git.obsrh.life/api/packages/stephen/generic/luxos/luxos-27/luxos-27-amd64.iso.sha256).)

**Already on Beta 2 or 2.1?** Update as usual (the Store, or `sudo apt update && sudo apt full-upgrade`):
everything below comes with the update.

### Laptops

LuxOS 27 runs on laptops. Its AI runs well on one that:
- uses **no local AI** (Crane and Poly can be left off, or pointed elsewhere), or
- uses **an AI server** on the home network (see "A home server" below), or
- has **an NVIDIA RTX card with enough memory** for the model (the AI model window says what fits).

A laptop without NVIDIA takes the ISO without NVIDIA's driver. Battery-friendly modes and smaller
models for laptops come in a later update.

## What's new

- **The AI model and graphics card window** (from the menu, or the card in the status strip):
  - A bar of the card's memory, live: the model, its context, the desktop and apps, and what's
    left; while a slider moves, what it will be.
  - Sliders for the context (now with 512K and 768K), how much of the model stays on the card, how
    many chats at once, and the room kept free for the desktop and games.
  - **Engine settings**: threads, batches, flash attention, cache types, sampling, drafting ahead,
    and a box for any other flag. Every value is checked before it is saved.
  - **Tunings** for a model, saved and switched between.
  - A guard: if the model runs out of memory, it starts again with the next smaller setting and
    says what changed.
- **llamAmpere on an RTX 3090**: with Qwen4 35B A3B, an engine tuned for RTX 30 cards is fetched
  by itself (2.1 GB) and used: 512K to 1M tokens of context on the card, and tool work about 1.4
  times faster, with the same answers. If it doesn't start, LuxOS goes back to the usual engine.
- **Qwen4 35B A3B** in Extras, first for 24 GB cards, with settings tested on a 3090.
- **Backups and getting back**: a Backups window for the system snapshots and for backups of the
  home folder to another drive or a home server, on a schedule; **Undo the last update**; restore a
  file or folder; and "go back to a snapshot" in the start menu when the desktop won't start. A guide
  in Help.
- **NVIDIA drivers held until tested**: a new NVIDIA driver isn't installed by the ordinary update
  until LuxOS has tried it, and the hardware tool can go back to the last driver that worked.
- **"Hey Poly"**: speak to Poly on the desktop without pressing anything. Hearing it runs on the
  computer; it's in Extras, and easy to switch off.
- **Crane's connection**: the status strip says why Crane is offline, has a Reconnect button, and
  reconnects by itself when the link has stalled.
- **Group talks**: in Crane, `/group <question>` has its models talk a question through together
  (in the app and the web page); Poly's agents can talk in a group too.
- **Pictures, videos and songs** for Crane and Poly, through ComfyUI and ACE Music: they run as
  background jobs and show how far along they are, and can start from a picture.
- **A home server, made easy**: a guide, and a package that gives every Crane account on the server
  the picture, video and song tools of a LuxOS computer.
- **Disk space warning** (Oracle 2.1): a notification when a drive passes 90%, and a view of what
  takes the space, sorted into kinds (AI models, caches, games, virtual machines, snapshots...).
- **Glass looks**: the desktop's glass follows the wallpaper, with glass icons and menus, and the
  apps follow the look.
- **Modes** on the main screen, each saying exactly what it does.

## Fixed since Beta 2.1

- The installer no longer copies every Steam game from a Windows drive by default (it once filled
  a drive); a copy you ask for keeps a quarter of the drive free.
- On a first install, Crane uses the model on the computer (port 1234), not Ollama's.
- The Crane desktop app follows a chat's folder when it changes, without a restart.
- Crane no longer shows a 131K context for minutes after the model restarts.
- The screen reader no longer starts at the first login, on slower computers too; the first
  snapshot is made on a fresh install.
- Parental controls: the lock screen says when the parent's password is wrong; a child with no AI
  sees Crane "Turned off", not "Offline".
- Crane on the computer restarts by itself if it stops.

## Tested

Both ISOs were installed in virtual machines from these exact files, and checked with
`build-tools/check-install.sh` (now run on every release):

- **The NVIDIA ISO, by UEFI** (systemd-boot): NVIDIA's driver 620.85.02 installed, LuxOS 27, no
  failed services, the screen reader off at the first login, Crane running, the first snapshot
  ("After installing LuxOS") made 20 minutes after the first start, and "LuxOS: go back to a
  snapshot" in the start menu.
- **The ISO without NVIDIA, by BIOS** (GRUB), as an older computer starts: no NVIDIA driver, the same
  checks passed, and from GRUB's menu "LuxOS: go back to a snapshot" opened the rescue screen, listed
  the first snapshot, asked for the administrator's password and refused a wrong one; "start LuxOS as
  usual" went back to the desktop.
- The first BIOS test found the screen reader on at the first login on a slower computer (setup
  switched it on 95 s after it started); fixed in luxos-settings 1.15, and the ISOs rebuilt and
  that install repeated: off.
- Each ISO's packages checked against those built (`build-tools/check-iso.sh`, through
  `release.sh take`), and the NVIDIA ISO checked to have the driver, the other to have none.
- The AI model window, llamAmpere and Crane's context window in daily use on an RTX 3090.

## Known issues

- **Not tested on real hardware:** AMD and Intel graphics, and laptops (the ISO without NVIDIA was
  installed in virtual machines only).
- **"Hey Poly"** was tried only with Kokoro's voices and a test microphone.
- **llamAmpere is downloaded from its own project's release** on GitHub the first time; without
  that download, the usual engine runs as before.
- **A home router that answers its own public address with its own page** (some do) stops
  computers at home from reaching an update server on the same network by its public name: give
  the server's name its local address in the router's DNS, or in `/etc/hosts`.
- **The family model of Parental controls** can't be tried in a virtual machine: switching models
  for a child is untested on a real PC.
- **A child who can start the PC from a USB stick** gets past Parental controls: a firmware password
  stops that.
- **Poly needs a Poly server** (Polyrhythm).

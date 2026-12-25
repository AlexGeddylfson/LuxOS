# LuxOS Beta 1.0

The first release of LuxOS: Pop!_OS 24.04 with COSMIC, restyled, with an AI that runs on the computer
itself. **A beta:** expect rough edges.

## Download

| File | Size |
|---|---|
| [luxos-beta-1.0-amd64-nvidia.iso](https://git.obsrh.life/api/packages/stephen/generic/luxos/beta-1.0/luxos-beta-1.0-amd64-nvidia.iso) | 4.8 GiB |
| [luxos-beta-1.0-amd64-nvidia.iso.sha256](https://git.obsrh.life/api/packages/stephen/generic/luxos/beta-1.0/luxos-beta-1.0-amd64-nvidia.iso.sha256) | checksum |

SHA-256: `64082d9b1f8fc953b894333ed2af5ae460b7494e096664d81f522346060fe42f`

This ISO is for computers with an **NVIDIA** graphics card. Write it to a USB stick (4.8 GiB or more)
with Popsicle, balenaEtcher or `dd`, and start the computer from it.

## What's in it

- **COSMIC, restyled:** eight looks, Mission control the default, LuxOS's splash, boot menu and login.
- **Crane**, the AI that works on this computer: the bar (Super+C), the desktop app, the terminal app,
  and its server. Remote approvals from a phone, through the web page.
- **The AI model on the graphics card** (Ollama), kept awake while it runs.
- **Oracle 2.0**, the file manager that searches what's inside files.
- **Extras:** AI models that suit the card, Steam and Proton-GE, ComfyUI, Blender with Crane, coding
  tools and more, with the recommended ones installed in the background.
- **The installer:** finds AI models, Steam games and ComfyUI on other drives and uses them where they
  are. Optional: log in from other computers with SSH, log in by itself, and open saved passwords
  without asking.
- **Gaming mode**, a firewall, snapshots before each update, and updates for LuxOS's own parts from
  this Gitea.

| Part | Version |
|---|---|
| Crane server | 0.1.0+luxos4 (Crane `1917991`) |
| Crane desktop | 0.1.0+luxos6 (Crane-Desktop `7872b83`) |
| Crane TUI | 0.2.0+luxos5 (CraneTUI `7752482`) |
| Oracle | 2.0.0 (`84bef6c`) |
| luxos-mcp | 2.2.4 |
| Ollama | 0.40.25+luxos7 |
| Kernel | 7.3.9 |

## Tested

Built on a new computer, installed in a virtual machine through UEFI with every installer option
ticked, and compared with the first real computer running LuxOS. Same packages and versions, the
installer works, and it starts and shows LuxOS correctly. Not tested on this build: a model on a real
graphics card in the virtual machine, and installing on a computer that starts the older way (BIOS).

## Known issues

- **The screen reader is on at the first start.** COSMIC's first-start setup switches it on, so a blind
  person can set up alone. Turn it off on its first page, or with **Super+Alt+S**. Fixed in Beta 2.
- **The installer's Extras page shows only part of its list.** The rest, ticked, is below: scroll to
  see and untick it.
- **The installer's language page is cut off on the right.** The Select button still works.
- **The first update notice is signed "pop-system-updater".**
- **No ISO for computers without NVIDIA** in this release.

What comes next: [docs/beta-2-plan.md](https://git.obsrh.life/stephen/LuxOS/src/branch/iso-local-packages/docs/beta-2-plan.md).

# LuxOS 27: plan

LuxOS 27 is the first full release, after Beta 2.1. Decided on 28 December 2026.

## Where it stands (30 December 2026, evening)
Release build under way: two ISOs, with NVIDIA's driver and without (for laptops and other
graphics); notes in [releases/luxos-27.md](releases/luxos-27.md). Everything is committed, pushed and
on the feed: since the six parts, Qwen4 35B A3B for 24 GB cards, engine settings and tunings in the
AI model window (context up to 1M, marked at 512K and 768K), llamAmpere for RTX 3090s (ollama luxos21:
its first start not as root), studio progress and pictures to start from, group talks in Crane and
Poly, glass looks, Oracle 2.1's disk space warning, and the fixes from the VM tests of 30 December.

Laptops are in 27 (decided 30 December): fine with no local AI, an AI server, or an RTX card with
enough memory. Battery modes and smaller models stay for later.

The hands-on checks below are still the person's; none of them holds the release.

| Part | Packages | Still to try by hand |
|---|---|---|
| 1. The card | ollama 0.40.25+luxos14, luxos-mcp 2.8 (luxos-card), luxos-looks 1.11 | Save from the window on this PC (moves model.conf to the new settings) |
| 2. Backups and getting back | luxos-safety 1.5, luxos-welcome 1.4 | The start menu's "go back to a snapshot", in a VM: BIOS/GRUB and UEFI/systemd-boot |
| 3. Crane's connection | luxos-crane 1.5, luxos-looks 1.11 | A real stall (a .88 Crane restart, with permission) |
| 4. NVIDIA drivers | luxos-safety 1.6, luxos-mcp 2.9 | Going back with real driver packages, in a VM with an NVIDIA card |
| 5. Hey Poly | luxos-poly 1.8, luxos-extras 1.17 (extra "hey-poly") | A real microphone and real voices (tested only with Kokoro's) |
| 6. A home server | luxos-studio-server 2.8 (from luxos-mcp), luxos-welcome 1.4 | connect on .46, then .88 account 2 if wanted |

**Each release from now on:** raise `apps/luxos-safety/nvidia-tested` to the NVIDIA driver LuxOS has
tried (620.85.02 now). Until it is raised, no newer driver is installed on LuxOS computers.

## New in 27

### 1. The card, seen and chosen (ideas A and I)
One window that shows how the graphics card is used and lets the person decide, with sliders:
- **A bar of the card's memory**: the model, its context (prompt cache), the desktop and apps (Chrome,
  Discord, games), and what's left. Shown live, and as "what it will be" while a slider moves.
- **Sliders**: the model's context length, how much of the model stays on the card (`--n-cpu-moe`),
  and the room kept free for the desktop and apps.
- **Numbers for each choice, from what was measured**: words per second, the time to the first
  word, and memory used. Measured on real computers (this PC's 3090 first), stored with the model,
  and labelled "on average" with the card they came from. The window says when a choice is outside
  what was measured.
- **The models**: the installed ones with the size each needs on this card, switch between them,
  remove one, get another from Extras (checksums checked).
- **A guard**: before the model starts, check that what's chosen fits with the room kept free. If the
  model still runs out of memory (as on 28 December), start it again with the next smaller setting
  and tell the person what changed.

### 2. Backups and getting back (ideas B and G)
- **A Backups window**: the system snapshots that already exist (luxos-snapshot), and backups of the
  home folder to another drive or a home server, on a schedule.
- **Getting back**: "Undo the last update" (back to the snapshot before it), restore a file or a
  folder from a home backup, and restore from the boot menu when the desktop won't start.
- **A guide in Help**: how backups work, how to get back after a bad update, a broken desktop, or a
  lost file.

### 3. Crane's connection (idea D)
- Say why Crane is offline (can't reach the server, signed out, the server restarted).
- A Reconnect button, and reconnecting by itself when the link has stalled: the case of
  28 December, when Crane Desktop stopped trying after .88's Crane restarted. The stall itself is a
  Crane Desktop bug for whoever maintains it; LuxOS adds the watch and the button.

### 4. NVIDIA driver updates held until tested (idea F)
- New NVIDIA drivers aren't installed by the ordinary update; the feed lets them through once tested.
- A way back to the last driver that worked.

### 5. "Hey Poly" (idea H)
- Speak to Poly on the desktop without pressing anything. On the computer, no voice server.
- Easy to switch off; check what it costs in CPU and battery.

### 6. A home server, made easy (idea E)
- Few people will run a separate server, but it should be easy: a guide, and a package that gives
  every Crane account on the server the picture, video and song tools of a LuxOS computer (today
  set up by hand for person 1 on .88).

### Disk space warning (idea C), in Oracle 2.1
- A user timer (oracle-space.timer, hourly) runs `oracle --check-space`: a notification when a drive
  passes 90%, again at 95 and 98% or after 3 days, nothing for network drives and disc images.
- Clicking it opens Oracle's "What takes the space" on that drive, sorted into kinds: AI models,
  build folders, caches, games, virtual machines, disk images, Trash, snapshots, logs, old downloads.
- Settings, Files turns it off.

### Later: 27.1 or 27.2
- **Laptops (idea J)**: battery-friendly modes; a smaller model, or none, on cards without NVIDIA.
  (Laptops themselves are in 27, with the ISO without NVIDIA: see "Where it stands".)
- llamAmpere: mirror its download on the feed rather than its GitHub release; say in the AI model
  window when it was switched to by itself.

## Left over from earlier
- Parental controls: go through them hands on; the VM test of 1.1.
- The pen tablet's buttons on the real XPPen; pen pressure in Prisma3D.
- Steam: -system-composer didn't fix the dock's white previews; the launcher is out (luxos-extras 1.22). COSMIC's bug.
- (Done since: the CraneTUI sign-in fix, the family rules, the cloud API fixes are all shipped; the
  24 GB memory question is answered by Qwen4's tested settings.)
- Not wanted: a GRUB password against the boot menu's edit key (decided 30 December).
- Crane's instructions: restart services with `systemctl`; `hub.conf` on .88.

## Tests before release
- Upgrade from Beta 2.1 to 27 through the feed.
- Install by BIOS; the ISO without NVIDIA; AMD and Intel graphics.
- The screen reader stays off at first start (a PC with speakers).
- Snapshots on a fresh install.
- A script for the install test, so every release gets the same check.
- Release tag: `luxos-27` (release.sh wants letters, a dash, then numbers).
- Two ISOs (release.sh take TAG nvidia, take TAG plain): each installed in a VM.
- The six parts' hands-on checks in the table above.

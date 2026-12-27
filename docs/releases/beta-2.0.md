# LuxOS Beta 2.0

LuxOS with its own icons and names, a status strip you can click, models chosen by card, and updates
from LuxOS's own feed. **A beta:** expect rough edges.

## Download

| File | Size |
|---|---|
| [luxos-beta-2.0-amd64-nvidia.iso](https://git.obsrh.life/api/packages/stephen/generic/luxos/beta-2.0/luxos-beta-2.0-amd64-nvidia.iso) | 4.8 GiB |
| [luxos-beta-2.0-amd64-nvidia.iso.sha256](https://git.obsrh.life/api/packages/stephen/generic/luxos/beta-2.0/luxos-beta-2.0-amd64-nvidia.iso.sha256) | checksum |

SHA-256: `dba2021289290fa1bce311d8b9aca19edfd11653578c56f346e4469efd428c98`

**Already on Beta 1?** Update as usual (the Store, or `sudo apt update && sudo apt full-upgrade`):
every LuxOS package comes from LuxOS's feed. `apt-get upgrade` alone holds back the looks, which need
the new icons package.

## What's new

- **LuxOS's own icons.** Every icon COSMIC asks for, in the line drawings Oracle uses (Lucide): app
  icons as dark tiles with corner brackets, the top bar and Settings in one line style. Each look
  colours them: blue in Mission control, rust on Mars, white on Launch. Other companies' logos
  (Chrome, Steam, Discord) stay their own.
- **Plain names.** Terminal, Text Editor, Settings, Store, System Monitor, Media Player, Image
  Viewer, USB Flasher, and "LuxOS" at the login screen. XTerm is hidden. COSMIC's own files aren't
  edited, so its updates still arrive. Settings → About still credits COSMIC, which LuxOS is built on.
- **Every figure on the status strip opens something.**
  - **Mode:** AI, the new **General** (no model, normal power: the graphics card free for other
    programs) and Gaming; **presets** of your own (mode, model and card), saved from how it is now;
    and whether games switch to gaming mode by themselves.
  - **Model:** the models on the computer, and which graphics card to load on when there's more
    than one. Each model keeps its own settings. It says when switching would stop running chats.
  - **GPU and VRAM:** a live `nvidia-smi` window. **CPU and RAM:** the System Monitor.
  The status card of the other looks (Mars, Dragon) works the same way.
- **Draft-ahead for models that have it.** Qwen3.8 27B and others with a built-in multi-token
  prediction layer answer 1.5 to 2.4 times as fast, with the same answers. It costs about 1 GB of
  graphics memory; `MTP=off` in `/etc/luxos/model.conf` turns it off.
- **A hung graphics driver is said, not waited on.** When the NVIDIA driver stops answering, the
  card warns once and the AI tools refuse to start anything on it, instead of hanging with it.
- **Welcome, Help, Backups and Report a problem**, in one new app. The tour opens once at the first
  start (and once after this update) and is also the help: Crane, the strip, modes, models, Extras,
  updates, what to do when something goes wrong, shortcuts. **Backups** copy your home folder to
  another drive as dated folders of plain files, daily if you like, costing only what changed.
  **Report a problem** makes a text file on how LuxOS is on the computer, with your names and
  addresses taken out; nothing is sent.
- **LuxOS's own mouse pointer and sounds**: the pointer in the icons' drawings, quiet synthesised
  bells and an ignition for logging in and out.
- **Updates are signed "LuxOS Updates"**, with the LuxOS logo.
- **Remote control** of the desktop from another computer or a phone, with any VNC viewer
  (TigerVNC, RealVNC Viewer, Remmina, macOS Screen Sharing), and no question on the screen first:
  a long password made at random keeps others out, logins are encrypted, and a notice says when
  someone connects. The viewer sees the main screen; Ctrl+Alt+Shift+Right or Left switches screens.
  Turn it on in Welcome → Remote control (or `luxos-remote on`). It's reachable from the home
  network and VPNs.
- **Coming from Windows:** the installer offers to copy each person's Windows files (Documents,
  Pictures, Desktop, Videos, Music, Downloads, OneDrive) and Steam games installed in Windows, from a
  Windows drive that stays, in the background once LuxOS has started. Windows keeps them; nothing
  already there is replaced; Steam gets the games in `~/Games/SteamLibrary` and runs them with Proton.
  Later, Extras → Your other drives → Bring over does the same. A drive locked with BitLocker is
  named, with what to do; the disk page says what a drive holds before it is erased. Help → Coming
  from Windows covers preparing Windows (Fast Startup, BitLocker, OneDrive) and making a drive LuxOS's.
- **Roblox and Roblox Studio** in Extras (Sober, and Vinegar for Studio), from Flathub: Extras now
  installs Flatpak apps. Both switch to gaming mode by themselves, so the model makes room.
- **Flectar Mail**, ticked in the installer's Extras: email, calendar and contacts, native and quick, over JMAP (Stalwart,
  Fastmail) or IMAP, with OpenPGP. A beta. Thunderbird is no longer installed with LuxOS (on Beta 1,
  it stays until you remove it: `sudo apt purge thunderbird`; its mail stays in `~/.thunderbird`).
- **ComfyUI stops without a terminal:** right-click it → Stop ComfyUI, the notice when it starts,
  or the strip's Model menu; and it stops by itself after an hour of doing nothing
  (`comfyui idle MINUTES|off`), giving the graphics card back.
- **A screen on its side?** The top bar, the dock and the strip can stay on the main screen only:
  the switch is at the bottom of Looks (or `luxos-look screens main`).
- **Crane shows how fast the model writes:** tokens per second under each reply and the chat's
  average in the top bar, in the desktop app, the terminal app and the web page; kept with the chat.
- **Crane:** "Always" now lasts: allowed in that folder from now on (an MCP tool everywhere), listed
  and undone in the desktop app's settings or with `crane --allowed` / `crane --forget`. Crane
  looks up Blender's Python API in the installed Blender (`blender_api`) instead of guessing. A chat whose connection drops comes back even when a
  try hangs, and the strip no longer says "Working" meanwhile. Stopping
  a chat frees it in seconds, and a run ends with its last word.
- **Crane can use the computer, faster and more safely.**
  - It reads and presses a window's buttons, menus and fields through the accessibility
    system, so it needs far fewer screenshots. Works on Linux, macOS and Windows.
  - Each chat drives only the computer it came from, and only one chat drives a screen at a time.
    Before this, a chat started on a Mac could control the Linux desktop.
  - A **Permissions** page at first start and in Settings shows what Crane may use (the screen,
    accessibility, the stop key), asks the system for it, and has Crane's own switches to say no.
  - **Ctrl+Alt+Escape** stops Crane using the screen at once (Ctrl+Option+Escape on a Mac).
  - It won't type into a password field. After a "may I?" prompt from the system, it checks that
    the right window is in front before it types, and starts again if not.
- **Pen tablets and pen displays**, in Extras (not ticked). The first time one is plugged in, a
  window asks how it should work, and **Pen tablet** changes it later.
  - The pad's screen can be a screen of its own, turned and put left or right of the others, or a
    copy of another screen. The pen stays on it.
  - Its buttons and dials are learned by pressing them, then each does the keys you choose. There
    are presets for drawing apps and Blender. The XPPen Artist 12 3rd comes already learned.
- **Android apps**, in Extras (not ticked): Android apps such as Prisma3D, each in a window of its
  own, with Google Play (Waydroid).
  - Double-click an `.apk` to install it.
  - Android's files (Download, Pictures, Documents) are the **Android files** folder in your home,
    both ways, so the backup copies them too.
  - Android's screen is sized to a pen display when there is one, so the pen lands where it points.
  - Google Play needs the computer registered once: `luxos-android-apps google-id` says how.
- **The model's prompt cache fits the computer.** It keeps recent chats ready to carry on, and used
  16 GB of memory on every computer. Now it's worked out from the computer's memory and how much of
  the model doesn't fit on the graphics card: 16 GB on 64 GB, 3 GB on 32 GB, none on 16 GB without a
  card. `CACHE_RAM` in `/etc/luxos/model.conf` sets it yourself.
- **Crane and Oracle update themselves** once a day from LuxOS's feed, never while the model is
  answering. Nothing else does: the installer, drivers and kernel wait for you
  (`AUTO=no` in `/etc/luxos/auto-update.conf` turns it off).
- **Updates from LuxOS's feed**, kept above Pop's and Ubuntu's (priority 999: never a downgrade).
  Pop's offer to upgrade to its next release is switched off: LuxOS says when it moves on.

## Fixed from Beta 1

- The screen reader no longer comes on at the first start (it was switched on twice by setup).
- The installer's language and keyboard pages fit the window.
- The installer's Extras page shows its scrollbar and says how many are ticked.

## Tested

Installed in a virtual machine through UEFI from this ISO; the packages on the ISO checked against
those built (`build-tools/check-iso.sh`). A Beta 1 install updated to these packages, in the virtual
machine and on the first real computer running LuxOS (`build-tools/test-update-live.sh`). Not tested:
a computer that starts the older way (BIOS), and graphics cards other than NVIDIA.

## Known issues

- **No ISO for computers without NVIDIA** in this release.
- **A 24 GB card with a 27B model, 160K context and draft-ahead has about 0.5 GB left** for the
  desktop when the screens are on the same card. A smaller context, or `MTP=off`, leaves more.
- **Android apps draw on the processor with an NVIDIA card:** Waydroid can't use NVIDIA's driver.
  A fast processor copes; 3D apps are less smooth than on a phone or tablet.
- **Android's screen has one fixed size.** After plugging screens in or out, run
  `luxos-android-apps screen`. Waydroid sizes a pen only once, and a pen would otherwise land in the
  wrong place.
- **Not yet known:** whether pen pressure reaches Android apps (the pen works as a finger), and
  whether the Android files folder works on every install. It's new in this release.

What comes next: [docs/beta-2-plan.md](https://git.obsrh.life/stephen/LuxOS/src/branch/main/docs/beta-2-plan.md).

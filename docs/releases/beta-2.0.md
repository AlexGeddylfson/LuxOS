# LuxOS Beta 2.0

LuxOS with its own icons and names, a status strip you can click, models chosen by card, and updates
from LuxOS's own feed. **A beta:** expect rough edges.

## Download

| File | Size |
|---|---|
| [luxos-beta-2.0-amd64-nvidia.iso](https://git.obsrh.life/api/packages/stephen/generic/luxos/beta-2.0/luxos-beta-2.0-amd64-nvidia.iso) | 4.8 GiB |
| [luxos-beta-2.0-amd64-nvidia.iso.sha256](https://git.obsrh.life/api/packages/stephen/generic/luxos/beta-2.0/luxos-beta-2.0-amd64-nvidia.iso.sha256) | checksum |

SHA-256: (filled in by `build-tools/release.sh prepare beta-2.0`)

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
- **Crane:** stopping a chat frees it in seconds, and a run ends with its last word.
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

- **The first update notice is still signed "pop-system-updater".**
- **The mouse pointer and sounds are still Pop's.** LuxOS's own come later.
- **No ISO for computers without NVIDIA** in this release.
- **A 24 GB card with a 27B model, 160K context and draft-ahead has about 0.5 GB left** for the
  desktop when the screens are on the same card. A smaller context, or `MTP=off`, leaves more.

What comes next: [docs/beta-2-plan.md](https://git.obsrh.life/stephen/LuxOS/src/branch/main/docs/beta-2-plan.md).

# luxos-welcome

LuxOS's welcome tour, help, backups and problem reports, in one window (`luxos-welcome`).

- **The tour** opens once, after COSMIC's first setup (or at the first login after the update that
  brings it). Its pages are the help too: **Help** in the apps opens them at any time.
  `luxos_welcome/pages.py` has their words.
- **Backups** (`luxos-backup`, or the Backups page): the home folder to a drive you choose, as
  folders of plain files named by date, in `LuxOS-backups/USER` on it. Unchanged files are hard
  links to the last backup, so each costs only what changed. Daily if you turn it on: an hourly
  user timer backs up when the last is a day old and the drive is connected, and says so when it
  hasn't been connected for a week. Caches, the bin, Steam games and models are left out;
  `~/.config/luxos/backup-skip` replaces that list. The newest 14 are kept (`luxos-backup keep N`).
- **Report a problem** (`luxos-report`, or its page): a text file in the home folder on how LuxOS is
  here (packages, graphics card, mode, model, failed services, errors since this start), with the
  user and computer names, home folder, network addresses and anything like a password taken out.
  Nothing is sent: people attach it themselves.

Tests: `python3 -m unittest discover -s tests`.

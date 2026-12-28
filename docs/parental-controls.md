# Parental controls (Beta 2.1)

What the user asked for (27 December 2026): a remote lock that locks a child's PC with a parent's
password, and with it screen time, apps and games, a website filter and limits on the AI. Set up in
the installer ("this PC is for a child"), in the Parental controls app at any time, and offered in
Extras (not ticked).

## Decisions

- The child has a **standard account** of their own (not an administrator); the parent is the
  administrator. Controls apply to child accounts only.
- **The parent's password** is its own password, not the parent's login: set once, kept as a scrypt
  hash in `/var/lib/luxos-parental/config.json` (root only).
- **Remote lock** from a phone on the home Wi-Fi (a page served by the child's PC) and from another
  LuxOS PC (the Parental controls app finds it on the network). Not over the internet.
- **Locked** means: COSMIC's own lock screen, which only the parent's password opens; sound muted;
  apps kept running, so nothing is lost.
- **Website filter:** a family DNS service (Cloudflare 1.1.1.3, 1.0.0.3) for the whole PC, browsers
  kept from going around it, plus the parent's own list of blocked sites.
- **AI:** while a child's session is the one in use, the model service runs the family model the
  parent chose (a normal one, not abliterated) with family instructions for Crane; the parent's model
  comes back after. Until a family model is chosen, a child gets no AI.

## How the lock works (proven in the VM on 27 December)

COSMIC's lock screen and its login screen check passwords through PAM (`/etc/pam.d/cosmic-greeter`).
A PAM module, `pam_luxos_parental.so`, goes first:

- the account is not locked by a parent: it steps aside, and the usual password works;
- it is: it asks for **the parent's password** ("Parent's password:"), checks it with the daemon, and
  refuses everything else, the child's own password included.

`loginctl lock-session` brings up COSMIC's lock screen. Killing the lock screen doesn't help:
COSMIC starts it again at once and the screen stays locked (tried as the child, with `kill -9`). The
account step of the same module refuses other ways in while locked (a text console, SSH), and the
daemon locks again if the session is found unlocked while a parent's lock is on.

## Parts

`apps/luxos-parental`:

- `luxos-parental-daemon` (root, system service): the settings, the lock, screen time, apps, the
  website filter and the AI swap; a Unix socket for the app, the PAM module and the CLI; the HTTPS
  page for phones and other LuxOS PCs (port 7380, home network only, self-signed certificate,
  announced over mDNS as `_luxos-parental._tcp`).
- `pam_luxos_parental.so` (C): the lock screen's parent password, and refusing other logins while
  locked or out of time.
- `luxos-parental`: the app (GTK, like Pen tablet) and the CLI.
- The family model: `luxos-model use NAME` (it keeps each model's own settings), no change in
  `ollama`.
- `crane-family-rules.md`: the family rules for a child's Crane chats. The daemon lists the child
  accounts in `/run/luxos-parental/children`; `crane-server` then sets `CRANE_EXTRA_RULES` to the
  rules, and Crane's server adds them to every chat's system prompt (Crane's `extra_rules`).
- `luxos-parental first-start` (autostart): opens the app at an administrator's login until a
  parent's password is set.

Crane for every account (`apps/crane-server`): the user generator `crane-server-port` gives each
account's `crane-server.socket` port 8888 + (uid - 1000), 8888 for the first; `crane-server
--point-apps` (ExecStartPre) writes that address as `server_url` in `~/.config/crane/config.json`
unless the person chose another server. The daemon's AI rules block a child from the model (1234,
11434) and every Crane port (8888-9888), or with the family model running, from everyone's Crane
but their own.

Elsewhere: an Extras entry (`parental-controls`, not ticked), the installer's "This PC is also for a
child" on the account page (`/run/luxos/parental-wanted`, so distinst installs the package; the
parent adds the child's account in the app at first login, and the parent's account isn't allowed
to log in by itself), and the package in the ISO's pool so the installer's choice works offline.

## Stages

1. Daemon, lock, PAM module, CLI, phone page.
2. Screen time: allowed hours each day, a daily limit, warnings at 10, 5 and 1 minutes, extra time
   from the phone.
3. Apps and games: blocked (an ACL on the program, or the Flatpak's folder) or time-limited.
4. Website filter.
5. The AI swap, and Crane for a second account (it showed "Offline" for one in the VM).
6. The app, with other LuxOS PCs.
7. Installer, Extras, ISO; test everything in the VM; Beta 2.1 notes.

## Known limits

- The website filter applies to the whole PC, the parent's account on it too.
- An administrator can switch all of this off: that's the parent, by design.
- A child with physical access could start the PC from a USB stick; a firmware (BIOS) password stops
  that, and the app says so.

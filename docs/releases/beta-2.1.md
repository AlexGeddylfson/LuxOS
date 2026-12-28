# LuxOS Beta 2.1

Poly on the desktop, parental controls, and Crane for every account on a PC. **A beta:** expect rough edges.

## Download

| File | Size |
|---|---|
| [luxos-beta-2.1-amd64-nvidia.iso](https://git.obsrh.life/api/packages/stephen/generic/luxos/beta-2.1/luxos-beta-2.1-amd64-nvidia.iso) | 4.7 GiB |
| [luxos-beta-2.1-amd64-nvidia.iso.sha256](https://git.obsrh.life/api/packages/stephen/generic/luxos/beta-2.1/luxos-beta-2.1-amd64-nvidia.iso.sha256) | checksum |

SHA-256: `77b032dc8741a6dcdfd202094c171581c1508ba3798b42b419d4a86ff164a06f`

**Already on Beta 2?** Update as usual (the Store, or `sudo apt update && sudo apt full-upgrade`).
Poly and Parental controls are in Extras.

## What's new

- **Poly on the desktop:** your home server's Poly in a window of its own, like the phone app.
  Get **Poly** in Extras (580 MB: hearing and voices run on this computer), then press **Super+P**
  or open it from the menu, and sign in to your Poly server.
  - Ask by typing or by voice, or **call** it and just talk. Your past chats are in the sidebar.
  - **Think** (Ctrl+T, on by default): the model thinks before it answers, a little slower and
    much better with tools, like starting a job in Crane.
  - **Agents:** every agent on your Poly server, not only the phone's. Settings → Agents changes
    their name, instructions and voice, adds new ones and deletes your own.
  - **Voices:** Kokoro's, GLaDOS and Marvin, and **voices of your own**: read a short passage aloud
    (or choose a recording) and your Poly server clones the voice. It speaks them, so they sound
    the same on the phone and the web page. Only clone somebody who agrees to it.
  - **Sound:** which microphone and speakers, with a level meter, how loud Poly is, and how long a
    pause ends what you say.
  - "What's on my screen?" looks at the screen only when you ask.
- **Crane's apps sign in:** the terminal app and the desktop app can use a Crane server with
  accounts (on another computer, say): they show its sign-in, and keep a key, never the password.
  The Crane server on your own PC stays without sign-in.
- **Parental controls**, for a child's own account: tick **This PC is also for a child** when
  installing, or choose **Parental controls** in Extras. At the parent's next login the
  **Parental controls** app opens to set a parent's password and add the child's account (a new
  one, or one already there, picked from a list).
  - **A parent's lock**, from a phone on the home Wi-Fi (`https://NAME.local:7380`, with the
    parent's password), from another LuxOS PC (the app finds it on the network), or at the PC. The
    lock screen says **"Locked by a parent"**, with the parent's message if there is one, and opens
    with the parent's password only: not the child's. Nothing running is lost (sound is muted), and
    other ways in (a text console, SSH) are refused until it's unlocked.
  - **Screen time:** the hours each day it may be used and the most minutes a day, with warnings
    10, 5 and 1 minutes before. Extra time from the phone or the app: +30 minutes or +1 hour.
  - **Apps and games** blocked, or a number of minutes a day: a blocked one closes within seconds.
    ComfyUI is blocked for a new child, as it makes pictures of anything.
  - **A website filter:** a family DNS service for the PC, which blocks adult sites, safe search in
    Chrome, and your own list of sites.
  - **AI:** no AI, or a family model you choose (a normal one, not an uncensored one) that runs
    while the child is using the PC, with family rules for Crane; your model comes back after. A
    child's account can't reach your model, even from the browser.
- **Crane works for every account on a PC.** Each account has its own Crane server (the first
  keeps port 8888); a second account showed Crane as offline.

## Fixed from Beta 2

- A second account's Crane said "Offline".

## Tested

Poly: the desktop app in daily use on a LuxOS PC with a Poly server with accounts: typing, voice,
calls, Think, past chats, choosing the microphone and speakers, agents and voices of your own
(cloned on the server, then heard on the PC and the phone). Its screens were also checked in a
test display, and its tests run when the package is built.

Installed in a virtual machine through UEFI from this ISO, with **This PC is also for a child**
ticked; the packages on the ISO checked against those built (`build-tools/check-iso.sh`). On that
install: the parent's account asked for its password at the start (ticking the child box turns off
"Log in by itself"), the Parental controls app opened by itself at the first login, a parent's
password was set and the child's account made in it, the child listed on the login screen, each
account's Crane on its own port (8888 for the parent, 8889 for the child) with the child's AI
blocked, the family rules given to the child's Crane and not the parent's, and a lock from the
phone page's API with a message: the child's password refused at it, the parent's accepted.

Tested earlier on Beta 2 with the same package: killing the lock screen (COSMIC starts it again,
still locked), SSH as the child refused while locked, screen time running out and extra time from
the phone, a blocked app, and the website filter.

## Known issues

- **Poly needs a Poly server** (Polyrhythm): it's the server's Poly, on this computer.
- **Voices of your own need the Poly server set up for them** (`server/voices-setup.sh` in
  Polyrhythm, about 330 MB): until then the app says they aren't. Cloning runs on the server's
  processor, never its graphics card.
- **A child with no AI sees Crane as "Offline"** in the status strip: that's the block.
- **At the parent's first login** the Parental controls app opens beside the welcome tour and the
  first-run setup, so the screen is busy for a moment.
- **The website filter is for the whole PC**, the parent's account on it too, and names only the
  router knows (a printer's, say) don't work while it's on.
- **The family model can't be tried in a virtual machine** (no graphics card): switching models
  for a child is untested on a real PC.
- **A child who can start the PC from a USB stick** gets past all of this. A password for the
  firmware (BIOS or UEFI setup) stops that; the app says so.
- **The phone warns about the page's certificate** the first time: it's the PC's own.
- Not tested: a computer that starts the older way (BIOS), and graphics cards other than NVIDIA.

What comes next: [docs/beta-2-plan.md](https://git.obsrh.life/stephen/LuxOS/src/branch/main/docs/beta-2-plan.md).

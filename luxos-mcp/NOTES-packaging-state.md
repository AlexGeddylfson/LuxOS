# luxos-mcp packaging — state snapshot (for resuming)

## Layout (verified on disk)
- /workspace/LuxOS/luxos-mcp/: NOTES.md, README.md, build-deb.sh, debian/, docs/, luxos_mcp/ (python pkg), setup.py, tests/
  - NOTE: there is also a `luxos-mcp` entry inside the dir — check if it's a stray duplicate of the package or a data dir.
- debian/: changelog, compat, control, copyright, install, rules, source
- Reference packaging (same repo): /workspace/LuxOS/luxos-driver/debian/ has full dh-based set:
  changelog, compat, conffiles, control, copyright, luxos-driver.install, luxos-driver.postinst,
  luxos-driver.service, luxos-driver.upstart, rules, source.

## Environment (verified)
- debhelper: NOT installed (candidate 13.6ubuntu1 via apt, jammy). dh-python: NOT installed (candidate 5.20220403).
- No .deb files exist anywhere under /workspace/LuxOS yet.
- Git remote: https://git.obsrh.life/stephen/LuxOS.git

## distro-config location — UNRESOLVED
- "distro-config" is referenced in LuxOS/README.md, MCP_PLAN.md, ARCHITECTURE.md (grep -l matched those).
- No local dir named distro-config under /workspace. /workspace/LuxOS/iso/ contains a buildchain-based ISO builder:
  CODE_OF_CONDUCT.md CONTRIBUTING.md LICENSE.md Makefile README.md buildchain.json buildchain.sh config data deps.sh mk scripts
- NEXT ACTION: grep MCP_PLAN.md + LuxOS/README.md for the distro-config repo URL / how packages get into the ISO, and check iso/mk/*.mk (esp. 24.04.mk) to see where package lists live. The checklist says "Wire luxos-mcp into distro-config ISO package list (24.04.mk)" — so likely either a separate repo on git.obsrh.life OR the mk/ dir in LuxOS/iso IS the config.

## Known issues to fix
1. debian/install reportedly has a bogus `__init__.py` line (from earlier session) — verify and remove.
2. Verify control/rules/changelog consistency (package name, version, arch: all).
3. Build .deb. Options:
   a. apt-get install debhelper dh-python then dpkg-buildpackage (needs user OK for package install per rules), OR
   b. hand-stage the tree + `dpkg-deb --build` — no new deps needed; build-deb.sh may already do this. CHECK build-deb.sh first.
4. Verify with `dpkg-deb -I/-c`, optionally lintian if available (probably not installed).

## Immediate next commands (one shot)
- cat debian/install debian/control debian/rules debian/changelog debian/compat debian/source build-deb.sh setup.py
- grep -n 'distro-config' /workspace/LuxOS/MCP_PLAN.md /workspace/LuxOS/README.md | head -30
- ls LuxOS/iso/mk/ && grep -rn 'luxos-driver\|package' LuxOS/iso/mk/*.mk | head -40


## State checkpoint (item 6: Packaging + ISO inclusion)

Done so far this session:
- debian/{control,install,rules,changelog} written.
- build-deb.sh in place (dpkg-buildpackage --build=binary -us -uc -b; moves .deb to parent dir).
- .deb BUILT and present at /workspace/LuxOS/luxos-mcp_1.0.0-1-all.deb — contents NOT yet verified with dpkg-deb -c/-I.
- iso/config/luxos/24.04.mk line 42: `luxos-mcp` already added to DISTRO_PKGS (comment: "local .deb - must be present in the ISO package pool").

Still to do for item 6:
1. Verify .deb contents: dpkg-deb -I and dpkg-deb -c on luxos-mcp_1.0.0-1-all.deb (check control fields, file list, no stale files).
2. Confirm the ISO build actually installs a LOCAL .deb — check iso/mk/chroot.mk (~lines 150-240) for how other LuxOS local packages (e.g. luxos-driver / luxos-power.conf at line 174-175) get into the chroot, and follow that pattern so `luxos-mcp` in DISTRO_PKGS resolves during image build (local deb must be copied into chroot + dpkg -i'd, or placed in pool).
3. If a mechanism is missing, add it to iso/mk/chroot.mk (copy .deb into chroot, install via dpkg -i inside the chroot step) — do NOT rely on apt resolving a file that isn't in any repo.
4. Mark sub-items done; todo_update("6", "completed").

Key facts:
- LuxOS ISO build = Pop!_OS iso-builder fork (iso/mk/{chroot.mk,germinate.mk,...}, iso/scripts/chroot.sh). chroot.sh installs $INSTALL (POOL_PKGS), downloads MAIN_POOL/RESTRICTED_POOL via apt-get download.
- germinate.mk references ppa.launchpad.net/luxos/pop/ubuntu as a LuxOS PPA — if luxos-mcp is published there, DISTRO_PKGS entry resolves; otherwise local-deb install path needed.

#!/usr/bin/env bash
# Builds LuxOS's own packages, and the apps it comes with, into a package repository for the ISO
# build to install from. Run it in the build container:
#
#   build-tools/env.sh build-tools/build-packages.sh            all of them
#   build-tools/env.sh build-tools/build-packages.sh installer  only some
#
# Sources are copied first, so nothing is written into the source tree. Results
# are in /out/repo, which is ~/.cache/luxos-build/out/repo outside.
set -euo pipefail

WORK=/out/work REPO=/out/repo LOGS=/out/logs
ALL=(luxos-settings luxos-icons plymouth-theme grub-theme gtk-theme luxos-driver luxos-mcp distinst installer oracle
     prebuilt pinta luxos-looks luxos-welcome signed luxos-webapps 
     dotool luxos-remote luxos-pen ollama crane-tui crane-desktop
     crane-server luxos-crane luxos-extras luxos-safety luxos-parental luxos-poly)
mkdir -p "$WORK" "$REPO" "$LOGS"
export DEBIAN_FRONTEND=noninteractive DEB_BUILD_OPTIONS="${DEB_BUILD_OPTIONS:-}" CARGO_HOME=/out/cargo RUSTUP_HOME=/out/rustup

collect() { # package names to replace, then the folder with the new ones
  local name; for name in $(for f in "$1"/*.deb; do dpkg-deb -f "$f" Package; done); do rm -f "$REPO/${name}"_*.deb; done
  mv "$1"/*.deb "$REPO/"
}

# Packages in apps/ can have a file "sources", with hashes and addresses to
# download into dl/; "deb", the same for packages that are used as they are;
# and "checkout", the repository to put in checkout.d/.
download() { # the file that lists them
  local sum url file
  mkdir dl
  mkdir -p /out/dl     # the downloads kept between builds; a first build has none yet
  while read -r sum url; do
    file="/out/dl/${url##*/}"
    if [ ! -f "$file" ]; then curl -fsSL "$url" -o "$file.part"; mv "$file.part" "$file"; fi
    echo "$sum  $file" | sha256sum -c
    ln -s "$file" dl/
  done < "$1"
}

prepare_app() {
  local file
  if [ -f sources ]; then download sources; fi
  if [ -f checkout ]; then
    mkdir checkout.d
    file="/crane/$(cat checkout)"
    [ -d "$file/.git" ] || { echo "No $(cat checkout) source. Set LUXOS_CRANE_SRC." >&2; return 1; }
    # What's committed, not whatever is being worked on.
    git -c safe.directory='*' -C "$file" archive HEAD | tar -x -C checkout.d
    git -c safe.directory='*' -C "$file" log -1 --format="$(cat checkout) %h %s"
    stamp_checkout "$file" "$(cat checkout)"
  fi
}

# The checkout's commit goes into the version, so that a change in it alone makes a new version
# for the feed: 0.1.0+luxos6 becomes 0.1.0+luxos6+git202612241530.84bef6c (the commit's time in
# UTC first, so versions grow with time; hashes alone don't sort). Only in the work copy.
stamp_checkout() { # the repository, its name
  local base stamp short subject package
  base="$(dpkg-parsechangelog -S Version)" package="$(dpkg-parsechangelog -S Source)"
  case "$base" in *+git*) return ;; esac
  stamp="$(TZ=UTC git -c safe.directory='*' -C "$1" log -1 --date=format-local:%Y%m%d%H%M --format=%cd)"
  short="$(git -c safe.directory='*' -C "$1" log -1 --format=%h)"
  subject="$(git -c safe.directory='*' -C "$1" log -1 --format=%s)"
  { printf '%s (%s+git%s.%s) noble; urgency=medium\n\n  * Built from %s %s: %s\n\n -- LuxOS Team <lux@obsrh.life>  %s\n\n' \
      "$package" "$base" "$stamp" "$short" "$2" "$short" "$subject" "$(date -R)"; cat debian/changelog; } > debian/changelog.new
  mv debian/changelog.new debian/changelog
  echo "version $base+git$stamp.$short"
}

build_source() {
  local dir="$WORK/$1/src" from="$1"
  if [ -d "/src/apps/$1" ]; then from="apps/$1"; fi
  rm -rf "${WORK:?}/$1"; mkdir -p "$dir"
  (cd /src && git ls-files -z --cached --others --exclude-standard --deduplicate -- "$from" | while IFS= read -r -d "" f; do if [ -e "$f" ]; then printf "%s\0" "$f"; fi; done) | rsync -a --from0 --files-from=- /src/ "$WORK/$1/all/"
  mv "$WORK/$1/all/$from"/* "$dir/"
  cd "$dir"
  if [ -f deb ]; then
    download deb
    mkdir debs; cp -L dl/*.deb debs/
    collect debs
    return
  fi
  prepare_app
  if [ "$1" = installer ]; then
    # It links to the libdistinst from here, not Pop's.
    apt-get install -y -q --allow-downgrades "$REPO"/libdistinst_*.deb "$REPO"/libdistinst-dev_*.deb
  fi
  # The toolchain is already in the container, some of it (Rust) not as packages.
  (dpkg-buildpackage -b -us -uc -d)
  # luxos-mcp's rules don't use debhelper, and name the file without an underscore.
  collect "$WORK/$1"
}

build_oracle() {
  [ -f /oracle/build.sh ] || { echo "No Oracle source. Set LUXOS_ORACLE_SRC." >&2; return 1; }
  rm -rf "$WORK/oracle"; mkdir -p "$WORK/oracle/src"
  # The commit build-tools/oracle-commit names, so each LuxOS commit says which Oracle it ships.
  local commit; commit="$(cat /src/build-tools/oracle-commit)"
  git -c safe.directory='*' -C /oracle cat-file -e "$commit^{commit}" 2>/dev/null || {
    echo "Oracle $commit is not in the Oracle checkout: pull it." >&2; return 1; }
  git -c safe.directory='*' -C /oracle archive "$commit" | tar -x -C "$WORK/oracle/src"
  git -c safe.directory='*' -C /oracle log -1 --format='Oracle %h %s' "$commit"
  ORACLE_BUILD_DIR="$WORK/oracle/build" NUGET_PACKAGES=/out/nuget "$WORK/oracle/src/build.sh" linux-x64
  mkdir "$WORK/oracle/debs"; mv "$WORK/oracle/build"/oracle_*.deb "$WORK/oracle/debs/"
  collect "$WORK/oracle/debs"
}

index() {
  cd "$REPO"
  apt-ftparchive packages . > Packages
  apt-ftparchive -o APT::FTPArchive::Release::Origin=LuxOS -o APT::FTPArchive::Release::Label=LuxOS release . > Release.new
  mv Release.new Release
}

git config --global --get-all safe.directory | grep -qx /src || git config --global --add safe.directory /src
build() {
  # A subshell with its own "set -e", which testing its result would switch off.
  set +e
  ( set -e; if [ "$1" = oracle ]; then build_oracle; else build_source "$1"; fi ) > "$LOGS/$1.log" 2>&1
  local status=$?; set -e
  echo "$status" > "$LOGS/$1.status"
  if [ $status -eq 0 ]; then echo "== $1: built"
  else echo "== $1: FAILED; the end of $LOGS/$1.log:"; tail -25 "$LOGS/$1.log"; fi
}

names=("${@:-${ALL[@]}}")
rm -f "$LOGS"/*.status
# All at once, except the installer, which needs distinst.
for name in "${names[@]}"; do if [ "$name" != installer ]; then build "$name" & fi; done
wait
if [[ " ${names[*]} " == *" installer "* ]]; then build installer; fi
failed=(); for name in "${names[@]}"; do if [ "$(cat "$LOGS/$name.status")" != 0 ]; then failed+=("$name"); fi; done
index
echo; grep -E '^(Package|Version):' Packages | paste - - | sed 's/Package: //; s/Version: //' | column -t
if [ ${#failed[@]} -gt 0 ]; then echo "Failed: ${failed[*]}" >&2; exit 1; fi

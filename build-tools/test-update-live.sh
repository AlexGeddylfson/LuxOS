#!/bin/bash
# Tests the update on this computer with the packages just built, served the way the feed serves them,
# before they're published. It updates only LuxOS's own packages (not Ubuntu's or Pop's), keeps your
# changed settings files (model.conf among them), and checks the model, the settings and the packages
# after. Run it with sudo:   sudo build-tools/test-update-live.sh
#
#   sudo build-tools/test-update-live.sh --feed
#                      the same, from LuxOS's real feed on Gitea instead (after publish.sh): what every
#                      computer with LuxOS gets. Nothing is served from here; the feed's own settings
#                      (/etc/apt/sources.list.d/luxos.sources, its key and its pin) are what's tested.
# A copy of /etc/luxos and /etc/crane and the list of versions before go in ~/luxos-update-test-TIME.
set -euo pipefail
FEED=; [ "${1:-}" != --feed ] || FEED=1
[ "$(id -u)" = 0 ] || { echo "Run it with sudo." >&2; exit 1; }
WHO="${SUDO_USER:?Run it with sudo from your own account.}"
HOME_OF="$(getent passwd "$WHO" | cut -d: -f6)"
REPO="${REPO:-$HOME_OF/.cache/luxos-build/out/repo}"
PORT=8765
LIST=/etc/apt/sources.list.d/luxos-update-test.list
PIN=/etc/apt/preferences.d/luxos-update-test
BACKUP="$HOME_OF/luxos-update-test-$(date +%Y%m%d-%H%M%S)"
[ -n "$FEED" ] || [ -f "$REPO/Packages" ] || { echo "No packages built in $REPO." >&2; exit 1; }

say() { printf '\n== %s\n' "$*"; }
server=
cleanup() {
  [ -z "$server" ] || kill "$server" 2>/dev/null || true
  rm -f "$LIST" "$PIN" /var/lib/apt/lists/127.0.0.1:${PORT}_* 2>/dev/null || true
}
trap cleanup EXIT

say "Before: a copy of the settings, in $BACKUP"
install -d -o "$WHO" "$BACKUP"
cp -a /etc/luxos /etc/crane "$BACKUP/" 2>/dev/null || true
dpkg-query -W > "$BACKUP/versions-before.txt"
model_sum="$(md5sum < /etc/luxos/model.conf)"
model_was="$(systemctl is-active luxos-model || true)"
echo "Model service: $model_was"

if [ -n "$FEED" ]; then
  say "Reading LuxOS's feed"
  grep -qx 'Enabled: yes' /etc/apt/sources.list.d/luxos.sources || { echo "The feed is turned off (luxos-updates on)." >&2; exit 1; }
  apt-get update -qq
  # Installed packages whose candidate now comes from the feed and is newer.
  mapfile -t names < <(dpkg-query -W -f='${Package} ${Version}\n' | while read -r name have; do
    policy="$(apt-cache policy "$name" 2>/dev/null)"
    cand="$(awk '/Candidate:/{print $2}' <<< "$policy")"
    [ -n "$cand" ] && [ "$cand" != "(none)" ] && dpkg --compare-versions "$cand" gt "$have" || continue
    # The candidate's lines in the version table: "     VERSION PRIORITY", then where it comes from.
    awk -v v="$cand" '$1 == v || ($1 == "***" && $2 == v) {on = 1; next} on && /^        / {print; next} {on = 0}' \
      <<< "$policy" | grep -q "git.obsrh.life" && echo "$name"
  done | sort -u)
else
say "Serving the built packages on 127.0.0.1:$PORT, as the feed would"
python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$REPO" >/dev/null 2>&1 &
server=$!
sleep 1
echo "deb [trusted=yes] http://127.0.0.1:$PORT ./" > "$LIST"
# The feed is pinned at 999; this stands in for it, so it gets the same, or apt keeps the feed's
# older versions of what's on both (crane-tui, luxos-safety...). Equal: the newer version wins.
printf 'Package: *\nPin: origin 127.0.0.1\nPin-Priority: 999\n' > "$PIN"
apt-get update -qq -o Dir::Etc::sourcelist="$LIST" -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0

# LuxOS's packages that are installed here and have a newer version built.
mapfile -t names < <(awk '/^Package:/{p=$2} /^Version:/{print p, $2}' "$REPO/Packages" | while read -r name version; do
  have="$(dpkg-query -W -f='${Version}' "$name" 2>/dev/null || true)"
  [ -n "$have" ] && dpkg --compare-versions "$version" gt "$have" && echo "$name"
done | sort -u)
fi
[ "${#names[@]}" -gt 0 ] || { echo "Everything is up to date already."; exit 0; }

say "What it would do"
apt-get install -s -o Dpkg::Options::=--force-confold "${names[@]}" | grep -E '^(Inst|Remv)' || true
if apt-get install -s "${names[@]}" | grep -q '^Remv'; then
  echo "It would remove packages: stopping here." >&2; exit 1
fi
read -r -p $'\nGo ahead? [y/N] ' answer
[[ "$answer" =~ ^[Yy] ]] || { echo "Nothing changed."; exit 0; }

say "Updating"
DEBIAN_FRONTEND=noninteractive apt-get install -y -o Dpkg::Options::=--force-confold "${names[@]}"
dpkg-query -W > "$BACKUP/versions-after.txt"
chown "$WHO" "$BACKUP"/versions-*.txt

say "Checks"
ok=0
check() { if eval "$2"; then echo "ok    $1"; else echo "FAIL  $1"; ok=1; fi; }
check "dpkg has nothing half-done" '[ -z "$(dpkg --audit)" ]'
check "model.conf is as it was" '[ "$(md5sum < /etc/luxos/model.conf)" = "$model_sum" ]'
check "the model service is as it was ($model_was)" '[ "$(systemctl is-active luxos-model || true)" = "$model_was" ]'
if [ "$model_was" = active ]; then
  port="$(. /etc/luxos/model.conf; echo "${PORT:-1234}")"
  check "the model answers" 'curl --noproxy "*" -sf -m 5 "http://127.0.0.1:$port/health" >/dev/null'
fi
check "ollama runs" 'systemctl is-active --quiet ollama'
check "the feed pin is in place (999: no downgrades)" 'grep -q "Pin-Priority: 999" /etc/apt/preferences.d/luxos-settings'
check "LuxOS's icons are installed" '[ "$(dpkg-query -W -f="\${Status}" luxos-icons 2>/dev/null)" = "install ok installed" ]'
check "plain app names are in place" '[ "$(grep -m1 "^Name=" /usr/share/applications/com.system76.CosmicTerm.desktop)" = Name=Terminal ]'
check "luxos-model list works" 'luxos-model list >/dev/null'
check "luxos-mode works" 'luxos-mode >/dev/null'
say "Versions: before → after"
diff <(sort "$BACKUP/versions-before.txt") <(sort "$BACKUP/versions-after.txt") | awk '/^</{b[$2]=$3} /^>/{a[$2]=$3} END {for (p in a) printf "%-24s %s → %s\n", p, (p in b ? b[p] : "(new)"), a[p]}' | sort
echo
[ "$ok" = 0 ] && echo "All checks passed." || echo "Some checks failed: the settings from before are in $BACKUP."
exit "$ok"

#!/usr/bin/env bash
# Uploads the packages that build-packages.sh made, so that computers with LuxOS get them as updates.
# A package is only uploaded when its version isn't there yet: change debian/changelog first.
#
#   build-tools/publish.sh          all that are new
#   build-tools/publish.sh NAME...  only these
#   build-tools/publish.sh --list   what would be uploaded
#
# It asks for a Gitea access token with the permission "package: read and write", made on
# https://git.obsrh.life/user/settings/applications: from GITEA_TOKEN, or the first line of
# ~/gitea-token.txt (chmod 600; LUXOS_TOKEN_FILE names another), or it asks.
set -euo pipefail
OWNER="${LUXOS_OWNER:-stephen}" SITE="${LUXOS_SITE:-https://git.obsrh.life}" DIST=noble
BASE="$SITE/api/packages/$OWNER/debian" REPO="${LUXOS_BUILD:-$HOME/.cache/luxos-build}/out/repo"
list=; [ "${1:-}" != --list ] || { list=1; shift; }
# Two lists: packages for amd64, and those for any architecture ("all").
there="$(for arch in amd64 all; do curl -fsS "$BASE/dists/$DIST/main/binary-$arch/Packages" 2>/dev/null || true; echo; done)"
new=()
while read -r name version file; do
    case "$name" in gh|*-dev) continue ;; esac  # gh has a source of its own
    [ $# = 0 ] || [[ " $* " == *" $name "* ]] || continue
    grep -A9 -x "Package: $name" <<< "$there" | grep -qxF "Version: $version" || new+=("$name $version $file")
done < <(awk '/^Package:/{n=$2} /^Version:/{v=$2} /^Filename:/{f=$2} /^$/{if(n)print n,v,f; n=""} END{if(n)print n,v,f}' "$REPO/Packages")
[ ${#new[@]} -gt 0 ] || { echo "Everything is there already."; exit; }
printf '%s\n' "${new[@]}" | cut -d' ' -f1,2
[ -z "$list" ] || exit 0
. "$(dirname "$0")/token.sh"; gitea_token
for one in "${new[@]}"; do
    file="$REPO/$(basename "${one##* }")"
    echo "== ${one%% *}"
    # The token goes in through a file descriptor, so that it isn't in the list of processes.
    curl -fS --progress-bar -o /dev/null -K <(printf 'header = "Authorization: token %s"\n' "$GITEA_TOKEN") \
        --upload-file "$file" "$BASE/pool/$DIST/main/upload"
done

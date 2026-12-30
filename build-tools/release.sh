#!/usr/bin/env bash
# Releases LuxOS. TAG is like luxos-27; docs/releases/TAG.md is its notes, whose first line
# ("# LuxOS 27") is the release's name. Two ISOs: one with NVIDIA's driver, one without (for laptops
# and computers with other graphics). Both are built to the same place, so each is taken in turn:
#
#   build-tools/env.sh build-tools/build-iso.sh clean && build-tools/env.sh build-tools/build-iso.sh NVIDIA=1
#   build-tools/release.sh take TAG nvidia   checks the ISO just built and moves it into the release folder
#   build-tools/env.sh build-tools/build-iso.sh clean && build-tools/env.sh build-tools/build-iso.sh
#   build-tools/release.sh take TAG plain
#   build-tools/release.sh prepare TAG   on this computer only: checks, the checksums, and the tag.
#                                        Nothing goes online.
#   build-tools/release.sh publish TAG   pushes main and the tag, uploads the ISOs and the packages,
#                                        and makes the release page. Asks for a Gitea token.
#
# The token needs "repository: read and write" and "package: read and write" (made at
# SITE/user/settings/applications). It comes from GITEA_TOKEN, or the first line of ~/gitea-token.txt
# (chmod 600), or it's asked for (build-tools/token.sh), and is given to curl and git through a file
# descriptor and a helper: never on a command line, and never written anywhere by this. Both steps are safe to run again: what's done already is skipped.
#
#   LUXOS_SITE (https://git.obsrh.life), LUXOS_OWNER (stephen), LUXOS_DIRECT: Gitea's own address on
#   the home network for the ISO (http://192.168.1.112:3000), since Apache stops waiting after 60 s.
set -euo pipefail
STEP="${1:-}" TAG="${2:-}" KIND="${3:-}"
SITE="${LUXOS_SITE:-https://git.obsrh.life}" OWNER="${LUXOS_OWNER:-stephen}" REPO=LuxOS
DIRECT_SITE="${LUXOS_DIRECT:-http://192.168.1.112:3000}"
LUX="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="${LUXOS_BUILD:-$HOME/.cache/luxos-build}"
REL="$BUILD/release" BUILT="$BUILD/iso/luxos/24.04/amd64/luxos_24.04_amd64.iso"
BASE="luxos-${TAG#luxos-}-amd64"       # luxos-27 → luxos-27-amd64, beta-2.1 → luxos-beta-2.1-amd64
iso_of() { [ "$1" = nvidia ] && echo "$BASE-nvidia.iso" || echo "$BASE.iso"; }
KINDS="nvidia plain"
NOTES="$LUX/docs/releases/$TAG.md"
GENERIC="$SITE/api/packages/$OWNER/generic/luxos/$TAG"
stop() { echo; echo "STOPPED: $*" >&2; exit 1; }

[[ "$STEP" =~ ^(take|prepare|publish)$ ]] && [[ "$TAG" =~ ^[a-z]+-[0-9][0-9.]*$ ]] \
    && { [ "$STEP" != take ] || [[ "$KIND" =~ ^(nvidia|plain)$ ]]; } || {
    sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
[ -f "$NOTES" ] || stop "no release notes: write $NOTES first (its first line is the name)"
NAME=$(head -1 "$NOTES" | sed 's/^# *//')

take() {
    local iso; iso=$(iso_of "$KIND")
    echo "== $NAME ($TAG): the ISO $iso"
    [ -f "$BUILT" ] || stop "no ISO: build it first (see the top of this script)"
    # Its name says whether it has NVIDIA's driver (Beta 2.1's "nvidia" ISO was once built without it).
    echo "== NVIDIA's driver in the ISO"
    if bsdtar -xOf "$BUILT" casper_luxos_24.04_amd64/filesystem.manifest | grep -q '^nvidia-driver-'; then
        [ "$KIND" = nvidia ] || stop "this ISO has NVIDIA's driver: build-iso.sh clean, then build-iso.sh without NVIDIA=1"
        echo "   $(bsdtar -xOf "$BUILT" casper_luxos_24.04_amd64/filesystem.manifest | grep -m1 '^nvidia-driver-' | tr '\t' ' ')"
    else
        [ "$KIND" = plain ] || stop "the ISO has no NVIDIA driver: build-iso.sh clean, then build-iso.sh NVIDIA=1"
        echo "   none, as it should be"
    fi
    echo "== The ISO's packages against the ones built"
    "$LUX/build-tools/check-iso.sh" "$BUILT" | tail -4 || stop "the ISO is older than the packages: rebuild it"
    mkdir -p "$REL"
    [ ! -e "$REL/$iso" ] || [ "$REL/$iso" -ef "$BUILT" ] || rm -f "$REL/$iso" "$REL/$iso.sha256"
    # Moved, not linked: the next build writes the same place.
    mv "$BUILT" "$REL/$iso"
    (cd "$REL" && sha256sum "$iso" > "$iso.sha256")
    echo "   $REL/$iso, $(numfmt --to=iec --suffix=B "$(stat -c %s "$REL/$iso")")"
    echo "   SHA-256 $(cut -d' ' -f1 "$REL/$iso.sha256")"
}

prepare() {
    echo "== $NAME ($TAG)"
    [ "$(git -C "$LUX" branch --show-current)" = main ] || stop "not on the branch main"
    [ -z "$(git -C "$LUX" status --porcelain --untracked-files=no)" ] || stop "there are changes not committed"
    local k iso missing=0
    for k in $KINDS; do
        iso=$(iso_of "$k")
        [ -f "$REL/$iso" ] && [ -f "$REL/$iso.sha256" ] || stop "no $REL/$iso: build it and run: release.sh take $TAG $k"
        (cd "$REL" && sha256sum -c --quiet "$iso.sha256") || stop "$iso doesn't match its checksum"
        echo "   $iso, $(numfmt --to=iec --suffix=B "$(stat -c %s "$REL/$iso")"), SHA-256 $(cut -d' ' -f1 "$REL/$iso.sha256")"
        grep -q "$(cut -d' ' -f1 "$REL/$iso.sha256")" "$NOTES" || { echo "   (put this checksum in $NOTES)"; missing=1; }
    done

    echo "== The tag"
    if git -C "$LUX" rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
        [ "$(git -C "$LUX" rev-parse "$TAG^{commit}")" = "$(git -C "$LUX" rev-parse HEAD)" ] \
            || stop "the tag $TAG is on another commit"
        echo "   $TAG is here already"
    else
        [ $missing = 0 ] || stop "the notes don't have the checksums yet: add them, commit, and run prepare again"
        git -C "$LUX" tag -a "$TAG" -m "$NAME"
        echo "   $TAG made"
    fi
    echo
    echo "Ready. To publish: build-tools/release.sh publish $TAG"
}

publish() {
    local k
    for k in $KINDS; do
        [ -f "$REL/$(iso_of $k)" ] && [ -f "$REL/$(iso_of $k).sha256" ] || stop "run take and prepare first"
        (cd "$REL" && sha256sum -c --quiet "$(iso_of $k).sha256") || stop "$(iso_of $k) doesn't match its checksum"
    done
    git -C "$LUX" rev-parse -q --verify "refs/tags/$TAG" >/dev/null || stop "no tag $TAG: run prepare first"

    . "$(dirname "$0")/token.sh"; gitea_token
    auth() { printf 'header = "Authorization: token %s"\n' "$GITEA_TOKEN"; }
    api() { # METHOD PATH [JSON]: prints the body; the HTTP code goes in $code
        local out; out=$(mktemp)
        code=$(curl -sS -o "$out" -w '%{http_code}' -K <(auth) -X "$1" -H 'Content-Type: application/json' \
            ${3:+--data-binary "$3"} "$SITE/api/v1$2") || code=000
        cat "$out"; rm -f "$out"
    }
    # A wrong token gets 401 here; this needs no "user" scope.
    api GET "/repos/$OWNER/$REPO" >/dev/null; [ "$code" = 200 ] || stop "Gitea didn't accept the token (HTTP $code)"

    echo "== 1. Push main and $TAG"
    ASK=$(mktemp -d); trap 'rm -rf "$ASK"' EXIT
    printf '#!/bin/sh\ncase "$1" in Username*) echo %s ;; *) printf "%%s\\n" "$GITEA_TOKEN" ;; esac\n' "$OWNER" > "$ASK/ask"
    chmod 700 "$ASK/ask"
    push() { GIT_ASKPASS="$ASK/ask" GIT_TERMINAL_PROMPT=0 git -C "$LUX" -c credential.helper= push origin "$@"; }
    [ "$(git -C "$LUX" branch --show-current)" = main ] || stop "not on the branch main"
    push main || stop "push main"
    push "refs/tags/$TAG" || stop "push the tag"

    echo "== 2. The ISOs and their checksums, as a Gitea package"
    remote_size() { curl -s -r 0-0 -D - -o /dev/null "$GENERIC/$1" | tr -d '\r' | awk -F/ 'tolower($0) ~ /^content-range: bytes/ {print $NF}'; }
    upload() { # FILE [ADDRESS]
        local name to got; name=$(basename "$1") to="${2:-$GENERIC}"
        if [ "$(remote_size "$name")" = "$(stat -c %s "$1")" ]; then echo "   $name: there already"; return 0; fi
        echo "   $name"
        got=$(curl -fS --progress-bar -o /dev/null -w '%{http_code}' -K <(auth) --upload-file "$1" "$to/$name") || got=fail
        [ "$got" = 201 ] || [ "$got" = 200 ]
    }
    for k in $KINDS; do
        ISO=$(iso_of $k)
        upload "$REL/$ISO.sha256" || stop "upload the checksum of $ISO"
        if ! upload "$REL/$ISO" "$DIRECT_SITE/api/packages/$OWNER/generic/luxos/$TAG"; then
            sleep 20   # Gitea may still be storing it
            [ "$(remote_size "$ISO")" = "$(stat -c %s "$REL/$ISO")" ] || stop "$ISO didn't upload. Gitea needs about
twice its size free while storing it: look at its disk and its log (journalctl -u gitea), then run this again."
        fi
        [ "$(remote_size "$ISO")" = "$(stat -c %s "$REL/$ISO")" ] || stop "$ISO on Gitea isn't the whole ISO"
        echo "   checked: the whole of $ISO is there"
    done

    echo "== 3. The release page"
    api GET "/repos/$OWNER/$REPO/releases/tags/$TAG" >/dev/null
    if [ "$code" = 200 ]; then
        echo "   there already"
    else
        local json
        json=$(python3 -c 'import json,sys; t=open(sys.argv[1]).read().split("\n",2); print(json.dumps({"tag_name":sys.argv[2],"name":sys.argv[3],"body":t[2] if len(t)>2 else "","draft":False,"prerelease":sys.argv[2].startswith(("beta","alpha","rc"))}))' "$NOTES" "$TAG" "$NAME")
        api POST "/repos/$OWNER/$REPO/releases" "$json" >/dev/null
        [ "$code" = 201 ] || stop "make the release page (HTTP $code)"
        echo "   made"
    fi

    echo "== 4. LuxOS's packages, for installed computers' updates"
    "$LUX/build-tools/publish.sh" || stop "upload the packages"

    echo
    echo "Done: $SITE/$OWNER/$REPO/releases/tag/$TAG"
}

"$STEP"

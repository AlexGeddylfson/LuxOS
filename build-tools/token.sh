# Sourced by publish.sh and release.sh: puts the Gitea access token in GITEA_TOKEN.
#
# From, in order: GITEA_TOKEN if set; the file LUXOS_TOKEN_FILE (default ~/gitea-token.txt), its first
# line; else it asks. The file must be yours alone (chmod 600): one others can read is refused. The
# token is never printed, and goes to curl and git through file descriptors, not the command line.
gitea_token() {
    [ -z "${GITEA_TOKEN:-}" ] || return 0
    local file="${LUXOS_TOKEN_FILE:-$HOME/gitea-token.txt}" mode owner
    if [ -f "$file" ]; then
        mode="$(stat -c %a "$file")" owner="$(stat -c %u "$file")"
        if [ "$owner" != "$(id -u)" ] || [ $((8#$mode & 077)) != 0 ]; then
            echo "$file can be read by others: run  chmod 600 $file  and try again." >&2
            return 1
        fi
        IFS= read -r GITEA_TOKEN < "$file" || true
        GITEA_TOKEN="${GITEA_TOKEN//[[:space:]]/}"
        [ -n "$GITEA_TOKEN" ] || { echo "$file is empty." >&2; return 1; }
        echo "Using the token in $file."
    else
        read -rsp "Gitea token (or put it in $file): " GITEA_TOKEN; echo
    fi
    export GITEA_TOKEN
}

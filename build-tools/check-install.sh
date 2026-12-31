#!/bin/sh
# The install check: run on a computer just installed from a release ISO, after the first login, so
# every release gets the same checks. As root it checks every person logged in; as one of them, that
# person only. Prints each check with ok or FAILED; exits 1 if any
# failed.
#
#   sh check-install.sh nvidia|plain     which ISO it was installed from (sudo: every person)
#
# From this computer to a test VM made by build-tools/boot-iso.py --ssh PORT:
#   scp -P PORT build-tools/check-install.sh USER@localhost: && ssh -p PORT USER@localhost sudo sh check-install.sh plain
KIND="${1:-}"
case "$KIND" in nvidia|plain) ;; *) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;; esac
bad=0
check() { # NAME, then a command: ok when it succeeds
    name=$1; shift
    if out=$("$@" 2>&1); then printf 'ok      %s\n' "$name"; else printf 'FAILED  %s\n' "$name"; bad=1; fi
    [ -n "$out" ] && printf '        %s\n' "$(printf '%s' "$out" | head -5 | sed '2,$s/^/        /')"
    return 0
}

check "LuxOS 27" grep -m1 '^PRETTY_NAME=.*27' /etc/os-release
if [ "$KIND" = nvidia ]; then
    check "NVIDIA's driver installed" sh -c "dpkg-query -W -f '\${Package} \${Version}\n' 'nvidia-driver-*' 2>/dev/null | grep ."
else
    check "no NVIDIA driver" sh -c "! dpkg-query -W -f '\${Package} \${db:Status-Abbrev}\n' 'nvidia-driver-*' 2>/dev/null | grep ' ii'"
fi
check "no failed services" sh -c 'f=$(systemctl --failed --no-legend --plain | cut -d" " -f1); [ -z "$f" ] || { echo "$f"; false; }'
check "a first snapshot" sh -c 'luxos-snapshot list --json | python3 -c "import json,sys; s=json.load(sys.stdin)[\"snapshots\"]; print(len(s), \"snapshot(s):\", \", \".join(x.get(\"name\",\"?\") for x in s)); sys.exit(not s)"'
if [ -d /sys/firmware/efi ]; then
    check "start menu: go back to a snapshot (systemd-boot)" sh -c 'bootctl list --no-pager 2>/dev/null | grep -i "snapshot" || cat /sys/firmware/efi/efivars/LoaderEntries-* 2>/dev/null | tr -d "\0" | grep -ao "luxos-rescue.conf"'
else
    check "start menu: go back to a snapshot (GRUB)" sh -c 'grep -m1 -i "go back to a snapshot" /boot/grub/grub.cfg 2>/dev/null || { [ ! -r /boot/grub/grub.cfg ] && [ -x /etc/grub.d/42_luxos_rescue ] && echo "/etc/grub.d/42_luxos_rescue (grub.cfg needs root to read)"; }'
fi
check "the update feed" sh -c 'grep -rhs "obsrh.life" /etc/apt/sources.list.d/ | head -1 | grep .'
check "LuxOS's packages all installed" sh -c '! dpkg -l "luxos-*" | grep -E "^(iU|iF|iH|.R)"'

# Each person logged in: the screen reader off (it talked at the first login once), and Crane running.
for run in /run/user/*; do
    uid=${run##*/}; [ "$uid" -ge 1000 ] 2>/dev/null || continue
    [ "$(id -u)" = 0 ] || [ "$uid" = "$(id -u)" ] || continue
    who=$(id -nu "$uid" 2>/dev/null) || continue
    bus="unix:path=$run/bus"; [ -S "$run/bus" ] || continue
    as=; [ "$(id -u)" = 0 ] && as="runuser -u $who --"
    check "$who: screen reader off" sh -c "! pgrep -u $uid -x orca >/dev/null && ! $as env DBUS_SESSION_BUS_ADDRESS=$bus gdbus call --session --dest org.a11y.Bus --object-path /org/a11y/bus --method org.freedesktop.DBus.Properties.Get org.a11y.Status ScreenReaderEnabled 2>/dev/null | grep -q true"
    check "$who: Crane running" $as env XDG_RUNTIME_DIR="$run" DBUS_SESSION_BUS_ADDRESS="$bus" systemctl --user is-active crane.service
done

echo
if [ $bad = 0 ]; then echo "All checks passed."; else echo "Some checks FAILED." >&2; fi
exit $bad

#!/usr/bin/env bash

set -e -x

export DEBIAN_FRONTEND=noninteractive
export HOME=/root
export LC_ALL=C

# While debootstrap runs without root, /dev/null can be a plain file. rsyslog fills this from it, and
# then AppArmor fails to start.
if [ -f /etc/apparmor.d/local/usr.sbin.rsyslogd ]
then
    truncate -s 0 /etc/apparmor.d/local/usr.sbin.rsyslogd
fi

# Generate a machine ID
if [ -n "$(which dbus-uuidgen)" ]
then
    dbus-uuidgen > /etc/machine-id
    ln -sf /etc/machine-id /var/lib/dbus/machine-id
fi

if [ ! -f /run/systemd/resolve/stub-resolv.conf ]
then
    mkdir -p /run/systemd/resolve
    echo "nameserver 1.1.1.1" > /run/systemd/resolve/stub-resolv.conf
fi

# Correctly specify resolv.conf
ln -sf ../run/systemd/resolve/stub-resolv.conf /etc/resolv.conf

# Enable i386 on amd64 installs so that steam is installable out of the box
if [ "$(dpkg --print-architecture)" == "amd64" ]
then
    dpkg --add-architecture i386
fi

# Add APT key
if [ -n "${KEY}" ]
then
    echo "Adding APT key: ${KEY}"
    cp -v "${KEY}" /etc/apt/trusted.gpg.d/
fi

# Add all distro PPAs
if [ $# -gt 0 ]
then
    echo "Enabling repository source"
    ENABLE_SOURCE=--enable-source
    for repo in "$@"
    do
        if [ "$repo" == "--" ]
        then
            echo "Disabling repository source"
            ENABLE_SOURCE=
        else
            echo "Adding repository '$repo'"
            if [[ "${repo}" == "deb "* ]]
            then
                echo "${repo}" >> /etc/apt/sources.list
                if [ -n "${ENABLE_SOURCE}" ]
                then
                    echo "${repo}" | sed 's/^deb /deb-src /' >> /etc/apt/sources.list
                fi
            else
                add-apt-repository ${ENABLE_SOURCE} --yes "${repo}"
            fi
        fi
    done
fi

if [ -n "${STAGING_BRANCHES}" ]
then
    if ! command -v apt-manage; then
        echo "Installing python3-repolib to add requested staging branches"
        apt-get update -y
        apt-get install -y python3-repolib
    fi

    for branch in $STAGING_BRANCHES; do
      echo "Adding preference for '$branch'"
      apt-manage add "popdev:${branch}" -y
    done
fi

# Update package definitions
if [ -n "${UPDATE}" ]
then
    apt-get update -y
fi

# Upgrade installed packages
if [ -n "${UPGRADE}" ]
then
    apt-get upgrade -y --allow-downgrades
fi

# Install packages
if [ -n "${INSTALL}" ]
then
    echo "Installing packages: ${INSTALL}"
    apt-get install -y ${INSTALL}

    # RustDesk's package lets others connect at any time, before anyone asked for
    # that. The app works without it, and can turn it on.
    if [ -e /usr/lib/systemd/system/rustdesk.service ] || [ -e /etc/systemd/system/rustdesk.service ]
    then
        systemctl disable rustdesk.service
    fi
fi

if [ -n "${LANGUAGES}" ]
then
    pkgs=""
    for language in ${LANGUAGES}
    do
        echo "Adding language '$language'"
        pkgs+=" $(XDG_CURRENT_DESKTOP=GNOME check-language-support --show-installed --language="$language")"
    done
    if [ -n "$pkgs" ]
    then
        apt-get install -y --no-install-recommends $pkgs
    fi
fi

# Remove packages
if [ -n "${PURGE}" ]
then
    echo "Removing packages: ${PURGE}"
    apt-get purge -y ${PURGE}
fi

# Remove unnecessary packages
if [ -n "${AUTOREMOVE}" ]
then
    apt-get autoremove --purge -y
fi

# Download main pool packages
if [ -n "${MAIN_POOL}" ]
then
    mkdir -p "/iso/pool/main"
    chown -R _apt "/iso/pool/main"
    pushd "/iso/pool/main"
        apt-get download ${MAIN_POOL}
    popd
fi

# Download restricted pool packages
if [ -n "${RESTRICTED_POOL}" ]
then
    mkdir -p "/iso/pool/restricted"
    chown -R _apt "/iso/pool/restricted"
    pushd "/iso/pool/restricted"
        apt-get download ${RESTRICTED_POOL}
    popd
fi

# Remove apt files
if [ -n "${CLEAN}" ]
then
    apt-get clean -y
fi

# Remove temporary files
rm -rf /tmp/*

# Ghidra brings Java 25 for itself. For everything else, stay with what Ubuntu 24.04 is made for
if [ -d /usr/lib/jvm/java-1.21.0-openjdk-amd64 ] && command -v update-java-alternatives > /dev/null
then
    update-java-alternatives --jre --set java-1.21.0-openjdk-amd64 || true
fi

# Remove machine ID
rm -f /var/lib/dbus/machine-id

# The packages just made all caches. Without these marks, the first start does
# it again, which takes long from a compressed disk: see systemd-update-done(8).
ldconfig
systemd-sysusers || true
touch /usr
touch -r /usr /etc/.updated /var/.updated

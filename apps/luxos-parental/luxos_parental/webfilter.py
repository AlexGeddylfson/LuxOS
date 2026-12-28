"""The website filter, for the whole PC while it has a child's account and the filter is on.

  - every DNS question goes to Cloudflare's family DNS (1.1.1.3), which blocks adult sites and
    malware, whatever server it was for, and DNS over TLS (port 853) is refused: an nftables table
    of its own, beside ufw's. Names only the router knows (like a printer's) don't work meanwhile;
  - browsers don't go around it with their own secure DNS, and search and YouTube are safe ones:
    Chrome's and Chromium's policies, and Firefox's when it has none of its own;
  - the parent's own list of sites, as 0.0.0.0 in /etc/hosts.

Each part is made again only when what's wanted changes, and all of it goes when it's off.
"""
import json
import os
import subprocess

FAMILY = ['1.1.1.3', '1.0.0.3', '2606:4700:4700::1113', '2606:4700:4700::1003']
NM_CONF = '/etc/NetworkManager/conf.d/90-luxos-parental.conf'
HOSTS = '/etc/hosts'
BEGIN, END = '# luxos-parental: blocked sites (Parental controls changes this)', '# luxos-parental: end'
CHROME_POLICIES = ['/etc/opt/chrome/policies/managed', '/etc/chromium/policies/managed']
FIREFOX_POLICIES = ['/usr/lib/firefox/distribution/policies.json', '/etc/firefox/policies/policies.json']
POLICY_NAME = 'luxos-parental.json'
CHROME = {
    'DnsOverHttpsMode': 'off',
    'ForceGoogleSafeSearch': True,
    'ForceYouTubeRestrict': 1,
    'BrowserGuestModeEnabled': False,
}
FIREFOX = {'policies': {'DNSOverHTTPS': {'Enabled': False, 'Locked': True}}}
FIREFOX_MARK = '_luxos_parental'


def nft_rules():
    """Every DNS question from this PC goes to the family service, whatever server it was for: the
    router's (which would ask an unfiltered one), or one a program names itself. DNS over TLS
    (853) is refused, so it falls back to this."""
    v4 = [a for a in FAMILY if ':' not in a]
    v6 = [a for a in FAMILY if ':' in a]
    return '''table inet luxos_parental {
    chain dns {
        type nat hook output priority -100; policy accept;
        oifname "lo" return
        ip daddr { %s } return
        ip6 daddr { %s } return
        meta l4proto { tcp, udp } th dport 53 ip daddr 0.0.0.0/0 dnat ip to %s
        meta l4proto { tcp, udp } th dport 53 ip6 daddr ::/0 dnat ip6 to %s
    }
    chain output {
        type filter hook output priority 0; policy accept;
        oifname "lo" accept
        meta l4proto { tcp, udp } th dport 853 reject
    }
}
''' % (', '.join(v4), ', '.join(v6), v4[0], v6[0])


def clean_site(site):
    site = site.strip().lower()
    for prefix in ('https://', 'http://'):
        if site.startswith(prefix):
            site = site[len(prefix):]
    site = site.split('/')[0].split(':')[0]
    if site.startswith('www.'):
        site = site[4:]
    ok = site and all(part and all(c.isalnum() or c == '-' for c in part) for part in site.split('.')) and '.' in site
    return site if ok else None


def hosts_text(current, sites):
    """/etc/hosts with LuxOS's block replaced by these sites (none: the block taken away)."""
    lines, inside = [], False
    for line in current.splitlines():
        if line == BEGIN:
            inside = True
        elif line == END:
            inside = False
        elif not inside:
            lines.append(line)
    while lines and not lines[-1].strip():
        lines.pop()
    if sites:
        lines += ['', BEGIN]
        for site in sites:
            lines += ['0.0.0.0 ' + site, '0.0.0.0 www.' + site, ':: ' + site, ':: www.' + site]
        lines.append(END)
    return '\n'.join(lines) + '\n'


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.luxos-new', 'w') as file:
        file.write(text)
    os.chmod(path + '.luxos-new', mode)
    os.replace(path + '.luxos-new', path)


def remove(path):
    try:
        os.unlink(path)
        return True
    except FileNotFoundError:
        return False


class Filter:
    def __init__(self):
        self.applied = None

    def apply(self, core, found, now):
        config = core.config
        on = bool(config.get('web_filter')) and bool(config['children'])
        sites = sorted({s for s in (clean_site(x) for x in config.get('blocked_sites') or []) if s})
        wanted = (on, tuple(sites))
        if wanted == self.applied:
            return
        self.dns(on)
        self.browsers(on)
        with open(HOSTS) as file:
            current = file.read()
        text = hosts_text(current, sites if on else [])
        if text != current:
            write(HOSTS, text)
        self.applied = wanted

    def dns(self, on):
        subprocess.run(['nft', 'delete', 'table', 'inet', 'luxos_parental'], capture_output=True)
        if on:
            made = subprocess.run(['nft', '-f', '-'], input=nft_rules(), text=True, capture_output=True)
            if made.returncode:
                raise RuntimeError('the DNS rules: ' + made.stderr.strip())
        if remove(NM_CONF):          # what an earlier version made
            subprocess.run(['systemctl', 'reload', 'NetworkManager'], capture_output=True)
        subprocess.run(['resolvectl', 'flush-caches'], capture_output=True)

    def browsers(self, on):
        for place in CHROME_POLICIES:
            path = os.path.join(place, POLICY_NAME)
            if on:
                write(path, json.dumps(CHROME, indent=1) + '\n')
            else:
                remove(path)
        for path in FIREFOX_POLICIES:
            mine = False
            try:
                with open(path) as file:
                    mine = FIREFOX_MARK in json.load(file)
                exists = True
            except FileNotFoundError:
                exists = False
            except (OSError, ValueError):
                exists, mine = True, False
            if on and (not exists or mine) and os.path.isdir(os.path.dirname(os.path.dirname(path))):
                write(path, json.dumps({**FIREFOX, FIREFOX_MARK: True}, indent=1) + '\n')
            elif not on and mine:
                remove(path)

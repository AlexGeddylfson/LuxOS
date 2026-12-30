"""The AI for children.

  ai = "family": while the child's desktop is the one in front, the model service runs the family
                 model the parent chose (luxos-model use NAME, which keeps each model's own
                 settings); the model that was running comes back when a grown-up's desktop is in
                 front again.
  ai = "off":    no AI.

Unless the family model is the one running, a child's account can reach neither the model (1234,
11434) nor any Crane server (8888 and up: each account has its own); with it, their own Crane and
nobody else's. nftables rules for their user ids only, so the browser can't be used to talk to a
parent's model either.
"""
import os
import pwd
import subprocess
import threading
import time

MODEL_PORTS = (1234, 11434)            # LuxOS's model, and Ollama's
CRANE_FIRST, CRANE_LAST = 8888, 8888 + 1000   # each account's Crane server: 8888 + (uid - 1000)
MODEL_CONF = '/etc/luxos/model.conf'
# The children with no AI now, a name a line, for everyone to read: Crane's status on their desktop says
# a parent turned it off, not that the server is off (luxos-crane's link.py reads it).
NO_AI = os.path.join(os.environ.get('LUXOS_PARENTAL_RUN', '/run/luxos-parental'), 'no-ai')
SETTLE = 10        # seconds a desktop is in front before the model changes for it


def running_model():
    try:
        with open(MODEL_CONF) as file:
            for line in file:
                if line.startswith('NAME='):
                    return line.split('=', 1)[1].strip().strip('"\'')
    except OSError:
        pass
    return ''


def installed_models():
    """The models luxos-model can run, by name."""
    try:
        out = subprocess.run(['luxos-model', 'list'], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.split('\t')[0].lstrip('* ').strip() for line in out.splitlines() if line.strip()]


def crane_port(uid):
    return 8888 + uid - 1000 if 1000 < uid < 56000 else 8888


def nft_rules(rules):
    """rules: uid -> True (no AI: neither the model nor any Crane server) or False (the family
    model is running: their own Crane, but nobody else's)."""
    if not rules:
        return None
    lines = []
    for uid, nothing in sorted(rules.items()):
        own = crane_port(uid)
        if nothing:
            ports = '{}, {}-{}'.format(', '.join(map(str, MODEL_PORTS)), CRANE_FIRST, CRANE_LAST)
        else:
            others = ['{}-{}'.format(CRANE_FIRST, own - 1)] if own > CRANE_FIRST else []
            others.append('{}-{}'.format(own + 1, CRANE_LAST))
            ports = ', '.join(others)
        lines.append('        meta skuid %d tcp dport { %s } reject with tcp reset' % (uid, ports))
    return '''table inet luxos_parental_ai {
    chain output {
        type filter hook output priority 0; policy accept;
%s
    }
}
''' % '\n'.join(lines)


def write_no_ai(names):
    os.makedirs(os.path.dirname(NO_AI), exist_ok=True)
    with open(NO_AI + '.new', 'w') as file:
        file.write(''.join(name + '\n' for name in names))
    os.chmod(NO_AI + '.new', 0o644)
    os.replace(NO_AI + '.new', NO_AI)


class Model:
    def __init__(self):
        self.front = None, 0.0           # (user, since)
        self.blocked = None
        self.busy = False

    def apply(self, core, found, now):
        config = core.config
        family = config.get('family_model')
        front = next((s['user'] for s in found if s['desktop'] and s['active']), None)
        if front != self.front[0]:
            self.front = front, time.monotonic()
        child = config['children'].get(front)
        wants_family = bool(child and child.get('ai') == 'family' and family)
        current = running_model()

        # Which model should run.
        if time.monotonic() - self.front[1] >= SETTLE and not self.busy:
            if wants_family and current and current != family:
                config['grown_up_model'] = current
                core_save(core)
                self.switch(family)
            elif front and not child and current == family and config.get('grown_up_model'):
                self.switch(config['grown_up_model'])

        # What each child can reach.
        blocked, names = {}, []
        for user, settings in config['children'].items():
            try:
                uid = pwd.getpwnam(user).pw_uid
            except KeyError:
                continue
            blocked[uid] = not (settings.get('ai') == 'family' and family and current == family)
            if blocked[uid]:
                names.append(user)
        if blocked != self.blocked:
            write_no_ai(sorted(names))
            subprocess.run(['nft', 'delete', 'table', 'inet', 'luxos_parental_ai'], capture_output=True)
            rules = nft_rules(blocked)
            if rules:
                made = subprocess.run(['nft', '-f', '-'], input=rules, text=True, capture_output=True)
                if made.returncode:
                    raise RuntimeError('the AI rules: ' + made.stderr.strip())
            self.blocked = blocked

    def switch(self, name):
        self.busy = True

        def run():
            try:
                subprocess.run(['luxos-model', 'use', name], capture_output=True, timeout=600)
            finally:
                self.busy = False
        threading.Thread(target=run, daemon=True).start()


def core_save(core):
    from . import config as settings
    settings.save(core.config)

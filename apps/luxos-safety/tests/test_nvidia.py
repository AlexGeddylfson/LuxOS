"""luxos-nvidia: which driver versions apt may choose, keeping working ones, going back. A stand-in dpkg-query,
apt-get and nvidia-smi, and a root folder of its own."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, '..', 'luxos-nvidia')

DPKG = '''#!/bin/sh
case "$*" in
  *Architecture*) sed 's/\\t.*\\t/:amd64\\t/' "$ROOT/packages" ;;
  *) cat "$ROOT/packages" ;;
esac
'''
APT = '''#!/bin/sh
echo "$@" >> "$ROOT/apt.log"
if [ "$1" = download ]; then n="${2%%=*}"; v="${2#*=}"; touch "${n%%:*}_${v}_amd64.deb"; fi
if [ "$1" = install ]; then for d; do case "$d" in *.deb) b=$(basename "$d"); n=${b%%_*}; v=${b#*_}; v=${v%_*};
  printf '%s\\t%s\\tii \\n' "$n" "$v"; esac; done > "$ROOT/packages.new"; mv "$ROOT/packages.new" "$ROOT/packages"; fi
'''


class Driver(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        bin_ = os.path.join(self.root, 'bin')
        os.makedirs(bin_)
        for name, text in (('dpkg-query', DPKG), ('apt-get', APT), ('nvidia-smi', '#!/bin/sh\nexit 0\n')):
            with open(os.path.join(bin_, name), 'w') as f:
                f.write(text)
            os.chmod(os.path.join(bin_, name), 0o755)
        os.makedirs(os.path.join(self.root, 'usr/share/luxos'))
        os.makedirs(os.path.join(self.root, 'var/cache/apt/archives'))
        self.env = dict(os.environ, LUXOS_NVIDIA_ROOT=self.root, ROOT=self.root, PATH=bin_ + ':' + os.environ['PATH'],
                        LUXOS_NVIDIA_VERSION=os.path.join(self.root, 'running'))
        self.have('620.85.02-1pop1')
        self.set_tested('620.85.02')

    def have(self, version, running=True):
        with open(os.path.join(self.root, 'packages'), 'w') as f:
            for name in ('nvidia-driver-620-open', 'nvidia-utils-620', 'libnvidia-gl-620', 'nvidia-settings'):
                f.write('{}\t{}\tii \n'.format(name, version if name != 'nvidia-settings' else '510.47'))
        if running:
            with open(os.path.join(self.root, 'running'), 'w') as f:
                f.write(version.split('-')[0] + '\n')

    def set_tested(self, version):
        with open(os.path.join(self.root, 'usr/share/luxos/nvidia-tested'), 'w') as f:
            f.write('# tested\n{}\n'.format(version))

    def run_tool(self, *words):
        return subprocess.run([sys.executable, TOOL, *words], capture_output=True, text=True, env=self.env)

    def status(self):
        return json.loads(self.run_tool('--json').stdout)

    def pins(self):
        try:
            with open(os.path.join(self.root, 'etc/apt/preferences.d/luxos-nvidia')) as f:
                text = f.read()
        except OSError:
            return None
        return [line.split()[2] for line in text.splitlines() if line.startswith('Pin: version') and line.split()[2] != '*']

    def test_only_tested_and_installed(self):
        self.set_tested('620.99.01')
        self.run_tool('pin')
        self.assertEqual(sorted(self.pins()), ['620.85.02-*', '620.99.01-*'])
        self.assertNotIn('nvidia-settings', open(os.path.join(self.root, 'etc/apt/preferences.d/luxos-nvidia')).read())

    def test_all_removes_the_rules_and_wait_brings_them_back(self):
        self.run_tool('pin')
        self.run_tool('all')
        self.assertIsNone(self.pins())
        self.assertEqual(self.status()['updates'], 'all')
        self.run_tool('wait')
        self.assertEqual(self.pins(), ['620.85.02-*'])

    def test_no_driver_no_rules(self):
        with open(os.path.join(self.root, 'packages'), 'w') as f:
            f.write('nvidia-settings\t510.47\tii \n')
        self.run_tool('pin')
        self.assertIsNone(self.pins())

    def test_confirm_keeps_a_copy_and_back_goes_to_it(self):
        open(os.path.join(self.root, 'var/cache/apt/archives/nvidia-utils-620_620.85.02-1pop1_amd64.deb'), 'w').close()
        self.assertIn('Kept 620.85.02', self.run_tool('confirm').stdout)
        kept = json.load(open(os.path.join(self.root, 'var/lib/luxos/nvidia/kept/620.85.02/working.json')))
        self.assertIn('nvidia-utils-620_620.85.02-1pop1_amd64.deb', kept['debs'])
        self.assertEqual(kept['missing'], [])            # the rest downloaded
        self.assertEqual(self.status()['previous'], '')  # nothing before this one
        # A newer driver comes (LuxOS tested it) and goes wrong.
        self.set_tested('630.10.01')
        self.have('630.10.01-1pop1')
        self.assertEqual(self.status()['previous'], '620.85.02')
        done = self.run_tool('back')
        self.assertEqual(done.returncode, 0, done.stderr)
        st = self.status()
        self.assertEqual((st['installed'], st['stay'], st['bad']), ('620.85.02', '620.85.02', '630.10.01'))
        self.assertEqual(self.pins(), ['620.85.02-*'])   # it stays, though 630 is the tested one
        # LuxOS tests a newer one than the one that went wrong: it may come again.
        self.set_tested('630.20.01')
        self.run_tool('pin')
        self.assertEqual(sorted(self.pins()), ['620.85.02-*', '630.20.01-*'])

    def test_confirm_waits_for_a_restart(self):
        self.have('630.10.01-1pop1', running=False)
        self.assertIn('restart first', self.run_tool('confirm').stdout)

    def test_back_with_nothing_kept(self):
        done = self.run_tool('back')
        self.assertEqual(done.returncode, 1)
        self.assertIn('no other driver', done.stderr)

    def test_keeps_two(self):
        for v in ('600.1.1', '610.1.1', '620.1.1'):
            self.have(v + '-1')
            self.run_tool('confirm')
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, 'var/lib/luxos/nvidia/kept'))), ['610.1.1', '620.1.1'])


if __name__ == '__main__':
    unittest.main()

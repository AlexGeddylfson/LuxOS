#!/usr/bin/env python3
"""Boots LuxOS in QEMU, on the host, and saves pictures of the screen:

  build-tools/boot-iso.py FOLDER                    the ISO, starting its kernel directly
  build-tools/boot-iso.py FOLDER --disk FILE        that, with a disk to install to (made if missing)
  build-tools/boot-iso.py FOLDER --disk FILE --no-iso    what was installed there, through UEFI
  build-tools/boot-iso.py FOLDER --uefi             the ISO through UEFI and its boot menu
Add --bios with --disk to install and start by BIOS (GRUB) instead, as older computers do.
Add --iso FILE for another ISO, such as a release. Add --ssh PORT to reach the test computer's SSH (the installer's option) at localhost:PORT,
and --open PORT to open one of its ports to the home network at this computer's address.

FOLDER gets the pictures, console.log, and sockets: "console" to type into, and
"qmp2" for QEMU's commands. Works without /dev/kvm, slowly.
"""
import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time

BUILD = os.environ.get('LUXOS_BUILD_DIR', os.path.expanduser('~/.cache/luxos-build'))
ISO = BUILD + '/iso/luxos/24.04/amd64/luxos_24.04_amd64.iso'
# UEFI firmware: where Arch keeps it (edk2-ovmf), else where Debian and Ubuntu do (ovmf).
FIRMWARE = next((f for f in ('/usr/share/edk2/x64/OVMF_{}.4m.fd', '/usr/share/OVMF/OVMF_{}_4M.fd')
                 if os.path.exists(f.format('CODE'))), '/usr/share/edk2/x64/OVMF_{}.4m.fd')
parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('folder')
parser.add_argument('--disk')
parser.add_argument('--no-iso', action='store_true')
parser.add_argument('--iso', default=ISO, help='another ISO than the one build-iso.sh made, such as a release')
parser.add_argument('--uefi', action='store_true')
parser.add_argument('--bios', action='store_true', help='start by BIOS (GRUB), not UEFI')
parser.add_argument('--second-disk', help='another disk, as it is: raw')
parser.add_argument('--minutes', type=float, default=40)
parser.add_argument('--ssh', type=int, metavar='PORT', help="this computer's port for the test computer's SSH")
parser.add_argument('--open', type=int, metavar='PORT', action='append', default=[],
                    help="a port of the test computer, opened at the same port of this computer for the home network "
                         "(parental controls' phone page: 7380)")
options = parser.parse_args()
place = os.path.abspath(options.folder)
os.makedirs(place, exist_ok=True)

start = []
ISO = options.iso
if not options.no_iso:
    start += ['-drive', 'file={},media=cdrom,readonly=on,if=none,id=cd'.format(ISO), '-device', 'scsi-cd,drive=cd,bootindex=1']
if options.disk:
    if not os.path.exists(options.disk):
        subprocess.run(['qemu-img', 'create', '-q', '-f', 'qcow2', options.disk, '80G'], check=True)
    # Unsafe: if the computer stops, the disk is lost. It's only a test.
    start += ['-drive', 'file={},if=none,id=hd,cache=unsafe,discard=unmap'.format(options.disk),
              '-device', 'virtio-blk-pci,drive=hd,bootindex=2']
if options.second_disk:
    start += ['-drive', 'file={},format=raw,if=none,id=other,cache=unsafe'.format(options.second_disk), '-device', 'virtio-blk-pci,drive=other']
if options.uefi or options.disk and not options.bios:
    # Kept next to the disk, as it remembers what to start.
    variables = (options.disk or place + '/uefi') + '.vars'
    if not os.path.exists(variables):
        shutil.copy(FIRMWARE.format('VARS'), variables)
    start += ['-drive', 'if=pflash,format=raw,readonly=on,file=' + FIRMWARE.format('CODE'),
              '-drive', 'if=pflash,format=raw,file=' + variables]
if not options.uefi and not options.no_iso:
    names = subprocess.run(['bsdtar', '-tf', ISO], capture_output=True, text=True, check=True).stdout.split('\n')
    casper = next(name for name in names if name.endswith('/vmlinuz.efi')).rsplit('/', 1)[0]
    for name in ('vmlinuz.efi', 'initrd.gz'):
        with open(os.path.join(place, name), 'wb') as file:
            subprocess.run(['bsdtar', '-xOf', ISO, casper + '/' + name], stdout=file, check=True)
    start += ['-kernel', place + '/vmlinuz.efi', '-initrd', place + '/initrd.gz', '-append',
              'boot=casper live-media-path=/{} hostname=luxos username=luxos noprompt splash fsck.mode=skip '
              'console=tty0 console=ttyS0 systemd.default_device_timeout_sec=600'.format(casper.lstrip('./'))]

# So that stopping this stops QEMU too.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
fast = os.access('/dev/kvm', os.W_OK)
qemu = subprocess.Popen([
    'nice', 'qemu-system-x86_64', '-machine', 'q35', '-m', '6G', '-smp', '8', '-name', 'luxos-test',
    *(['-accel', 'kvm', '-cpu', 'host'] if fast else ['-accel', 'tcg,thread=multi', '-cpu', 'max']),
    '-device', 'virtio-scsi-pci', *start,
    '-device', 'virtio-vga,xres=1280,yres=800', '-display', 'none',
    '-device', 'virtio-tablet-pci', '-device', 'virtio-keyboard-pci', '-nic', 'user,model=virtio-net-pci' + (',hostfwd=tcp:127.0.0.1:{}-:22'.format(options.ssh) if options.ssh else '')
    + ''.join(',hostfwd=tcp::{0}-:{0}'.format(port) for port in options.open),
    '-chardev', 'socket,id=con,path={0}/console,server=on,wait=off,logfile={0}/console.log'.format(place),
    '-serial', 'chardev:con', '-qmp', 'unix:{}/qmp,server=on,wait=off'.format(place),
    '-qmp', 'unix:{}/qmp2,server=on,wait=off'.format(place)])
try:
    qmp = socket.socket(socket.AF_UNIX)
    for _ in range(100):
        try:
            qmp.connect(place + '/qmp')
            break
        except OSError:
            time.sleep(0.2)
    stream = qmp.makefile('rw')
    stream.readline()

    def ask(command, **arguments):
        stream.write(json.dumps({'execute': command, 'arguments': arguments}) + '\n')
        stream.flush()
        while True:
            reply = json.loads(stream.readline())
            if 'return' in reply or 'error' in reply:
                return reply
    ask('qmp_capabilities')
    began = time.monotonic()
    while qemu.poll() is None and time.monotonic() - began < options.minutes * 60:
        time.sleep(10)
        ask('screendump', filename='{}/{:04d}.png'.format(place, int(time.monotonic() - began)), format='png')
finally:
    qemu.terminate()

"""luxos-drives: finding a Windows person's files and Steam games, and copying them (in temporary folders)."""
import importlib.machinery
import importlib.util
import os
import pwd
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    loader = importlib.machinery.SourceFileLoader('luxos_drives', os.path.join(HERE, 'luxos-drives'))
    spec = importlib.util.spec_from_loader('luxos_drives', loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def put(path, text='x'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as file:
        file.write(text)


class Windows(unittest.TestCase):
    def setUp(self):
        self.d = load()
        self.top = tempfile.mkdtemp()      # the Windows drive
        self.home = tempfile.mkdtemp()     # LuxOS's person
        me = pwd.getpwuid(os.getuid())
        self.person = pwd.struct_passwd((me.pw_name, 'x', me.pw_uid, me.pw_gid, '', self.home, '/bin/sh'))
        self.d.STEAM = os.path.join(self.home, 'steam-libraries')
        ava = self.top + '/Users/Ava'
        put(ava + '/Documents/school/essay.docx', 'essay')
        put(ava + '/Documents/desktop.ini')
        os.symlink('/mnt/c/Users/Ava/Music', ava + '/Documents/My Music')   # a Windows junction
        put(ava + '/Pictures/cat.png', 'cat')
        put(ava + '/OneDrive/Desktop/build.rbxl', 'place')
        put(ava + '/OneDrive/notes.txt', 'notes')
        os.makedirs(ava + '/Music')                    # empty: not offered
        put(self.top + '/Users/Public/Documents/shared.txt')
        put(self.top + '/Users/Default/NTUSER.DAT')
        steam = self.top + '/Program Files (x86)/Steam/steamapps'
        put(steam + '/appmanifest_620.acf', '"AppState"\n{\n\t"appid"\t\t"620"\n\t"name"\t\t"Portal 2"\n\t"installdir"\t\t"Portal 2"\n}\n')
        put(steam + '/common/Portal 2/portal2.exe', 'game')
        put(steam + '/shadercache/620/x', 'cache')
        put(steam + '/workshop/content/620/1/map.bsp', 'map')

    def test_finds_the_people_and_their_folders(self):
        self.assertEqual(self.d.windows_people(self.top), {'Users/Ava': ['Documents', 'Pictures', 'OneDrive']})

    def test_finds_steam_on_windows_apart(self):
        found = self.d.search(self.top, 'ntfs')
        self.assertEqual(found['steam'], [])
        self.assertEqual([os.path.relpath(one, self.top) for one in found['windows_steam']], ['Program Files (x86)/Steam'])

    def test_size_with_a_deadline(self):
        self.assertEqual(self.d.megabytes([self.top + '/Users/Ava'], time.monotonic() + 10), (0, True))
        self.assertEqual(self.d.megabytes([self.top + '/Users/Ava'], time.monotonic() - 1)[1], False)

    def test_copies_into_their_folders(self):
        put(self.home + '/Documents/school/essay.docx', 'mine')        # what is there stays
        result = self.d.copy_one(self.top, 'Users/Ava', self.person, room=0)
        read = lambda path: open(self.home + '/' + path).read()
        self.assertEqual(read('Documents/school/essay.docx'), 'mine')
        self.assertEqual(read('Pictures/cat.png'), 'cat')
        self.assertEqual(read('Desktop/build.rbxl'), 'place')           # OneDrive's Desktop is the Desktop
        self.assertEqual(read('OneDrive/notes.txt'), 'notes')
        self.assertFalse(os.path.exists(self.home + '/OneDrive/Desktop'))
        self.assertFalse(os.path.lexists(self.home + '/Documents/desktop.ini'))
        self.assertFalse(os.path.lexists(self.home + '/Documents/My Music'))
        self.assertEqual(result['copied'], ['Documents', 'Pictures', 'Desktop', 'OneDrive'])
        self.assertIn('Windows still has all of them', self.d.summary([result]))

    def test_what_is_asked_while_copying_is_copied_too(self):
        self.d.WINDOWS = os.path.join(self.home, 'windows-wanted')
        self.d.COPIED = os.path.join(self.home, 'copied.json')
        self.d.save(self.d.WINDOWS, 'abcd Users/Ava\n')
        done = []

        def copy(top, home, person):
            done.append(home)
            if home == 'Users/Ava':      # Steam is asked for meanwhile
                self.d.save(self.d.WINDOWS, 'abcd Users/Ava\nabcd steam:Steam\n')
            return {'from': home, 'copied': [home], 'too_big': [], 'unreadable': 0}
        drive = {'uuid': 'abcd', 'mounts': [self.top], 'name': 'Windows', 'kind': 'ntfs', 'device': '/dev/x'}
        with mock.patch.object(self.d, 'owner', return_value=self.person), mock.patch.object(self.d, 'drives', return_value=[drive]), \
                mock.patch.object(self.d, 'copy_one', side_effect=copy), mock.patch.object(self.d, 'tell_person'), \
                mock.patch.object(self.d, 'copy_steam', side_effect=lambda top, path, person: copy(top, 'steam:' + path, person)):
            self.assertEqual(self.d.copy_windows(), 0)
        self.assertEqual(done, ['Users/Ava', 'steam:Steam'])
        self.assertFalse(os.path.exists(self.d.WINDOWS))

    def test_uses_the_names_in_user_dirs(self):
        put(self.home + '/.config/user-dirs.dirs', 'XDG_PICTURES_DIR="$HOME/Bilder"\nXDG_DOCUMENTS_DIR="/etc"\n')
        self.assertEqual(self.d.destination(self.person, 'Pictures'), self.home + '/Bilder')
        self.assertEqual(self.d.destination(self.person, 'Documents'), self.home + '/Documents')   # outside home: not used

    def test_no_room(self):
        with mock.patch.object(self.d, 'free_megabytes', return_value=100):
            result = self.d.copy_one(self.top, 'Users/Ava', self.person, room=2000)
        self.assertEqual(result['copied'], [])
        self.assertEqual(len(result['too_big']), 4)   # the empty Music isn't one
        self.assertFalse(os.path.exists(self.home + '/Pictures/cat.png'))

    def test_copies_steam_games_and_gives_steam_the_library(self):
        result = self.d.copy_steam(self.top, 'Program Files (x86)/Steam', self.person, room=0)
        library = self.home + '/Games/SteamLibrary/steamapps'
        self.assertEqual(open(library + '/common/Portal 2/portal2.exe').read(), 'game')
        self.assertTrue(os.path.exists(library + '/appmanifest_620.acf'))
        self.assertTrue(os.path.exists(library + '/workshop/content/620/1/map.bsp'))
        self.assertFalse(os.path.exists(library + '/shadercache'))
        self.assertEqual(result['copied'], ['1 Steam game'])
        self.assertEqual(self.d.lines(self.d.STEAM), [self.home + '/Games/SteamLibrary'])

    def test_steam_game_without_room_is_left(self):
        with mock.patch.object(self.d, 'free_megabytes', return_value=10):
            result = self.d.copy_steam(self.top, 'Program Files (x86)/Steam', self.person, room=5000)
        self.assertEqual(result['too_big'], ['Portal 2 (0 GB)'])
        self.assertFalse(os.path.exists(self.home + '/Games/SteamLibrary/steamapps/appmanifest_620.acf'))

    def test_a_drive_that_fills_up_meanwhile(self):
        steam = self.top + '/Program Files (x86)/Steam/steamapps'
        put(steam + '/appmanifest_10.acf', '"AppState"\n{\n\t"name"\t\t"Small"\n\t"installdir"\t\t"Small"\n}\n')
        put(steam + '/common/Small/small.exe', 'small')
        real = self.d.subprocess.run
        free = iter([10 ** 6, 10 ** 6, 0, 10 ** 6, 10 ** 6, 10 ** 6, 10 ** 6])   # full while Portal 2 copies

        def run(words, **more):
            if words[0] == 'rsync' and 'Portal 2' in words[-1]:
                os.makedirs(words[-1] + 'half', exist_ok=True)
                return self.d.subprocess.CompletedProcess(words, 11, '', 'write failed: No space left on device (28)')
            return real(words, **more)
        with mock.patch.object(self.d, 'free_megabytes', side_effect=lambda folder: next(free)), \
                mock.patch.object(self.d.subprocess, 'run', side_effect=run):
            result = self.d.copy_steam(self.top, 'Program Files (x86)/Steam', self.person, room=5000)
        library = self.home + '/Games/SteamLibrary/steamapps'
        self.assertEqual(result['too_big'], ['Portal 2 (0 GB)'])
        self.assertFalse(os.path.exists(library + '/common/Portal 2'))        # the half game is gone
        self.assertFalse(os.path.exists(library + '/appmanifest_620.acf'))
        self.assertTrue(os.path.exists(library + '/common/Small/small.exe'))  # and the smaller one came
        self.assertEqual(result['copied'], ['1 Steam game'])
        self.assertIn('Bring over in Extras again', self.d.summary([result]))

    def test_refuses_other_folders(self):
        with mock.patch.object(self.d, 'subprocess'):
            for path in ('Users/../etc', 'Windows/System32', 'Users/Ava/Documents'):
                with self.assertRaises(ValueError):
                    self.d.use('windows', 'abcd-1234', path)
        with self.assertRaises(OSError):
            self.d.copy_one(self.top, '../..', self.person)

    def test_describes_what_a_wipe_would_lose(self):
        about = {'windows': 'Users/Ava;', 'windows_sizes': '34000;', 'windows_steam_games': '12;'}
        self.assertEqual(self.d.describe(about), 'the Windows files of Ava (34 GB), 12 Steam games of Windows')
        self.assertEqual(self.d.describe({'kind': 'bitlocker'}), 'a Windows drive locked with BitLocker')


if __name__ == '__main__':
    unittest.main()

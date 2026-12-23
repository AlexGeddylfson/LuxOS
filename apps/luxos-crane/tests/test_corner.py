"""python3 -m unittest tests.test_corner, in apps/luxos-crane. No window needed."""
import os
import tempfile
import unittest
from unittest import mock

from luxos_crane import corner


class Corner(unittest.TestCase):
    def test_it_follows_the_chat_crane_works_on(self):
        f = corner.Follow()
        self.assertIsNone(f.pick([{'id': 'a', 'working': False}]))
        self.assertEqual(f.pick([{'id': 'a'}, {'id': 'b', 'working': True}]), 'b')
        f.event('chat_open', {'id': 'b', 'title': 'Scroll  X'})
        self.assertIsNone(f.pick([{'id': 'b', 'working': True}, {'id': 'c', 'working': True}]))  # stays
        self.assertIsNone(f.pick([]))                                                             # and after
        self.assertEqual(f.title, 'Scroll X')

    def test_what_the_line_says(self):
        f = corner.Follow()
        f.event('run', {'active': True})
        f.event('tool_start', {'name': 'computer', 'label': 'Scroll down 5 at [333, 300]'})
        self.assertEqual(f.line, '▸ Scroll down 5 at [333, 300]')
        for word in ('I see ', 'a meme'):
            f.event('token', {'content': word})
        self.assertEqual(f.line, 'I see a meme')
        f.event('done', {'content': 'Liked three.'})
        self.assertEqual((f.line, f.state()), ('Liked three.', ('WORKING', 'busy')))
        self.assertFalse(f.event('status', {'text': ''}))
        f.event('run', {'active': False})
        self.assertEqual(f.state(), ('IDLE', 'quiet'))

    def test_put_away_until_crane_works_again(self):
        f = corner.Follow()
        f.hidden = True
        f.event('run', {'active': False})
        self.assertTrue(f.hidden)
        f.event('run', {'active': True})
        self.assertFalse(f.hidden)

    def test_idle_it_keeps_out_of_the_way(self):
        follow = corner.Follow()
        self.assertFalse(follow.shown(100))                 # nothing has happened yet
        follow.event('run', {'active': True})
        self.assertTrue(follow.shown(100))
        follow.event('run', {'active': False})
        stopped = follow.stopped
        self.assertTrue(follow.shown(stopped + corner.LINGER - 1))   # the answer can be read
        self.assertFalse(follow.shown(stopped + corner.LINGER + 1))
        follow.event('run', {'active': True})
        follow.hidden = True                                # ✕ wins while it works
        self.assertFalse(follow.shown())

    def test_where_it_sits_is_kept(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, XDG_CONFIG_HOME=home):
            self.assertEqual(corner.load_place(), (corner.MARGIN, corner.MARGIN))
            corner.save_place(300, 12)
            self.assertEqual(corner.load_place(), (300, 12))
            with open(os.path.join(home, 'luxos', corner.PLACE), 'w') as file:
                file.write('{"left": "x"}')
            self.assertEqual(corner.load_place(), (corner.MARGIN, corner.MARGIN))


if __name__ == '__main__':
    unittest.main()

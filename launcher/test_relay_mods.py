"""Check real join and resume messages without starting a network listener."""
import itertools
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

if __package__:
    from .relay import GAME_VERSION, PROTOCOL, Relay, build_error, mod_codes
else:
    from relay import GAME_VERSION, PROTOCOL, Relay, build_error, mod_codes


def build(codes, digest='a'):
    return f'USA-5.0-SS31-{codes}-' + digest * 64


class ModRooms(unittest.TestCase):
    def setUp(self):
        self.relay = SimpleNamespace(rooms={}, connections={}, retiring=False)

    def request(self, op, *args):
        sock = Mock()
        self.relay.connections[sock] = [None, time.monotonic(), time.monotonic(), 0]
        Relay.receive(self.relay, sock, json.dumps([op, PROTOCOL, *args]))
        return sock, json.loads(sock.sendTextMessage.call_args_list[0].args[0])

    def test_all_selections_and_labels(self):
        self.assertEqual(mod_codes(GAME_VERSION), '')
        for size in range(1, 6):
            for selection in itertools.combinations('MRSCU', size):
                codes = ''.join(selection)
                self.assertEqual(mod_codes(build(codes)), codes)
        names = 'VS-Modes, Characters, Station Square, City Escape, Russian.'
        self.assertIn('Enable ' + names, build_error(build('MRSCU'), GAME_VERSION))
        self.assertIn('Disable ' + names, build_error(GAME_VERSION, build('MRSCU')))

    def test_malformed_mod_room_is_rejected(self):
        for key in (build(''), build('SM'), build('MM'), build('H'), build('M', 'z'),
                    build('M')[:-1], build('M') + '0'):
            _, reply = self.request('create', 'Host', '', key)
            self.assertEqual(reply[0], 'error')
        self.assertFalse(self.relay.rooms)

    def test_join_and_return_require_same_selection_and_files(self):
        for host, guest, hint in (
            (build('MRU'), build('RSC'), 'Enable VS-Modes, Russian. Disable Station Square, City Escape.'),
            (build('S'), build('S', 'b'), 'game client or mod files differ'),
            (build('U'), GAME_VERSION, 'Enable Russian.'),
            (GAME_VERSION, build('U'), 'Disable Russian.'),
            ('USA-5.0-SS30-v1-' + 'b'*64, GAME_VERSION, 'same Station Square LAN'),
        ):
            with self.subTest(hint=hint):
                owner, _ = self.request('create', 'Host', '', host)
                room = self.relay.connections[owner][0]
                refused, error = self.request('join', 'Guest', room.code, guest)
                self.assertIsNone(self.relay.connections[refused][0])
                self.assertEqual(error[0], 'error')
                self.assertIn(hint, error[1])
                self.assertNotIn(host, error[1])
                self.assertNotIn(guest, error[1])
                self.assertEqual(len(room.players), 1)

                old, ticket = self.request('join', 'Guest', room.code, host)
                self.assertEqual(ticket[0], 'ticket')
                for player in room.players.values():
                    player['ping'] = 1
                room.start()
                room.players[old].update(status='away', deadline=time.monotonic()+30)
                args = (room.code, ticket[1], 0)
                # Stock clients omit the build on return. A valid ticket
                # alone cannot resume a modded match or change its content.
                mismatch = () if guest == GAME_VERSION else (guest,)
                refused, reply = self.request('resume', *args, *mismatch)
                self.assertEqual(reply, error)
                self.assertIsNone(self.relay.connections[refused][0])
                self.assertEqual(room.players[old]['status'], 'away')
                expected = () if host == GAME_VERSION else (host,)
                back, reply = self.request('resume', *args, *expected)
                self.assertEqual(reply[0], 'resumed')
                self.assertIs(self.relay.connections[back][0], room)
                self.assertNotIn(old, room.players)


if __name__ == '__main__':
    unittest.main()

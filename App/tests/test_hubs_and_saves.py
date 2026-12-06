"""Run with python -m unittest discover -s tests from App."""
from collections import defaultdict
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import entrance_world as w
from entrance_audit import Map, START
from native_saves import NativeSaves, SAVE


def miniature(ports, exits, connections, placements=None):
    world = Map.__new__(Map)
    world.ports = {START: (0, 2), **ports}
    world.exits = defaultdict(list, exits)
    world.links = connections
    world.rows = defaultdict(list)
    world.placements = placements or {}
    world.easy = True
    return world


class RouteTests(unittest.TestCase):
    def test_local_item_and_unvisited_other_branch(self):
        world = miniature({'drop': (39, 3), 'home': (0, 2)},
                          {39: [(1, 'up')]}, {'up': 'home'}, {900: 1})
        world.rows[2] = [(900, 0)]
        self.assertFalse(world.can_rejoin(START, 'drop', ()))
        world.rows[39] = world.rows.pop(2)
        self.assertTrue(world.can_rejoin(START, 'drop', ()))
        self.assertTrue(world.can_rejoin(START, 'drop', (22,)))

    def test_long_one_way_loop_with_nested_loop(self):
        rooms = (2, 4, 34, 10, 14, 15, 17, 21, 22, 27)
        ports = {str(r): (r, 1) for r in rooms}
        exits = {r: [(2, str(r)+'out')] for r in rooms}
        links = {str(r)+'out': str(n) for r, n in zip(rooms, rooms[1:])}
        ports['home'] = (0, 2)
        links.update({'27out': 'home', 'inner': '4', 'outer': '10'})
        exits[14].append((3, 'inner'))
        exits[22].append((3, 'outer'))
        world = miniature(ports, exits, links)
        self.assertTrue(world.can_rejoin(START, '2', ()))
        world.exits[27] = []
        self.assertFalse(world.can_rejoin(START, '2', ()))

    def test_orb_remains_in_its_socket(self):
        def gates(second):
            ports = {'home': (0, 2), 'first': (61, 1), 'red': (61, 2),
                     'between': (3, 3), 'second': (3, second), 'arena': (79, 2)}
            links = {'home': 'first', 'first': 'home', 'red': 'between', 'between': 'red',
                     'second': 'arena', 'arena': 'second', 'finish': 'goal'}
            return miniature(ports, {0: [(2,'home')],61: [(1,'first'),(2,'red')],
                3: [(3,'between'),(second,'second')],79: [(2,'arena'),(1,'finish')]}, links)
        self.assertFalse(gates(2).expedition(frozenset({4}), {0}, set())[3])
        self.assertTrue(gates(1).expedition(frozenset({4,5}), {0}, set())[3])
        self.assertFalse(gates(1).can_rejoin(START, 'arena', {4,5}))

    def test_blind_drop_into_back_of_red_door(self):
        world = miniature({'upper': (52, 1), 'drop': (52, 3), 'back': (61, 2)},
                          {52: [(3, 'drop')], 61: [(2, 'back')]},
                          {'drop': 'back', 'back': 'drop'})
        snapshot = {'rooms': {0,52}, 'events': set(), 'nodes': {'upper'}}
        self.assertEqual(world.commitment_failure(set(), snapshot, {})['arrival'], 'back')
        # An ordinary reversible approach to exactly the same backside is safe.
        world.ports['upper'] = (2, 1)
        world.ports['drop'] = (2, 2)
        world.exits[2] = world.exits.pop(52)
        self.assertIsNone(world.commitment_failure(set(), snapshot, {}))

    def test_room23_landing(self):
        room = w.catalog()[0][0,23]
        entry = next(p for p in w.catalog()[1].values() if (p['room'],p['number']) == (23,2))
        point = w.route_landing(entry)
        self.assertEqual(point, w.default_landing(room, entry))
        self.assertEqual((point['x'], point['y']), (304, 2176))
        from entrance_test_ui import production_offsets
        self.assertEqual(production_offsets(entry), (0, 0))


class SaveTests(unittest.TestCase):
    def test_switch_reconnect_and_interruption(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root/'Runtime'
            runtime.mkdir()
            active = runtime/SAVE
            active.write_bytes(b'old shared save')
            a, b, slot1, slot2 = [root/k/SAVE for k in
                ('Local_Seeds/1_easy','Local_Seeds/2_easy','AP_Sessions/slot1','AP_Sessions/slot2')]
            saves = NativeSaves(root,runtime)
            for owner in (a, b, slot1, slot2):
                saves.switch(owner)
                self.assertFalse(active.exists())
                active.write_bytes(owner.parent.name.encode())
            self.assertEqual((root/'Local_Save'/SAVE).read_bytes(), b'old shared save')
            for owner in (slot1,a,slot2,b):
                saves.switch(owner)
                self.assertEqual(active.read_bytes(), owner.parent.name.encode())
            active.write_bytes(b'updated b')
            with patch.object(saves, 'activate', side_effect=OSError('interrupted')):
                with self.assertRaises(OSError):
                    saves.switch(a)
            resumed = NativeSaves(root,runtime)
            self.assertEqual(resumed.owner,a)
            self.assertEqual(active.read_bytes(),b'1_easy')
            resumed.switch(b)
            self.assertEqual(active.read_bytes(),b'updated b')

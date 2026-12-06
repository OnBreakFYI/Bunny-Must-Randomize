import unittest
from collections import defaultdict

import chelsea_world as world
from chelsea_logic import Gear, pickup, traverse
from entrance_catalog import landing


class ChelseaMapTests(unittest.TestCase):
    def test_tracker_allows_landing_before_grenade_but_checks_return(self):
        ladder_and_mana = (1 << 0) | (1 << 22)
        for easy in (True, False):
            for source, landing in [('0.2', '3.2'), ('0.3', '26.2')]:
                with self.subTest(easy=easy, landing=landing):
                    room = world.unpack(landing)[0]
                    rows = [(source, landing, None), (landing, source, None)]
                    def route(current, target, arrival, flags):
                        return world.discovered_route(rows, {source}, current, target,
                                                      arrival, flags, {13}, easy)
                    self.assertEqual(route(0, room, None, ladder_and_mana), [(source, landing)])
                    self.assertIsNone(route(room, 0, landing, ladder_and_mana))
                    self.assertEqual(route(room, 0, landing, ladder_and_mana | (1 << 1)),
                                     [(landing, source)])
        rows = [('0.1', '20.1', None)]
        self.assertIsNone(world.discovered_route(rows, {'0.1'}, 0, 20, None,
                                                 ladder_and_mana, set(), True))

    def test_finale_preparation(self):
        # Spawn connects directly to the ending. The door is physically usable
        # even when the generator cannot certify a prepared route to the boss.
        import random
        edges = {(0,1):(82,1)}
        fixed = {i:i for ids in world.CHECKS.values() for i in ids}
        def solve(items, prepare, easy=True):
            return world.solve(edges, random.Random(1), easy, False, True,
                               plan=(fixed, set(), frozenset(items), (0,0), set()),
                               prepare_finale=prepare)
        for items in ([1,22], [1,22,12,40], [1,12,40,41,42], [0,22,23,40,41]):
            self.assertIsNone(solve(items, True))
            self.assertIsNotNone(solve(items, False))
        for items in ([1,22,23,24,25], [1,22,12,40,41]):
            self.assertIsNotNone(solve(items, True))

        self.assertIsNotNone(solve([1,22], True, False))
        for items in ([1], [22,23,40,41]):
            self.assertIsNone(solve(items, True, False))

    def test_room3_wall_from_lower_entrances(self):
        for easy in (True, False):
            for items, passes in [([], False), ([4], False), ([0], False),
                                  ([6, 22], False), ([0, 22], True), ([6, 22, 23], True)]:
                gear = Gear(frozenset([64, 65, *items]), easy)
                for arrival in (2, 3, 6):
                    for target in (1, 4, 5):
                        for physical in (False, True):
                            self.assertEqual(traverse(3, arrival, target, gear, set(),
                                                      physical=physical), passes)
                    self.assertEqual(pickup(3, arrival, 59, gear, set()), passes)
            ladder = Gear(frozenset([0, 22]), easy)
            self.assertFalse(traverse(3, 6, 1, ladder, set()))  # Purple door still applies.
            self.assertTrue(traverse(3, 5, 6, Gear(frozenset(), easy), set()))

    def test_merged_opening_and_room26_landing(self):
        layout, _, _ = world.generate(42, 'Full Completion', False, True)
        rows = world.route_rows(layout, with_keys=True)
        rooms, ports = world.catalog()
        links=layout['connections']
        self.assertNotEqual(links['42.1'],links['42.2'])
        for source,destination in links.items():
            if destination in ('39.4','41.4','82.1'):
                self.assertNotIn(destination,links)
            else:
                self.assertEqual(links[destination],source)
        self.assertEqual(len(links),len(set(links.values())))
        for a in (1,3):
            self.assertFalse(traverse(80,a,2,Gear(frozenset(range(68)),False),set()))
            self.assertFalse(traverse(80,2,a,Gear(frozenset(range(68)),False),set(),physical=True))
        for target in ((26, 2), (42, 1)):
            room = rooms[1, target[0]]
            point = landing(room, ports[target])
            arrivals = [row[5:] for _, dest, row in rows if dest == world.name(target)]
            self.assertTrue(arrivals)
            self.assertTrue(all(row == [point['code'], point['world_x'], point['world_y']]
                                for row in arrivals))
            if target == (26, 2):
                self.assertEqual(room['height'] * 32 - point['y'], 64)

    def test_side_specific_gates_and_pickups(self):
        gear = lambda *items: Gear(frozenset(items), False)
        self.assertFalse(pickup(26, 1, 55, gear(4), set()))
        self.assertTrue(pickup(26, 3, 55, gear(1, 22), set()))
        self.assertFalse(traverse(27, 1, 2, gear(0, 22), set()))
        self.assertTrue(traverse(27, 1, 2, gear(4), set()))
        self.assertFalse(traverse(72, 2, 1, gear(65), set()))
        self.assertTrue(traverse(72, 2, 1, gear(), {72}))
        self.assertTrue(traverse(57, 1, 3, gear(6, 22, 23), set()))

    def test_spike_pickup_and_drop_escape(self):
        empty = Gear(frozenset(), True)
        self.assertTrue(traverse(18, 3, 1, empty, set()))
        self.assertFalse(pickup(18, 3, 26, empty, set()))
        self.assertTrue(pickup(18, 3, 26, Gear(frozenset({2}), True), set()))
        self.assertTrue(pickup(6, 2, 0, Gear(frozenset({2}), True), set()))
        self.assertFalse(Gear(frozenset({0}), True).ladder)
        self.assertTrue(Gear(frozenset({0, 22}), True).ladder)
        self.assertFalse(Gear(frozenset({6, 22}), True).wrath)
        self.assertTrue(Gear(frozenset({6, 22, 23}), True).wrath)

    def test_right_can_progress_beyond_mana_without_returning_to_spawn(self):
        from unittest.mock import patch
        # This opening uses a native scaffold with new connections and passes
        # the normal generator, including the boss and alternate-path proofs.
        with patch('vanilla_layouts.variants',side_effect=AssertionError('preset fallback')):
            layout, _, _ = world.generate(6,'Full Completion',True,False)
        edges = {world.unpack(a):world.unpack(b) for a,b in layout['connections'].items()}
        self.assertEqual(len(set(edges.values())),len(edges))
        self.assertTrue(all(a[0]!=b[0] for a,b in edges.items()))
        byroom = defaultdict(list)
        for a,b in edges.items():
            if b[0]!=0:byroom[a[0]].append(a)
        gear = Gear(frozenset(h['item'] for h in layout['hints'][:2]),True)
        self.assertFalse(any(door.startswith('0.') for door in layout['hints'][2]['approach']))
        right = world.explore(edges,edges[0,1],gear,set(),byroom)
        self.assertGreater(len({r for r,n in right}),2)

    def test_reported_easy_seed_opening(self):
        _, _, wave = world.generate(861663026, 'Full Completion', True, False)
        self.assertIn(wave[0], ([12, 0], [12, 1]))
        self.assertIn(wave[1][1], range(22, 32))

    def test_room26_corner_and_save_require_usable_spells(self):
        gear = lambda *items: Gear(frozenset(items), True)
        self.assertTrue(traverse(26, 1, 3, gear(), set()))
        self.assertTrue(traverse(26, 3, 3, gear(), set()))
        self.assertFalse(traverse(26, 3, 1, gear(0), set()))
        self.assertFalse(traverse(26, 3, 1, gear(4, 6, 22), set()))
        self.assertTrue(traverse(26, 3, 1, gear(0, 22), set()))
        self.assertTrue(traverse(26, 3, 1, gear(4, 6, 22, 23), set()))
        # Even a reversible Easter egg pair can leave the drop inescapable.
        edges = {(0,1):(26,1), (26,1):(0,1), (26,3):(28,3), (28,3):(26,3)}
        original = {item:item for items in world.CHECKS.values() for item in items}
        self.assertFalse(self.audit(edges, original))

    def audit(self, links, items, owned=()):
        ports=defaultdict(list)
        for port in links:ports[port[0]].append(port)
        gear=Gear(frozenset(owned),True)
        return world.branch_is_safe(links,ports,(0,0),gear,frozenset(),frozenset(owned),items)

    def test_physical_detours_audited_after_starting_movement(self):
        items={i:i for ids in world.CHECKS.values() for i in ids}
        for landing in ((57,4),(72,2),(27,3)):
            links={(0,1):landing,landing:(0,1)}
            self.assertFalse(self.audit(links,items,(0,22)),landing)
        links={(0,1):(15,1),(15,1):(0,1)}
        self.assertFalse(self.audit(links,items,(1,22)))
        self.assertTrue(self.audit(links,items,(0,22)))

    def test_local_reward_can_unlock_return(self):
        items={i:i for ids in world.CHECKS.values() for i in ids}
        links={(0,1):(6,2),(6,2):(0,1)}
        self.assertTrue(self.audit(links,items,(22,)))
        items[0]=7
        self.assertFalse(self.audit(links,items,(22,)))

    def test_room32_ladder_only_is_not_required_progression(self):
        gear=Gear(frozenset({0,22}),True)
        self.assertTrue(traverse(32,4,2,gear,set()))
        self.assertFalse(traverse(32,4,1,gear,set()))
        self.assertTrue(traverse(32,4,1,gear,set(),physical=True))

    def test_room18_counts_total_health_or_a_rechargeable_elixir(self):
        self.assertFalse(traverse(18,1,2,Gear(frozenset({12}),True),set()))
        self.assertTrue(traverse(18,1,2,Gear(frozenset({12,13}),True),set()))
        self.assertTrue(traverse(18,1,2,Gear(frozenset({40}),True),set()))

    def test_room21_pickup_and_easy_boss_pacing(self):
        self.assertFalse(pickup(21,1,5,Gear(frozenset({0,2,22}),True),set()))
        self.assertFalse(pickup(21,1,5,Gear(frozenset({1,2}),True),set()))
        self.assertTrue(pickup(21,1,5,Gear(frozenset({1,2,22}),True),set()))
        links={(0,1):(29,2)}
        ports={0:[(0,1)]}
        for easy,items,allowed in ((True,[],False),(True,[12],True),(False,[],True)):
            gear=Gear(frozenset(items),easy)
            self.assertEqual(bool(list(world.neighbors(links,(0,0),gear,set(),ports))),allowed)

    def test_health_thresholds_and_room48_bottom(self):
        gear = lambda *items: Gear(frozenset(items), True)
        self.assertFalse(pickup(18, 3, 26, gear(12, 13, 14, 40), set()))
        self.assertTrue(pickup(18, 3, 26, gear(12, 13, 14, 40, 41), set()))
        self.assertFalse(pickup(76, 2, 66, gear(0, 22), set()))
        self.assertTrue(pickup(76, 2, 66, gear(0, 22, 12, 40), set()))
        self.assertTrue(pickup(76, 2, 66, gear(4), set()))
        switches = {47, 48, 50, 52}
        self.assertFalse(traverse(48, 4, 1, gear(0, 22), switches))
        self.assertFalse(traverse(48, 4, 1, gear(4, 6, 22), switches))
        self.assertTrue(traverse(48, 4, 1, gear(4, 6, 22, 23), switches))

    def test_corrected_pickups_and_return_doors(self):
        empty=Gear(frozenset(),True)
        hard=Gear(frozenset(),False)
        ladder=Gear(frozenset({0,22}),True)
        grenade=Gear(frozenset({1,22}),True)
        self.assertTrue(pickup(2,1,22,empty,set()))
        self.assertFalse(pickup(2,1,40,empty,set()))
        self.assertTrue(pickup(2,1,40,hard,set()))
        self.assertTrue(pickup(1,1,41,ladder,set()))
        self.assertFalse(pickup(1,2,41,ladder,set()))
        self.assertTrue(pickup(1,2,41,ladder,{13}))
        self.assertTrue(pickup(3,2,59,ladder,set()))
        self.assertFalse(traverse(3,2,2,ladder,set()))
        self.assertTrue(pickup(15,1,3,grenade,set()))
        self.assertFalse(traverse(15,1,1,grenade,set()))
        self.assertTrue(pickup(36,1,30,empty,set()))
        self.assertFalse(traverse(36,1,1,empty,set()))
        self.assertTrue(traverse(36,2,1,ladder,set()))
        self.assertTrue(pickup(75,1,52,ladder,set()))
        self.assertFalse(traverse(75,1,1,ladder,set()))
        self.assertTrue(traverse(75,1,1,grenade,set()))
        self.assertTrue(pickup(60,2,42,hard,set()))
        self.assertFalse(pickup(60,2,42,empty,set()))

    def test_room70_horizontal_offset(self):
        layout, _, _ = world.generate(42, 'Truly Random', False, False)
        rooms, ports = world.catalog()
        room = rooms[1, 70]
        port = ports[70, 2]
        unshifted = landing(room, port, 0, -32)
        arrivals = [row for _, dest, row in world.route_rows(layout, with_keys=True) if dest=='70.2']
        self.assertTrue(arrivals)
        for row in arrivals:
            self.assertEqual(row[6], unshifted['world_x']-16)
            self.assertEqual(row[7], unshifted['world_y'])

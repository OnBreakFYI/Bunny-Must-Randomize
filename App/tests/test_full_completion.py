import unittest

import entrance_world as w


class FullCompletion(unittest.TestCase):
    def test_easy_truly_random_alice_opening(self):
        layout, placed, _ = w.generate(1325740937, 'Truly Random', True)
        for room in w.BOSSES - {5}:
            self.assertFalse(w.ending_without_room(layout,placed,True,5,target_room=room),room)
        self.assertTrue(w.ending_without_room(layout,placed,True,-1))

    def test_four_position_boss_shuffle(self):
        import random
        from boss_pacing import nearby_order
        arenas = [5,29,30,43,44,63,65,67,69,79]
        openings = set()
        for seed in range(100):
            order = nearby_order(arenas, random.Random(seed))
            self.assertCountEqual(order, arenas)
            self.assertTrue(all(abs(arenas.index(room)-slot)<=4 for slot,room in enumerate(order)))
            openings.add(order[0])
        self.assertEqual(openings, {5})

    def test_generated_routes(self):
        for easy in (True, False):
            with self.subTest(easy=easy):
                layout, placed, _ = w.generate(42, 'Full Completion', easy)
                self.assertEqual(len(layout['reachable_rooms']), 86)
                self.assertEqual(len(layout['reachable_locations']), 50)
                self.assertEqual(layout['ending_requires_orbs'], [])
                doors = {(p['room'],p['number']): k for k,p in w.destinations().items()}
                self.assertEqual(layout['connections'][doors[48,4]], 'goal')
                self.assertNotEqual(layout['connections'][doors[79,1]], 'goal')
                self.assertEqual(len(w.route_rows(layout)), 186)
                for room in w.BOSSES | {24,47,48,50,52}:
                    self.assertFalse(w.ending_without_room(layout, placed, easy, room),room)
                cut = layout['connections'].copy()
                del cut[doors[78,2]]
                self.assertFalse(w.ending_without_room({'connections':cut},placed,easy,-1))

    def test_easy_seed_changes_the_opening_and_hubs(self):
        layouts = [w.generate(seed, 'Full Completion', True)[0]['connections']
                   for seed in (0, 1)]
        ports = w.destinations()
        openings = [tuple(links[k] for k in sorted(links) if ports[k]['room']==0)
                    for links in layouts]
        self.assertNotEqual(*openings)
        hubs = {r for r in range(86) if sum(p['room']==r for p in ports.values())>=3}
        changed_hubs = {ports[k]['room'] for k in layouts[0]
                        if layouts[0][k]!=layouts[1][k] and ports[k]['room'] in hubs}
        self.assertGreater(len(changed_hubs), 5)

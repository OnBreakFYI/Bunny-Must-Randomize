import random
import unittest
from unittest.mock import patch

import entrance_world as w
from full_completion import build_map, item_table
from entrance_audit import skills


class Local15(unittest.TestCase):
    def test_room77_direction_and_room42_pickup(self):
        for easy in (True, False):
            for items, allowed in [((), False), ((22,), False), ((5,), False),
                                   ((5, 29), True), (w.PROGRESSION, True)]:
                with self.subTest(easy=easy, items=items):
                    have = skills(frozenset(items), easy)
                    self.assertEqual(w.traverse(77, 1, 2, have, set(), set()), allowed)
                    self.assertFalse(w.traverse(77, 2, 1, have, set(), set()))
                    self.assertEqual(w.pickup_allowed(42, 28, have, easy, set()), 1 in items)

    def test_room_switches_and_installed_orb(self):
        empty=skills(frozenset(),True)
        purple=skills(frozenset({5}),True)
        self.assertTrue(w.traverse(77,2,1,empty,set(),{w.door_event(77,2)}))
        self.assertFalse(w.traverse(72,2,1,purple,{72},set()))
        self.assertTrue(w.traverse(72,1,2,purple,set(),set()))
        for src,dst in ((1,2),(2,1)):
            self.assertTrue(w.traverse(72,src,dst,empty,set(),{72}))
            self.assertFalse(w.traverse(12,src,dst,purple,set(),set()))
            self.assertTrue(w.traverse(12,src,dst,empty,{24},set()))

    def test_reject_alternate_approach_to_orb_branch(self):
        ports=w.destinations()
        layout=next(l for i in range(100) if (l:=build_map(random.Random(i),False,True))
                    and w.valid_connections(l))
        self.assertTrue(w.reversible_orb_branches(layout))
        links=layout['connections']
        # Add an incoming drop onto the far side of a socket branch.
        gate=next(k for k in links if (ports[k]['room'],ports[k]['number'])==(77,2))
        drop=next(k for k,d in links.items() if d in w.arrival_points())
        bad=dict(layout,connections={**links,drop:links[gate]})
        self.assertFalse(w.reversible_orb_branches(bad))

    def test_vanilla_items_and_seeded_boots(self):
        vanilla={r['location_id']:r['item_index'] for r in w.BUNNY_ROWS}
        self.assertEqual(item_table(random.Random(1),True,True),vanilla)
        boots={next(k for k,v in item_table(random.Random(seed),True,False).items() if v==2)
               for seed in range(100)}
        self.assertGreater(len(boots),25)

    def test_truly_random_can_finish_without_other_rooms(self):
        # Exercise the objective directly on a known layout with a spawn exit
        # to the ending and no other accessible rooms.
        rows={r['location_id']:r['item_index'] for r in w.BUNNY_ROWS}
        key=next(k for k,v in w.catalog()[1].items() if (v['room'],v['number'])==(0,1))
        layout=dict(version=w.VERSION,mode='Truly Random',connections={key:'goal'})
        with patch.object(w,'valid_connections',return_value=True),patch.object(w,'reversible_orb_branches',return_value=True):
            self.assertTrue(w.validate(layout,rows,True)[0])
            layout['mode']='Full Completion'
            self.assertFalse(w.validate(layout,rows,True)[0])

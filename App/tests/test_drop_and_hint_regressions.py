import unittest
from collections import defaultdict
from drop_safety import safe_drops
from entrance_audit import skills
from entrance_world import traverse


class EscapeTests(unittest.TestCase):
    def test_room45_switch_or_wall(self):
        time=skills(frozenset(range(22,32)),True)
        self.assertFalse(traverse(45,1,2,time,{41},set()))
        self.assertTrue(traverse(45,1,2,time,{41},{'button45'}))
        self.assertTrue(traverse(45,1,2,skills(frozenset({1}),True),set(),set()))

    def test_room41_can_use_a_reward_after_the_drop(self):
        from chelsea_world import CHECKS
        edges={(0,3):(27,1),(27,1):(0,3),(27,2):(41,4),
               (41,3):(2,1),(2,1):(41,3),(41,1):(34,2),(34,2):(41,1),
               (41,2):(0,1),(0,1):(41,2)}
        by=defaultdict(list)
        for a in edges:by[a[0]].append(a)
        items={i:i for ids in CHECKS.values() for i in ids}
        items[40],items[0]=0,items[40]
        self.assertFalse(safe_drops(edges,by,items,True))
        spot=CHECKS[34][0]
        items[spot],items[66]=66,items[spot]
        self.assertTrue(safe_drops(edges,by,items,True))

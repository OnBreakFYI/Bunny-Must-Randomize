import tempfile
import unittest
from pathlib import Path

from connections_map import ConnectionsMap
import entrance_world as w
from entrance_audit import skills


class Requirements(unittest.TestCase):
    def test_room7(self):
        empty=skills(frozenset(),True)
        for a,b in ((1,2),(2,1)):
            self.assertFalse(w.traverse(7,a,b,empty,set(),set()))
            self.assertTrue(w.traverse(7,a,a,empty,set(),set()))
            self.assertTrue(w.traverse(7,a,b,skills(frozenset({22}),True),set(),set()))

    def test_time_reward_and_escape(self):
        for count in range(7):
            have=skills(frozenset(range(22,22+count)),True)
            self.assertEqual(w.pickup_allowed(37,27,have,True,set(),22), count>=3)
            self.assertEqual(w.pickup_allowed(37,27,have,True,set(),4), count>=6)

    def test_room76(self):
        items={0,1,8,22}
        for missing in items:
            self.assertFalse(w.pickup_allowed(76,30,skills(frozenset(items-{missing}),True),True,set()))
        self.assertTrue(w.pickup_allowed(76,30,skills(frozenset(items),True),True,set()))
        self.assertTrue(w.pickup_allowed(76,30,skills(frozenset(),False),False,set()))

    def test_portal_and_buttons(self):
        full=skills(frozenset(w.PROGRESSION),True)
        self.assertFalse(w.traverse(78,1,2,full,{5,24,52},set()))
        self.assertTrue(w.traverse(78,1,2,full,{5,24,52},{'event5'}))
        self.assertFalse(w.traverse(78,2,1,skills(frozenset({1}),True),set(),{'event5'}))
        self.assertTrue(w.traverse(78,2,1,skills(frozenset({0,1}),True),set(),{'event5'}))
        self.assertFalse(w.pickup_allowed(85,54,full,True,set()))
        self.assertTrue(w.pickup_allowed(85,54,full,True,{'button45'}))

    def test_passed_routes_only(self):
        class View:
            rows=[('doorA','X',[]),('doorB','Y',[])]
            purple_switch=False
            portal_open=False
            current=None
            known=set()
            def draw(self):pass
        class Mem:
            def read_u32(self,address):return 2
        with tempfile.TemporaryDirectory() as tmp:
            view=View()
            view.path=Path(tmp)/'connections.json'
            ConnectionsMap.poll(view,Mem(),12)
            self.assertEqual(view.known,{'doorB'})
            self.assertEqual(view.current,12)
            self.assertNotIn('doorA',view.path.read_text())

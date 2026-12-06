import unittest
from connections_geometry import door_anchors, room_box
import entrance_world as w


class DoorPositions(unittest.TestCase):
    def test_neighbor_alignment_and_room_gaps(self):
        rooms,ports=w.catalog()[0],w.destinations()
        ids={(p['room'],p['number']):key for key,p in ports.items()}
        for zoom in (.45,1,2.4):
            dots=door_anchors(rooms,ports,zoom)
            small=room_box(rooms[0,27],zoom)
            x,y=dots[ids[27,1]]
            other_x,other_y=dots[ids[26,3]]
            self.assertAlmostEqual(y,(small[1]+small[3])/2)
            self.assertAlmostEqual(y,other_y)
            self.assertAlmostEqual(other_x-x,28.5*zoom)
            self.assertNotEqual(dots[ids[11,2]],dots[ids[11,3]])

    def test_bunny_room5_left_floor(self):
        import entrance_world as bunny
        import chelsea_world as chelsea
        p = next(p for p in bunny.catalog()[1].values() if (p['room'],p['number'])==(5,2))
        self.assertEqual((bunny.route_landing(p)['x'],bunny.route_landing(p)['y']), (80,351))
        cp = chelsea.catalog()[1][5,2]
        self.assertEqual(chelsea.route_landing(cp)['y'],cp['arrival'][1])

    def test_room79_exact_offset(self):
        p=next(v for v in w.destinations().values() if (v['room'],v['number'])==(79,1))
        landing=w.route_landing(p)
        self.assertEqual((landing['x'],landing['y']), (p['arrival'][0]-80,p['arrival'][1]+48))

import unittest
from connection_routes import route_to


class Directions(unittest.TestCase):
    def test_known_pair_and_drop(self):
        ports={k:dict(room=r,number=n) for k,r,n in (
            ('a',0,1),('b',4,2),('c',4,1),('drop',8,'Arrival 1'),('hidden',8,1),('end',15,1))}
        rows=[(k,v,()) for k,v in [('a','b'),('b','a'),('c','drop'),('hidden','end'),('end','hidden')]]
        known={'a','c'}
        def route(current,target,arrival=None):
            return route_to(rows,known,ports,current,target,arrival,0)
        self.assertEqual(route(4,0,'b'),[('b','a')])
        self.assertEqual(route(0,8),[('a','b'),('c','drop')])
        self.assertIsNone(route(8,0,'drop'))
        self.assertIsNone(route(8,15,'drop'))
        self.assertEqual(route(8,8),[])
        self.assertEqual(known,{'a','c'})

    def test_do_not_cross_room78_from_portal_without_both_movement_items(self):
        ports={'in':dict(room=78,number=2),'out':dict(room=78,number=1),'land':dict(room=68,number=1)}
        rows=[('out','land',())]
        for flags in (0,1,2,3):
            path=route_to(rows,{'out'},ports,78,68,'in',flags)
            self.assertEqual(bool(path),flags==3)

    def test_no_shortcut_through_drop_landing(self):
        ports={'in':dict(room=52,number=3),'out':dict(room=52,number=2),'land':dict(room=4,number=2)}
        self.assertIsNone(route_to([('out','land',())],{'out'},ports,52,4,'in',0xffffffff))

    def test_itinerary_through_three_rooms_and_reroute(self):
        from connection_routes import directions
        ports={k:dict(room=r,number=n) for k,r,n in
               [('a',0,1),('b',7,2),('c',7,1),('d',4,2),('e',4,1),('f',15,1)]}
        edges=[('a','b'),('c','d'),('e','f')]
        rows=[(a,b,()) for a,b in edges+[(b,a) for a,b in edges]]
        known={'a','c','e'}
        self.assertEqual(directions(rows,known,ports,0,15,None,0),(edges,True))
        self.assertEqual(directions(rows,known,ports,7,15,'b',1<<22),(edges[1:],False))
        self.assertEqual(directions(rows,known,ports,15,0,'f',1<<22),
                         ([(b,a) for a,b in reversed(edges)],False))
        self.assertEqual(directions(rows,known-{'c'},ports,0,15,None,0),(None,False))

    def test_return_from_orb_socket_continues_across_next_room(self):
        ports={k:dict(room=r,number=n) for k,r,n in
               [('socket',3,1),('back',17,1),('out',3,3),('hall',4,2),('next',4,1),('end',15,1)]}
        rows=[(a,b,()) for a,b in [('socket','back'),('back','socket'),('out','hall'),('next','end')]]
        self.assertEqual(route_to(rows,{'socket','out','next'},ports,3,15,'socket',1<<5),
                         [('out','hall'),('next','end')])

    def test_target_door_requires_crossing_from_the_actual_side(self):
        ports={k:dict(room=r,number=n) for k,r,n in
               [('start',0,1),('landing',72,2),('switch',72,1)]}
        rows=[('start','landing',()),('landing','start',())]
        def path(door,unlocked):
            return route_to(rows,{'start'},ports,0,72,None,1<<5,target_door=door,purple_switch=unlocked)
        self.assertEqual(path('landing',False),[('start','landing')])
        self.assertIsNone(path('switch',False))
        self.assertEqual(path('switch',True),[('start','landing')])

    def test_temporary_purple_wall_and_room71(self):
        from entrance_world import traverse
        from entrance_audit import skills
        ports={'inside':dict(room=53,number=2),'wall':dict(room=53,number=3),
               'other':dict(room=2,number=1)}
        rows=[('wall','other',()),('other','wall',())]
        def path(src,target,flags=0,open_wall=False):
            return route_to(rows,{'wall'},ports,53,53,src,flags,target_door=target,portal_open=open_wall)
        self.assertIsNone(path('inside','wall',1<<5))
        self.assertEqual(path('wall','inside',1<<5),[])
        self.assertEqual(path('inside','wall',open_wall=True),[])
        for sides in ((1,2),(2,1)):
            self.assertTrue(traverse(71,*sides,skills(frozenset({1}),True),set(),set()))

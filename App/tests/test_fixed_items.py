import unittest

import chelsea_world
import entrance_world


class FixedItemMapTests(unittest.TestCase):
    def test_both_campaigns_keep_original_pickups(self):
        for easy in (False, True):
            for mode in ('Full Completion', 'Truly Random'):
                for world, rows in ((entrance_world, entrance_world.BUNNY_ROWS),
                                    (chelsea_world, chelsea_world.ROWS)):
                    with self.subTest(easy=easy, mode=mode, campaign=world.__name__):
                        layout, placed, _ = world.generate(17, mode, easy, True)
                        self.assertEqual(placed, {r['location_id']: r['item_index'] for r in rows})
                        self.assertTrue(world.route_rows(layout))

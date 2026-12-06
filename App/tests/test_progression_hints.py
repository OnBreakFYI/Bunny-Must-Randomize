import unittest
from types import SimpleNamespace
from progression_hints import next_hint


class HintTests(unittest.TestCase):
    def test_buttons_are_conditional_until_pickup(self):
        view=SimpleNamespace(current=45,campaign=1,known=set(),rows=[],flags=0,
                             hints=[dict(room=45,item=67,approach=[])])
        text,target=next_hint(view)
        self.assertIn('After pressing the buttons in Rooms 41 and 45',text)
        self.assertEqual(target,(45,None))
        view.flags=1<<67
        self.assertIsNone(next_hint(view)[1])

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import struct
import unittest
from unittest.mock import patch

import BMD_Randomizer as launcher
from local_weapons import TorchShuffle


class LocalWeaponTests(unittest.TestCase):
    def test_generated_rooms(self):
        with TemporaryDirectory() as tmp, patch.object(launcher,'SEEDS_DIR',Path(tmp)/'seeds'), \
                patch.object(launcher,'OVERRIDE_DIR',Path(tmp)/'overrides'), \
                patch.object(launcher,'set_fake_ap_pickup_patch'):
            def generate(mode):
                return launcher.generate_item_seed(69,True,'Off','Off',mode)['weapon_torches']

            for mode in ('Shuffle by Type','Randomize Each Spawn'):
                rows=generate(mode)
                self.assertEqual(len(rows),74)
                self.assertEqual(len({r['room'] for r in rows}),40)
                mapping={(r['room'],r['slot']):r for r in rows}
                self.assertEqual(len(mapping),74)
                for room in range(86):
                    filename=f'map{room:03}.dat'
                    template=launcher.MAP_TEMPLATE_DIR/filename
                    override=launcher.OVERRIDE_DIR/filename
                    original=launcher.crypt_map(template.read_bytes(),room)
                    actual=launcher.crypt_map((override if override.exists() else template).read_bytes(),room)
                    expected=bytearray(original)
                    width,height=struct.unpack_from('<II',original,4)
                    for slot in range(120):
                        pos=128+width*height*4+16*slot
                        kind,x,y,value=struct.unpack_from('<4I',original,pos)
                        if kind==10 and 1<=value<=5:
                            row=mapping[room,slot]
                            self.assertEqual((x,y,value),(row['x'],row['y'],row['original']))
                            self.assertIn(row['assigned'],range(1,6))
                            struct.pack_into('<I',expected,pos+12,row['assigned'])
                    self.assertEqual(actual,expected)
                self.assertEqual(generate(mode),rows)
                if mode=='Shuffle by Type':
                    swaps={r['original']:r['assigned'] for r in rows}
                    self.assertEqual(len(set(swaps.values())),5)
                    self.assertTrue(all(r['assigned']==swaps[r['original']]!=r['original'] for r in rows))
                else:
                    self.assertTrue(any(r['assigned']==r['original'] for r in rows))
                    self.assertNotEqual(Counter(r['assigned'] for r in rows),Counter(r['original'] for r in rows))
            self.assertEqual(generate('Vanilla'),[])
            for path in launcher.OVERRIDE_DIR.glob('map*.dat'):
                self.assertEqual(path.read_bytes(),(launcher.MAP_TEMPLATE_DIR/path.name).read_bytes())

    def test_all_type_swaps_possible(self):
        tables={tuple(TorchShuffle(seed,'Shuffle by Type').by_type.values()) for seed in range(1000)}
        self.assertEqual(len(tables),44)

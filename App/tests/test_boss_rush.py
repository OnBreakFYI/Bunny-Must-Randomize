import ctypes
import json
import queue
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

import BMD_Randomizer as core
import boss_rush as rush
import native_ap
import native_entrances


class BossRushTests(unittest.TestCase):
    def test_seeded_schedules(self):
        for easy in (True,False):
            standard=rush.make_schedule(core,'first',easy,False)
            orders=set()
            for seed in range(12):
                plan=rush.make_schedule(core,seed,easy,True)
                self.assertEqual(plan,rush.make_schedule(core,seed,easy,True))
                for gm,rounds in enumerate(plan['campaigns']):
                    self.assertEqual({r['arena'][0] for r in rounds},core.BOSS_ROOMS[gm])
                    for row in rounds:
                        self.assertEqual(row['mask']==0,(gm,row['arena'][0])==(1,82))
                        room=row['arena'][0]
                        if room in (29,30):
                            side='Right' if gm else 'Left'
                            self.assertEqual(row['arena'],rush.destination(gm,room,side))
                        if not gm:
                            weapons={row['weapon'],row['backup_weapon']}
                            self.assertEqual(len(weapons),2)
                            self.assertTrue(weapons<={0,1,2,3})
                        pool=set(row['ordinary'])
                        allowed={0,1,4,6} if gm else {0,1,2,3}|(set() if easy else {8})
                        self.assertEqual(pool,allowed)
                    self.assertEqual([r['arena'][0] for r in standard['campaigns'][gm]],sorted(core.BOSS_ROOMS[gm]))
                self.assertEqual(plan['campaigns'][1][-1]['name'],'DeChronus')
                orders.add(tuple(r['name'] for r in plan['campaigns'][0]))
            self.assertEqual(len(orders),12)

    def test_hub_and_final_boundaries(self):
        for number in (0,88,170):
            source=(core.MAP_TEMPLATE_DIR/f'map{number:03d}.dat').read_bytes()
            orig=rush.crypt_room(source,number)
            width,height=struct.unpack_from('<2I',orig,4)
            start=128+4*width*height
            def objects(raw):return list(struct.iter_unpack('<4I',raw[start:start+1920]))
            for easy in (True,False):
                raw=rush.crypt_room(rush.edit_room(source,number,easy),number)
                if number==170:
                    self.assertEqual(raw,orig)
                    tiles=struct.unpack_from(f'<{width*height}I',raw,128)
                    self.assertFalse(any(1<=word&511<=8 for word in tiles))
                    continue
                self.assertEqual(raw[:128],orig[:128])
                items=[o for o in objects(raw) if o[0]==3]
                anchor=next(o for o in objects(orig) if o[0]==3)
                if number==88:
                    anchor=(3,anchor[1]+128,anchor[2]+32,anchor[3])
                    for column in (3,7):
                        pos=128+4*(10*width+column)
                        self.assertEqual(struct.unpack_from('<I',orig,pos)[0]&511,39)
                        self.assertEqual(struct.unpack_from('<I',raw,pos)[0]>>24,0)
                        self.assertNotEqual(struct.unpack_from('<I',raw,pos)[0]&511,39)
                self.assertEqual(items,[(3,anchor[1]-(3-i)*64,anchor[2],100+i) for i in range(4)])
                self.assertEqual(sum(o[0]==11 for o in objects(raw)),int(easy))
                tiles=struct.unpack_from(f'<{width*height}I',raw,128)
                self.assertNotIn(8,[word&511 for word in tiles])
                self.assertEqual(raw[start+1920:],orig[start+1920:])
        words=native_ap.room_map_words()
        self.assertEqual([words[i] for i in (26,27,54,55)],[0]*4)

    def test_queued_seed_waits_for_doorway_acknowledgement(self):
        with TemporaryDirectory() as tmp:
            game=Mock()
            mem=Mock()
            state={rush.STATE:native_entrances.SIGNATURE}
            mem.read_u32.side_effect=lambda addr:state.get(addr,0)
            mem.write_u32.side_effect=state.__setitem__
            # Exercise the real ctypes buffer conversion used by the live tracker.
            process_memory=object.__new__(core.WinProcessMemory)
            process_memory.handle=1
            process_memory.kernel32=Mock()
            writes={}
            def capture(handle,address,buffer,size,written):
                writes[address.value]=ctypes.string_at(buffer,size)
                ctypes.cast(written,ctypes.POINTER(ctypes.c_size_t))[0]=size
                return True
            process_memory.kernel32.WriteProcessMemory.side_effect=capture
            mem.write_bytes.side_effect=process_memory.write_bytes
            plan=rush.make_schedule(core,'new',True,True)
            settings=dict(seed='new',difficulty='Easy',shuffle=True)
            owner=Mock(rush_pending=(settings,'attempt',plan),rush_plan={'easy':True},
                       rush_record=dict(lost=0,won=0),rush_root=Path(tmp))
            pointer=Path(tmp)/'profile'/'current.json'
            owner._rush_pointer.return_value=pointer
            rush.BossRushMixin._rush_poll(owner,mem,game)
            self.assertEqual(state[rush.STATE+536],1)
            self.assertEqual(writes[rush.STATE+12288],rush.pack_schedule(plan,'attempt'))
            rush.BossRushMixin._rush_poll(owner,mem,game)
            self.assertFalse(pointer.exists())
            state[rush.STATE+536]=2
            rush.BossRushMixin._rush_poll(owner,mem,game)
            self.assertIsNone(owner.rush_pending)
            self.assertEqual(owner.rush_plan,plan)
            self.assertTrue(pointer.exists())
            self.assertEqual(state[rush.STATE+536],0)
            game.terminate.assert_not_called()

    def test_easy_progress_is_written_per_slot_and_only_for_a_complete_snapshot(self):
        with TemporaryDirectory() as tmp:
            owner=Mock(rush_pending=None, rush_revision=0, rush_last_view=0,
                       rush_plan={'easy':True}, rush_record={'won':0,'lost':0},
                       rush_weapon_commands=queue.SimpleQueue(),
                       rush_journal=Path(tmp)/'attempt.json')
            mem=Mock()
            base=rush.STATE
            words=[123,0x2021,4096,4096,256,1,1,0,0,30,60]
            state={base+628:1,base+4096:123}
            state.update({base+2048+3*44+i*4:v for i,v in enumerate(words)})
            mem.read_u32.side_effect=lambda addr:state.get(addr,0)
            rush.BossRushMixin._sync_rush_rewards(owner,mem)
            self.assertFalse(owner.rush_journal.exists())
            state[base+628]=2
            rush.BossRushMixin._sync_rush_rewards(owner,mem)
            self.assertEqual(json.loads(owner.rush_journal.read_text())['profiles'],{'3':words})
            self.assertEqual(owner.rush_revision,2)

    def test_death_persisted_before_game_closes(self):
        with TemporaryDirectory() as tmp:
            mem=Mock()
            state={rush.STATE:native_entrances.SIGNATURE,rush.STATE+540:2,rush.STATE+512:2}
            mem.read_u32.side_effect=lambda addr:state.get(addr,0)
            journal=Path(tmp)/'attempt.json'
            owner=Mock(rush_pending=None,rush_record=dict(lost=0,won=0),rush_journal=journal)
            game=Mock()
            game.terminate.side_effect=lambda:self.assertIn('"lost": 2',journal.read_text())
            rush.BossRushMixin._rush_poll(owner,mem,game)
            game.terminate.assert_called_once()

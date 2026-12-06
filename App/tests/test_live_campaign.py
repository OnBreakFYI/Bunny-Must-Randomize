import ctypes
import unittest
from unittest.mock import Mock, patch

import BMD_Randomizer as core
from tracking_health import ProcessingHealth


class LiveCampaignTests(unittest.TestCase):
    def test_live_mode_uses_native_flag_for_selected_slot(self):
        slot_addr = core.IMAGE_BASE + core.OFF_PLAYER_SLOT
        flags_addr = core.IMAGE_BASE + core.OFF_SLOT_FLAGS + 4 * 7
        values = {slot_addr: 7, flags_addr: 0x8981}
        mem = Mock()
        mem.read_u32.side_effect = values.__getitem__
        self.assertEqual(core.read_game_mode(mem), 0)
        values[flags_addr] |= core.CHELSEA_SLOT_FLAG
        self.assertEqual(core.read_game_mode(mem), 1)
        self.assertIsNone(core.read_game_mode(mem, 0xFFFFFFFF))

    def test_save_preview_is_inactive_until_gameplay(self):
        values = {
            core.IMAGE_BASE + core.OFF_PLAYER_SLOT: 7,
            core.IMAGE_BASE + core.OFF_PLAYER_ENTITY: 1,
            core.IMAGE_BASE + core.OFF_CURRENT_ROOM: 42,
            core.GAMEPLAY_HEARTBEAT_ADDR: 0,
        }
        mem = Mock()
        mem.read_u32.side_effect = values.__getitem__
        snapshot = core.gameplay_snapshot(mem)
        self.assertIsNone(snapshot["gamemode"])
        self.assertFalse(snapshot["active"])
        mem.read_i32.assert_not_called()

    def test_read_failure_reports_partial_bytes_and_region(self):
        mem = core.WinProcessMemory.__new__(core.WinProcessMemory)
        mem.handle = 1
        mem.kernel32 = Mock()

        def query(handle, addr, out, size):
            info = out._obj
            info.BaseAddress = 0x190000
            info.RegionSize = 0x10000
            info.State = 0x1000
            info.Protect = 0x104  # read/write with PAGE_GUARD
            return ctypes.sizeof(info)

        def read(handle, addr, buf, size, got):
            buf._obj[0] = 0xA4
            got._obj.value = 1
            return False

        mem.kernel32.VirtualQueryEx.side_effect = query
        mem.kernel32.ReadProcessMemory.side_effect = read
        with patch.object(ctypes, "get_last_error", return_value=299, create=True):
            with self.assertRaisesRegex(OSError, r"bytes=a4 \(1/4\).*committed=True readable=False"):
                mem.read_u32(core.LEGACY_MODE_PROBE_ADDR)
        self.assertIn("bytes=not read", mem.describe_word(core.LEGACY_MODE_PROBE_ADDR))
        self.assertEqual(mem.kernel32.ReadProcessMemory.call_count, 1)

    def test_sustained_failure_remains_five_seconds(self):
        health = ProcessingHealth()
        error = OSError(299, "tracking read failed")
        self.assertFalse(health.failed(10, error))
        self.assertFalse(health.failed(14.999, error))
        self.assertTrue(health.failed(15, error))
        health.success()
        self.assertFalse(health.failed(20, error))

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import queue
import random
import shutil
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from launcher_widgets import seed_row, option_row, status_line
from tkinter import filedialog, messagebox, ttk

APP_NAME = "Bunny Must Randomize"
VERSION = "1.0.1"
APWORLD_VERSION = "1.0.0"
TESTED_AP_VERSION = "0.6.7"
SUPPORTED_EXE_SHA256 = "ec7e58bb26c4312ef7e9ea196e5026e3e46b51add4e5a02355267bb542b5a5a9"
IMAGE_BASE = 0x00400000

APP_DIR = Path(__file__).resolve().parent
from install_layout import layout, migrate_legacy
INSTALL_DIR, BASE_DIR = layout(APP_DIR)
ASSET_DIR = APP_DIR / "assets"
from game_map_assets import ROOM_CACHE as MAP_TEMPLATE_DIR, prepare_room_files
MAPPING_PATH = ASSET_DIR / "bunny_mapping.json"
RUNTIME_DIR = BASE_DIR / "Runtime"
OVERRIDE_DIR = RUNTIME_DIR / "bmddat"
SEEDS_DIR = BASE_DIR / "Generated"
CONFIG_PATH = BASE_DIR / "launcher_config.json"

LEGACY_MODE_PROBE_ADDR = 0x0019FEA4  # Diagnostic only
ADDR_CHARACTER_PROGRESS = 0x03174440
OFF_ENTITY_TYPE_FLAGS = 0x00B6A888
OFF_HP_CUR = 0x00B6E708
OFF_HP_MAX = 0x00B6EA28
ENTITY_SLOT_COUNT = 200

REQUIRED_GAME_FILES = [
    "bunnymustdie.exe",
    "bmddat.dat",
    "bmdbgm.dat",
    "bmdbgma.dat",
    "bmdvo.dat",
    "steam_api.dll",
    "steam_appid.txt",
    "bunny.ini",
]
OPTIONAL_GAME_FILES = ["installscript.vdf"]

# Confirmed static patch for this exact EXE build.
LOOSE_FILE_PRIORITY_OFFSET = 0xF76
LOOSE_FILE_PRIORITY_ORIGINAL = 0x00
LOOSE_FILE_PRIORITY_PATCHED = 0x01

# Fake-AP pickup patch for this exact EXE build.
#
# v0.7 abandons synthetic item IDs for the in-game pickup renderer entirely.
# Every AP location is written into its map as a REAL Bunny Doll pickup:
#
#     map entity type = 3
#     item parameter  = 40
#
# That means Bunny Must Die itself performs the complete, known-good Bunny Doll
# spawn/render/update path. AP identity is kept OUTSIDE the item ID and is
# determined by the launcher's manifest using:
#
#     gamemode + room + exact mapped X/Y
#
# Two tiny runtime patches are required while Fake AP mode is active:
#
# 1) Bunny Doll duplicate-spawn bypass:
#    item IDs 40..63 normally disappear if their ownership bit is already set.
#    We bypass that ownership check so any number of AP checks can coexist even
#    though they all visually use item 40.
#
# 2) Bunny Doll collision diversion:
#    when the resulting internal item class is 9 (the Doll/Elixir class), skip
#    the vanilla Doll grant/counter update and instead show the dedicated AP
#    check textbox. No vanilla BMD item is granted.
#
# No custom graphics, no graphics-table edits, and no synthetic IDs ever enter
# the renderer.

AP_CHECK_MESSAGE_ID = 127
AP_MAP_ITEM_ID = 40  # real Bunny Doll / Elixir pickup parameter

# VA 0x424A79: jge 0x424A91
# Force the jump so item IDs 40..63 skip their owned-bit early return.
AP_DOLL_DUP_BYPASS_OFFSET = 0x23E79
AP_DOLL_DUP_BYPASS_ORIGINAL = bytes.fromhex("7D 16")
AP_DOLL_DUP_BYPASS_PATCHED = bytes.fromhex("EB 16")

# VA 0x424C87: cmp ebp,16 / jne 424CED
# Divert through a code cave that treats internal class 9 as an AP check.
AP_PICKUP_BRANCH_OFFSET = 0x24087
AP_PICKUP_BRANCH_ORIGINAL = bytes.fromhex("83 FD 16 75 61")
AP_PICKUP_BRANCH_PATCHED = bytes.fromhex("E9 04 61 1A 00")  # -> 0x5CAD90

# Code cave at VA 0x5CAD90. If EBP==9, show message 127 and jump directly to
# the normal message/cleanup tail at 0x424E98. Otherwise reproduce the original
# cmp ebp,16 branch exactly.
AP_CAVE_OFFSET = 0x1CA190
AP_CAVE_PATCHED = bytes.fromhex(
    "83 FD 09 "                  # cmp ebp,9
    "75 0E "                     # jne normal
    "8B 15 A0 98 E2 01 "         # mov edx,[01E298A0]  player slot
    "6A 7F "                     # push 127
    "5D "                        # pop ebp
    "E9 F5 A0 E5 FF "            # jmp 00424E98
    "83 FD 16 "                  # normal: cmp ebp,16
    "0F 85 41 9F E5 FF "         # jne 00424CED
    "E9 DB 9E E5 FF"             # jmp 00424C8C
)
AP_CAVE_ORIGINAL = b"\x00" * len(AP_CAVE_PATCHED)

# AP weapon-location pickup patch. In Checks mode the five vanilla Bunny
# weapons remain visually/physically vanilla. Collision is diverted before the
# normal equip/grant code, records which weapon was touched in a tiny writable
# scratch area, shows the same generic AP-check message, then performs normal
# pickup cleanup. Normal mode restores the original bytes.
WEAPON_PICKUP_CHECK_OFFSET = 0x24128
WEAPON_PICKUP_CHECK_ORIGINAL = bytes.fromhex("8D 75 09 E8 A0")
WEAPON_PICKUP_CHECK_PATCHED = bytes.fromhex("E9 93 60 1A 00")  # -> 0x5CADC0
WEAPON_CHECK_CAVE_OFFSET = 0x1CA1C0
WEAPON_CHECK_CAVE_PATCHED = bytes.fromhex(
    "8B 15 A0 98 E2 01 "      # mov edx,[01E298A0] player save slot
    "8D 4D 0B "               # lea ecx,[ebp+0B] -> native weapon bit 24..28
    "B8 01 00 00 00 "         # mov eax,1
    "D3 E0 "                  # shl eax,cl
    "8D 0C 95 48 6A F7 00 "   # lea ecx,[edx*4+00F76A48]
    "85 01 "                  # test [ecx],eax
    "75 1A "                  # jne already_checked
    "09 01 "                  # or [ecx],eax
    "8B C5 "                  # mov eax,ebp
    "83 E8 0D "               # sub eax,13 -> weapon mode 0..4
    "A3 F4 21 71 00 "         # mov [007121F4],eax
    "FF 05 F8 21 71 00 "      # inc dword [007121F8]
    "6A 7F "                  # push AP check message 127
    "5D "                     # pop ebp
    "E9 A3 A0 E5 FF "         # jmp 00424E98 native message + cleanup
    "E9 B0 A0 E5 FF"          # already_checked: jmp 00424EAA cleanup
)
WEAPON_CHECK_CAVE_ORIGINAL = b"\x00" * len(WEAPON_CHECK_CAVE_PATCHED)
AP_LAST_WEAPON_CHECK_ADDR = 0x007121F4
AP_WEAPON_CHECK_SERIAL_ADDR = 0x007121F8

# Definitive menu/gameplay discriminator.
#
# VA 0x42A204 is the only static caller of the live gameplay/player-update
# routine at VA 0x440B40. Save selection can populate player/save memory, but
# it does not execute this update loop. Redirect through a tiny wrapper that
# increments a private heartbeat and then calls the original routine.
GAMEPLAY_HEARTBEAT_ADDR = 0x007121E0

# Definitive live-player simulation heartbeat.
# Function VA 0x0044BC10 .. 0x0044F480, file offset 0x4B010.
# This function contains movement/collision, HP/death processing and the
# Chelsea Elixir branch itself.
GAMEPLAY_PROLOGUE_OFFSET = 0x4B010
GAMEPLAY_PROLOGUE_ORIGINAL = bytes.fromhex("83 EC 64 53 55")
GAMEPLAY_PROLOGUE_PATCHED = bytes.fromhex("E9 2B F1 17 00")  # jmp 005CAD40

GAMEPLAY_WRAPPER_OFFSET = 0x1CA140  # VA 005CAD40
GAMEPLAY_WRAPPER_PATCHED = bytes.fromhex(
    "FF 05 E0 21 71 00 "      # inc dword [007121E0]
    "83 EC 64 "               # displaced: sub esp,64
    "53 "                     # displaced: push ebx
    "55 "                     # displaced: push ebp
    "E9 C5 0E E8 FF"          # jmp 0044BC15
)
GAMEPLAY_WRAPPER_ORIGINAL = b"\x00" * len(GAMEPLAY_WRAPPER_PATCHED)

# Bunny live-player simulation heartbeat.
# The common dispatcher at 0x440C97/0x440CAA chooses between:
#   Chelsea -> 0x44BC10
#   Bunny   -> 0x444D00
#
# Chelsea is intentionally left untouched from v1.1.4. This second hook makes
# Bunny advance the same gameplay heartbeat.
BUNNY_GAMEPLAY_PROLOGUE_OFFSET = 0x44100   # VA 00444D00
BUNNY_GAMEPLAY_PROLOGUE_ORIGINAL = bytes.fromhex("83 EC 7C A1 8C E6 BE 00")
BUNNY_GAMEPLAY_PROLOGUE_PATCHED = bytes.fromhex(
    "E9 5B 60 18 00 "         # jmp 005CAD60
    "90 90 90"                # pad the 8 displaced bytes
)

BUNNY_GAMEPLAY_WRAPPER_OFFSET = 0x1CA160  # VA 005CAD60
BUNNY_GAMEPLAY_WRAPPER_PATCHED = bytes.fromhex(
    "FF 05 E0 21 71 00 "      # inc dword [007121E0]
    "83 EC 7C "               # displaced: sub esp,7C
    "A1 8C E6 BE 00 "         # displaced: mov eax,[00BEE68C]
    "E9 95 9F E7 FF"          # jmp 00444D08
)
BUNNY_GAMEPLAY_WRAPPER_ORIGINAL = b"\x00" * len(BUNNY_GAMEPLAY_WRAPPER_PATCHED)

# Exact Chelsea Elixir activation event.
#
# Native death logic at 0x44F112 computes:
#   [slot*4+0xF70008] - [player_entity*4+0xF75DC8]
# and only takes the Elixir branch when the result is >0. VA 0x44F133 is on
# that branch immediately before the game sets textbox 91:
#   Your "Elixir" activates, restoring your Life Power.
ELIXIR_EVENT_COUNTER_ADDR = 0x007121E8
ELIXIR_TRIGGER_CALL_OFFSET = 0x4E533
ELIXIR_TRIGGER_CALL_ORIGINAL = bytes.fromhex("E8 C8 76 FB FF")  # call 00406800
ELIXIR_TRIGGER_CALL_PATCHED = bytes.fromhex("E8 E8 BB 17 00")   # call 005CAD20
ELIXIR_WRAPPER_OFFSET = 0x1CA120
ELIXIR_WRAPPER_PATCHED = bytes.fromhex(
    "FF 05 E8 21 71 00 "      # inc dword [007121E8]
    "E8 D5 BA E3 FF "         # call original 00406800
    "C3"
)
ELIXIR_WRAPPER_ORIGINAL = b"\x00" * len(ELIXIR_WRAPPER_PATCHED)

# Stable offsets discovered in this build / confirmed by the old scripts and disassembly.
OFF_PLAYER_SLOT = 0x01A298A0
# The native gameplay dispatcher at VA 0x440B49 / 0x440C81 uses bit 9
# of this image-backed slot word to select the character simulation.
OFF_SLOT_FLAGS = 0x00B6CAE8
CHELSEA_SLOT_FLAG = 0x200
OFF_PLAYER_ENTITY = 0x01A29F00
OFF_CURRENT_ROOM = 0x0122081C
OFF_X = 0x00B6ABA8
OFF_Y = 0x00B6AEC8
OFF_MESSAGE_ACTIVE = 0x00B6C4A8
OFF_MESSAGE_ID = 0x00B6ABA8
OFF_BITS_HI = 0x00B76728
OFF_BITS_MID = 0x00B6BE68
OFF_BITS_LOW2 = 0x00B6C188

SAFE_RECEIVE_ITEMS = {
    0: "Running Sandals",
    1: "Doctor N's Strange Shoes",
    2: "Hyper Heels",
    3: "Dynamite Body",
    4: "Blazing Orb",
    5: "Abyss Orb",
    6: "Verdant Orb",
    7: "Storm Orb",
    8: "Gears of the Past",
}

# ---------------------------------------------------------------------------
# Unified integration / diagnostics constants
# ---------------------------------------------------------------------------
OFF_TIME_CUR = 0x00B70C88
OFF_TIME_MAX = 0x00B70FA8
OFF_DOLLS = 0x00B70008
OFF_ELIXIR_TRACKER = 0x00B75DC8  # subtracted from OFF_DOLLS by native Chelsea death logic
OFF_WEAPON_CURRENT = 0x00B72268
OFF_WEAPON_BITS = 0x00B76A48
OFF_PHASE_COUNTER = 0x00B741A8
OFF_ENTITY_STATE = 0x00B6F388
OFF_ENTITY_STATE_TIMER = 0x00B6F6A8
OFF_BOSS_FLAGS = OFF_WEAPON_BITS

BUNNY_WEAPON_ITEMS = {
    32: "Sylph Shooter",
    33: "Spike Hammer",
    34: "Faust Samurai",
    35: "Black Wing",
    36: "Roppongi Missiles",
}

# Active weapon selector values, including deliberately unused/debug modes.
BUNNY_WEAPON_MODES = {
    0: "Sylph Shooter",
    1: "Spike Hammer",
    2: "Faust Samurai",
    3: "Black Wing",
    4: "Roppongi Missiles",
    5: "Boulder Bomb",
    6: "Throwing Swords",
    7: "Chelsea",
    8: "Exploding Hands",
    9: "Admin",
}

BOSS_NAMES = {
    (0, 5): "El Bobonboi",
    (0, 9): "Pure Aahaah",
    (0, 29): "Moon Shadow Endymion",
    (0, 30): "Nuko do Maron",
    (0, 43): "Selene Millfall",
    (0, 44): "Baron Bramdeau",
    (0, 63): "Pope Cucurbita",
    (0, 65): "Lord Pumpkish",
    (0, 67): "Choker Joker",
    (0, 69): "Halloween Alice",
    (0, 79): "Chelsea Mamanaju",
    (1, 5): "El Bobonboi",
    (1, 9): "Pure Aahaah",
    (1, 29): "Moon Shadow Endymion",
    (1, 30): "Nuko do Maron",
    (1, 43): "Selene Millfall",
    (1, 44): "Baron Bramdeau",
    (1, 56): "Eyes of Thirteen Sages",
    (1, 63): "Pope Cucurbita",
    (1, 65): "Lord Pumpkish",
    (1, 67): "Choker Joker",
    (1, 69): "Halloween Alice",
    (1, 79): "Force Gear",
    (1, 82): "DeChronus",
}
BOSS_ROOMS = {
    gm: {room for (mode, room), _name in BOSS_NAMES.items() if mode == gm}
    for gm in (0, 1)
}
BOSS_NAME_TO_ROOM = {
    gm: {name: room for (mode, room), name in BOSS_NAMES.items() if mode == gm}
    for gm in (0, 1)
}
BOSS_FLAG_NAMES = {
    0: {
        8: "El Bobonboi", 9: "Pure Aahaah", 10: "Nuko do Maron",
        11: "Baron Bramdeau", 12: "Halloween Alice", 14: "Chelsea Mamanaju",
        15: "Moon Shadow Endymion", 16: "Selene Millfall", 17: "Pope Cucurbita",
        18: "Lord Pumpkish", 19: "Choker Joker",
    },
    1: {
        8: "El Bobonboi", 9: "Pure Aahaah", 10: "Nuko do Maron",
        11: "Baron Bramdeau", 12: "Halloween Alice", 13: "Eyes of Thirteen Sages",
        14: "Bunny Honeywhite", 15: "Moon Shadow Endymion", 16: "Selene Millfall",
        17: "Pope Cucurbita", 18: "Lord Pumpkish", 19: "Choker Joker",
    },
}
BOSS_META = {
    (0, 5):  ("El Bobonboi",          14, 400),
    (1, 5):  ("El Bobonboi",          14, 400),
    (0, 9):  ("Pure Aahaah",          21, 800),
    (1, 9):  ("Pure Aahaah",          21, 800),
    (0, 29): ("Moon Shadow Endymion", 28, 320),
    (1, 29): ("Moon Shadow Endymion", 28, 320),
    (0, 30): ("Nuko do Maron",        29, 800),
    (1, 30): ("Nuko do Maron",        29, 800),
    (0, 43): ("Selene Millfall",      38, 320),
    (1, 43): ("Selene Millfall",      38, 320),
    (0, 44): ("Baron Bramdeau",       41, 1200),
    (1, 44): ("Baron Bramdeau",       41, 1200),
    (1, 56): ("Eyes of Thirteen Sages", 48, 800),
    (0, 63): ("Pope Cucurbita",       51, 320),
    (1, 63): ("Pope Cucurbita",       51, 320),
    (0, 65): ("Lord Pumpkish",        52, 800),
    (1, 65): ("Lord Pumpkish",        52, 800),
    (0, 67): ("Choker Joker",         53, 700),
    (1, 67): ("Choker Joker",         53, 700),
    (0, 69): ("Halloween Alice",      47, 800),
    (1, 69): ("Halloween Alice",      47, 800),
    (0, 79): ("Chelsea Mamanaju",     56, 500),
    (1, 82): ("DeChronus",            96, 1200),
}
FORCE_GEAR_CONTROLLER_TYPE = 98
BUNNY_HONEYWHITE_TYPE = 95

DECHRONUS_TYPE = 96
DECHRONUS_SCRIPTED_DEATH_STATE = 12
DECHRONUS_RESCUE_STATE = 13
DECHRONUS_FINAL_PHASE_STATE = 14
DECHRONUS_DEFEAT_STATE = 20
DECHRONUS_STATE_LABELS = {
    10: "first lethal / phase transition",
    12: "scripted player-death phase",
    13: "scripted rescue/dialogue",
    14: "final combat initialization",
    20: "final lethal / boss completion",
    21: "post-victory ending",
}

DEBUG_LOG_NAME = "bmd_debug.log"
CHECKS_LOG_NAME = "checks_sent.log"



def raw_mapping() -> list[dict]:
    return json.loads(MAPPING_PATH.read_text(encoding="utf-8"))


def strip_mode_prefix(name: str) -> str:
    if name.startswith("(Bunny) "):
        return name[len("(Bunny) "):]
    if name.startswith("(Chelsea) "):
        return name[len("(Chelsea) "):]
    return name


def item_catalog(gamemode: int) -> list[tuple[int, str]]:
    rows = [
        r for r in raw_mapping()
        if r.get("category") == "item" and int(r.get("gamemode", -1)) == gamemode
    ]
    items = {
        int(r["item_index"]): strip_mode_prefix(str(r["location_name"]))
        for r in rows
    }
    return sorted(items.items())


def popup_message_id(gamemode: int, iid: int) -> int:
    if gamemode == 0:
        if 0 <= iid <= 8:
            return iid
        if 12 <= iid <= 19:
            return 10
        if 22 <= iid <= 31:
            return 11
        if 32 <= iid <= 36:
            return 34 + (iid - 32)
        if 40 <= iid <= 62:
            return 9
    else:
        if 0 <= iid <= 7:
            return 39 + iid
        if 12 <= iid <= 19:
            return 10
        if 22 <= iid <= 31:
            return 89
        if 40 <= iid <= 59:
            return 94
        if 64 <= iid <= 67:
            return 4 + (iid - 64)
    raise RuntimeError(f"No native popup mapping for mode={gamemode}, item={iid}")



def persistent_flag_locations(iid: int, slot: int) -> list[tuple[int, int]]:
    """Authoritative unique-item ownership flags.

    For IDs below 32, OFF_BITS_HI is persistent acquisition state.
    OFF_BITS_LOW2 is a runtime/form mirror and can legitimately clear,
    including Dynamite Body when Bunny returns to normal form.
    """
    if 0 <= iid < 32:
        return [(IMAGE_BASE + OFF_BITS_HI + slot * 4, 1 << iid)]
    return regular_flag_locations(iid, slot)


def grant_flag_locations(gamemode: int, iid: int, slot: int) -> list[tuple[int, int]]:
    """Flags to write on the one real grant."""
    if 0 <= iid < 32:
        flags = [(IMAGE_BASE + OFF_BITS_HI + slot * 4, 1 << iid)]
        if gamemode == 0:
            flags.append((IMAGE_BASE + OFF_BITS_LOW2 + slot * 4, 1 << iid))
        return flags
    return regular_flag_locations(iid, slot)


def regular_flag_locations(iid: int, slot: int) -> list[tuple[int, int]]:
    if iid > 0x3F:
        n = iid - 0x38
        if not 0 <= n < 32:
            raise RuntimeError(f"Unsupported high item ID {iid}")
        return [(IMAGE_BASE + OFF_BITS_HI + slot * 4, 1 << n)]
    if iid >= 0x28:
        n = iid - 0x28
        return [(IMAGE_BASE + OFF_BITS_MID + slot * 4, 1 << n)]
    if iid >= 32:
        raise RuntimeError("Weapon IDs use the separate weapon bitfield.")
    return [
        (IMAGE_BASE + OFF_BITS_HI + slot * 4, 1 << iid),
        (IMAGE_BASE + OFF_BITS_LOW2 + slot * 4, 1 << iid),
    ]


def is_weapon(gamemode: int, iid: int) -> bool:
    return gamemode == 0 and iid in BUNNY_WEAPON_ITEMS


def boss_key(gamemode: int, room: int, name: str) -> str:
    return f"{gamemode}:{room}:{name}"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def map_number(gamemode: int, room_id: int) -> int:
    return room_id if gamemode == 0 else 88 + room_id


def crypt_map(data: bytes, number: int) -> bytes:
    if len(data) % 4:
        raise ValueError(f"map{number:03d}.dat has non-dword length {len(data)}")
    out = bytearray(data)
    seed = number & 0xFFFFFFFF
    for off in range(0, len(out), 4):
        seed = (seed * 0x41C64E6D + 0x33BD) & 0xFFFFFFFF
        hi = seed & 0xFFFF
        seed = (seed * 0x41C64E6D + 0x33BD) & 0xFFFFFFFF
        lo = seed & 0xFFFF
        key = ((hi << 16) | lo) & 0xFFFFFFFF
        value = struct.unpack_from("<I", out, off)[0] ^ key
        struct.pack_into("<I", out, off, value)
    return bytes(out)


def load_mapping() -> list[dict]:
    data = json.loads(MAPPING_PATH.read_text(encoding="utf-8"))
    return [r for r in data if r.get("category") == "item" and r.get("gamemode") in (0, 1)]


def find_pickup_offset(decrypted: bytes, item_index: int) -> tuple[int, int, int]:
    words = struct.unpack("<%dI" % (len(decrypted) // 4), decrypted)
    hits: list[tuple[int, int, int]] = []
    start = 32 + words[1] * words[2]
    for i in range(start, start + 480, 4):
        if words[i] != 3 or words[i + 3] != item_index:
            continue
        x, y = words[i + 1], words[i + 2]
        if x < 10000 and y < 10000:
            hits.append((i * 4, x, y))
    if len(hits) != 1:
        raise RuntimeError(
            f"Expected exactly one type-3 pickup for item {item_index}, found {len(hits)}: {hits}"
        )
    return hits[0]


def find_pickup_exact(decrypted: bytes, x: int, y: int, item_index: int) -> int:
    words = struct.unpack("<%dI" % (len(decrypted) // 4), decrypted)
    hits = []
    start = 32 + words[1] * words[2]
    for i in range(start, start + 480, 4):
        if words[i] == 3 and words[i + 1] == x and words[i + 2] == y and words[i + 3] == item_index:
            hits.append(i * 4)
    if len(hits) != 1:
        raise RuntimeError(f"Expected one pickup at ({x},{y}) item {item_index}, got {len(hits)}")
    return hits[0]


def validate_assets() -> tuple[int, list[str]]:
    records = load_mapping()
    errors: list[str] = []
    count = 0
    for r in records:
        gm = int(r["gamemode"])
        room = int(r["room_id"])
        iid = int(r["item_index"])
        mn = map_number(gm, room)
        path = MAP_TEMPLATE_DIR / f"map{mn:03d}.dat"
        if not path.exists():
            errors.append(f"Missing {path.name} for {r['location_name']}")
            continue
        try:
            dec = crypt_map(path.read_bytes(), mn)
            find_pickup_offset(dec, iid)
            count += 1
        except Exception as exc:
            errors.append(f"{r['location_name']} / {path.name}: {exc}")
    return count, errors


def validate_game_folder(folder: Path) -> tuple[bool, str]:
    missing = [name for name in REQUIRED_GAME_FILES if not (folder / name).exists()]
    if missing:
        return False, "Missing required files:\n" + "\n".join(missing)
    digest = sha256(folder / "bunnymustdie.exe")
    if digest.lower() != SUPPORTED_EXE_SHA256.lower():
        return False, (
            "Unsupported bunnymustdie.exe build.\n\n"
            f"Expected SHA-256:\n{SUPPORTED_EXE_SHA256}\n\n"
            f"Found:\n{digest}\n\n"
            "This build intentionally refuses to patch unknown EXEs."
        )
    prepare_room_files(folder, MAP_TEMPLATE_DIR)
    return True, "Game folder and room data verified."


def patch_runtime_exe(exe_path: Path, mode='Local') -> None:
    from native_saves import SAVE
    filename=SAVE
    data = bytearray(exe_path.read_bytes())
    if len(data) <= LOOSE_FILE_PRIORITY_OFFSET:
        raise RuntimeError("EXE is unexpectedly small")

    current = data[LOOSE_FILE_PRIORITY_OFFSET]
    if current not in (LOOSE_FILE_PRIORITY_ORIGINAL, LOOSE_FILE_PRIORITY_PATCHED):
        raise RuntimeError(f"Unexpected byte at 0x{LOOSE_FILE_PRIORITY_OFFSET:X}: 0x{current:02X}")
    data[LOOSE_FILE_PRIORITY_OFFSET] = LOOSE_FILE_PRIORITY_PATCHED

    for encoding in ('ascii','utf-16le'):
        original='bmd_data.cfg'.encode(encoding)
        replacement=filename.encode(encoding)
        if len(original)!=len(replacement):raise AssertionError('Invalid save filename length')
        if data.count(original)==1:
            data=data.replace(original,replacement)
        elif data.count(replacement)!=1:
            raise RuntimeError(f'Unexpected {encoding} save filename in game executable.')

    exe_path.write_bytes(data)




def read_game_mode(mem: "WinProcessMemory", slot: int | None = None) -> int | None:
    if slot is None:
        slot = mem.read_u32(IMAGE_BASE + OFF_PLAYER_SLOT)
    if not 0 <= slot < 256:
        return None
    flags = mem.read_u32(IMAGE_BASE + OFF_SLOT_FLAGS + slot * 4)
    return int(bool(flags & CHELSEA_SLOT_FLAG))


def gameplay_snapshot(mem: "WinProcessMemory") -> dict:
    """Read a gameplay snapshot with a menu/save-preview safety gate."""
    room = int(mem.read_u32(IMAGE_BASE + OFF_CURRENT_ROOM))
    pidx = int(mem.read_u32(IMAGE_BASE + OFF_PLAYER_ENTITY))
    slot = int(mem.read_u32(IMAGE_BASE + OFF_PLAYER_SLOT))
    gm = read_game_mode(mem, slot) if mem.read_u32(GAMEPLAY_HEARTBEAT_ADDR) else None

    active = False
    hp = 0
    max_hp = 0
    entity_flags = 0
    if gm in (0, 1) and 0 <= room < 256 and 0 <= pidx < ENTITY_SLOT_COUNT and 0 <= slot < ENTITY_SLOT_COUNT:
        entity_flags = int(mem.read_u32(IMAGE_BASE + OFF_ENTITY_TYPE_FLAGS + pidx * 4))
        hp = int(mem.read_i32(IMAGE_BASE + OFF_HP_CUR + pidx * 4))
        max_hp = int(mem.read_i32(IMAGE_BASE + OFF_HP_MAX + pidx * 4))
        # Do not use the entity 0x2000 bit as a player-gameplay gate. It is valid
        # for scanning normal entities/bosses but was not reliable for the player
        # entity and caused v0.9 to suppress every live event.
        active = 0 < max_hp <= 10000 and -1000 <= hp <= max_hp

    return {
        "active": active,
        "gamemode": gm,
        "room": room,
        "player_entity": pidx,
        "player_slot": slot,
        "hp": hp,
        "max_hp": max_hp,
        "entity_flags": entity_flags,
    }


def set_fake_ap_pickup_patch(enabled: bool) -> None:
    exe_path = RUNTIME_DIR / "bunnymustdie_rando.exe"
    data = bytearray(exe_path.read_bytes())

    # 1) Let repeated literal Bunny Doll pickups spawn even after one has been checked.
    cur = bytes(data[AP_DOLL_DUP_BYPASS_OFFSET:AP_DOLL_DUP_BYPASS_OFFSET + 2])
    wanted = AP_DOLL_DUP_BYPASS_PATCHED if enabled else AP_DOLL_DUP_BYPASS_ORIGINAL
    if cur not in {AP_DOLL_DUP_BYPASS_ORIGINAL, AP_DOLL_DUP_BYPASS_PATCHED}:
        raise RuntimeError(
            f"Unexpected Doll duplicate bytes at 0x{AP_DOLL_DUP_BYPASS_OFFSET:X}: {cur.hex(' ')}"
        )
    data[AP_DOLL_DUP_BYPASS_OFFSET:AP_DOLL_DUP_BYPASS_OFFSET + 2] = wanted

    # 2) Divert Doll/Elixir-class collisions to the AP check textbox/cleanup tail.
    cur = bytes(data[AP_PICKUP_BRANCH_OFFSET:AP_PICKUP_BRANCH_OFFSET + 5])
    wanted = AP_PICKUP_BRANCH_PATCHED if enabled else AP_PICKUP_BRANCH_ORIGINAL
    if cur not in {AP_PICKUP_BRANCH_ORIGINAL, AP_PICKUP_BRANCH_PATCHED}:
        raise RuntimeError(
            f"Unexpected AP pickup bytes at 0x{AP_PICKUP_BRANCH_OFFSET:X}: {cur.hex(' ')}"
        )
    data[AP_PICKUP_BRANCH_OFFSET:AP_PICKUP_BRANCH_OFFSET + 5] = wanted

    # 3) Install/remove the tiny Doll collision dispatcher.
    cave_cur = bytes(data[AP_CAVE_OFFSET:AP_CAVE_OFFSET + len(AP_CAVE_PATCHED)])
    cave_wanted = AP_CAVE_PATCHED if enabled else AP_CAVE_ORIGINAL
    if cave_cur not in {AP_CAVE_ORIGINAL, AP_CAVE_PATCHED}:
        raise RuntimeError(f"Unexpected AP code-cave bytes at 0x{AP_CAVE_OFFSET:X}")
    data[AP_CAVE_OFFSET:AP_CAVE_OFFSET + len(AP_CAVE_PATCHED)] = cave_wanted

    exe_path.write_bytes(data)

def set_weapon_pickup_checks(enabled: bool) -> None:
    exe_path = RUNTIME_DIR / "bunnymustdie_rando.exe"
    data = bytearray(exe_path.read_bytes())

    n = len(WEAPON_PICKUP_CHECK_ORIGINAL)
    cur = bytes(data[WEAPON_PICKUP_CHECK_OFFSET:WEAPON_PICKUP_CHECK_OFFSET + n])
    wanted = WEAPON_PICKUP_CHECK_PATCHED if enabled else WEAPON_PICKUP_CHECK_ORIGINAL
    if cur not in {WEAPON_PICKUP_CHECK_ORIGINAL, WEAPON_PICKUP_CHECK_PATCHED}:
        raise RuntimeError(
            f"Unexpected weapon-pickup bytes at 0x{WEAPON_PICKUP_CHECK_OFFSET:X}: {cur.hex(' ')}"
        )
    data[WEAPON_PICKUP_CHECK_OFFSET:WEAPON_PICKUP_CHECK_OFFSET + n] = wanted

    cave_n = len(WEAPON_CHECK_CAVE_PATCHED)
    cave_cur = bytes(data[WEAPON_CHECK_CAVE_OFFSET:WEAPON_CHECK_CAVE_OFFSET + cave_n])
    cave_wanted = WEAPON_CHECK_CAVE_PATCHED if enabled else WEAPON_CHECK_CAVE_ORIGINAL
    if cave_cur not in {WEAPON_CHECK_CAVE_ORIGINAL, WEAPON_CHECK_CAVE_PATCHED}:
        raise RuntimeError("Unexpected weapon-check code-cave bytes.")
    data[WEAPON_CHECK_CAVE_OFFSET:WEAPON_CHECK_CAVE_OFFSET + cave_n] = cave_wanted
    exe_path.write_bytes(data)


def set_native_session_hooks(enabled: bool = True, exe_path: Path | None = None) -> None:
    """Install/remove the gameplay-heartbeat and Chelsea-Elixir native hooks."""
    exe_path = exe_path or RUNTIME_DIR / "bunnymustdie_rando.exe"
    data = bytearray(exe_path.read_bytes())

    def site(offset: int, original: bytes, patched: bytes, label: str):
        cur = bytes(data[offset:offset + len(original)])
        wanted = patched if enabled else original
        if cur not in {original, patched}:
            raise RuntimeError(f"Unexpected {label} bytes at 0x{offset:X}: {cur.hex(' ')}")
        data[offset:offset + len(wanted)] = wanted

    def cave(offset: int, original: bytes, patched: bytes, label: str):
        n = len(patched)
        cur = bytes(data[offset:offset + n])
        wanted = patched if enabled else original
        if cur not in {original, patched}:
            raise RuntimeError(f"Unexpected {label} code-cave bytes.")
        data[offset:offset + n] = wanted

    site(GAMEPLAY_PROLOGUE_OFFSET, GAMEPLAY_PROLOGUE_ORIGINAL, GAMEPLAY_PROLOGUE_PATCHED, "Chelsea-live-player-hook")
    cave(GAMEPLAY_WRAPPER_OFFSET, GAMEPLAY_WRAPPER_ORIGINAL, GAMEPLAY_WRAPPER_PATCHED, "Chelsea-live-player-heartbeat")

    site(BUNNY_GAMEPLAY_PROLOGUE_OFFSET, BUNNY_GAMEPLAY_PROLOGUE_ORIGINAL, BUNNY_GAMEPLAY_PROLOGUE_PATCHED, "Bunny-live-player-hook")
    cave(BUNNY_GAMEPLAY_WRAPPER_OFFSET, BUNNY_GAMEPLAY_WRAPPER_ORIGINAL, BUNNY_GAMEPLAY_WRAPPER_PATCHED, "Bunny-live-player-heartbeat")

    site(ELIXIR_TRIGGER_CALL_OFFSET, ELIXIR_TRIGGER_CALL_ORIGINAL, ELIXIR_TRIGGER_CALL_PATCHED, "Elixir-hook")
    cave(ELIXIR_WRAPPER_OFFSET, ELIXIR_WRAPPER_ORIGINAL, ELIXIR_WRAPPER_PATCHED, "Elixir-event")
    exe_path.write_bytes(data)


def setup_runtime(game_folder: Path, mode='Local') -> None:
    ok, msg = validate_game_folder(game_folder)
    if not ok:
        raise RuntimeError(msg)

    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    OVERRIDE_DIR.mkdir(parents=True, exist_ok=True)
    SEEDS_DIR.mkdir(parents=True, exist_ok=True)

    for name in REQUIRED_GAME_FILES + OPTIONAL_GAME_FILES:
        src = game_folder / name
        if src.exists():
            dst = RUNTIME_DIR / ("bunnymustdie_rando.exe" if name == "bunnymustdie.exe" else name)
            shutil.copy2(src, dst)

    patch_runtime_exe(RUNTIME_DIR / "bunnymustdie_rando.exe",mode)
    set_fake_ap_pickup_patch(False)
    set_weapon_pickup_checks(False)
    set_native_session_hooks(True)



def prepare_runtime(game_folder, mode):
    prepare_room_files(game_folder, MAP_TEMPLATE_DIR)
    exe = RUNTIME_DIR / "bunnymustdie_rando.exe"
    missing = [n for n in REQUIRED_GAME_FILES[1:] if not (RUNTIME_DIR / n).exists()]
    if not exe.exists() or missing:
        setup_runtime(game_folder,mode)
        return

    # Fast update path: keep the large copied archives/save, but refresh
    # the small EXE every launch so the newest native hooks/caves are used.
    original_exe = game_folder / "bunnymustdie.exe"
    if not original_exe.exists():
        raise RuntimeError("Original bunnymustdie.exe is missing.")
    if sha256(original_exe) != SUPPORTED_EXE_SHA256:
        raise RuntimeError("Unsupported original executable. Validate the selected game folder.")
    shutil.copy2(original_exe, exe)
    patch_runtime_exe(exe,mode)
    set_fake_ap_pickup_patch(False)
    set_weapon_pickup_checks(False)
    set_native_session_hooks(True)


def clear_overrides() -> None:
    OVERRIDE_DIR.mkdir(parents=True, exist_ok=True)
    for p in OVERRIDE_DIR.glob("map*.dat"):
        p.unlink()
    for name in ["seed_manifest.json", "spoiler.txt", "fake_ap_manifest.json", "checked_locations.json", "ap_bible.json", "ap_state.json", "bmd00.png", "bmd02.png", "bmdmes.txt"]:
        p = OVERRIDE_DIR / name
        if p.exists():
            p.unlink()


from local_weapons import MODES as WEAPON_MODES, TorchShuffle


def generate_item_seed(seed: int, easy: bool = True, bunny_map_mode: str = 'Off', item_mode: str = 'Randomized', weapon_mode: str = 'Vanilla', *, report_stage=None) -> dict:
    records = load_mapping()
    if bunny_map_mode=='Vanilla':bunny_map_mode='Off'
    if item_mode=='Off':item_mode='Vanilla'
    if item_mode not in ('Vanilla','Randomized'):
        raise ValueError('Unknown local item mode')
    selected_modes = {0, 1}

    from bmd_logic.local import generate
    destinations = {}
    spheres = {}
    from bmd_logic.data import ITEMS
    legacy = {r['location_id']:r['legacy_location_id'] for r in ITEMS}
    chelsea_layout = None
    entrance_layout = None
    for gm in (0, 1):
        if report_stage:
            report_stage("Generating Bunny seed" if gm == 0 else "Generating Chelsea seed")
        if gm==0 and bunny_map_mode!='Off':
            from entrance_world import generate as generate_entrances
            entrance_layout,placed,waves=generate_entrances(seed,bunny_map_mode,easy,item_mode=='Vanilla')
        elif gm==1 and bunny_map_mode!='Off':
            from chelsea_world import generate as generate_chelsea
            chelsea_layout,placed,waves=generate_chelsea(seed,bunny_map_mode,easy,item_mode=='Vanilla')
        elif item_mode=='Vanilla':
            placed={r['location_id']:r['item_index'] for r in ITEMS if r['gamemode']==gm and r['category']=='item'}
            waves=[]
        else:
            placed, waves = generate(seed, gm, easy)
        if gm==0 and entrance_layout:
            from progression_hints import bunny_steps
            entrance_layout['hints']=bunny_steps(entrance_layout,placed,waves,easy)
        layout_for_hints=chelsea_layout if gm else entrance_layout
        if layout_for_hints:
            layout_for_hints['hint_placements']=placed
            layout_for_hints['easy']=easy
        destinations.update({legacy[lid]: iid for lid,iid in placed.items()})
        spheres[str(gm)] = waves

    if report_stage:
        report_stage("Writing game files")
    grouped: dict[int, list[dict]] = {}
    for r in records:
        gm = int(r["gamemode"])
        if gm not in selected_modes:
            continue
        mn = map_number(gm, int(r["room_id"]))
        grouped.setdefault(mn, []).append(r)

    shuffle = TorchShuffle(seed, weapon_mode)
    torches = []
    clear_overrides()
    set_fake_ap_pickup_patch(False)
    manifest_entries = []

    maps = set(grouped)
    if weapon_mode != "Vanilla":
        maps.update(range(86))
    for mn in sorted(maps):
        map_records = grouped.get(mn, ())
        template = MAP_TEMPLATE_DIR / f"map{mn:03d}.dat"
        dec = bytearray(crypt_map(template.read_bytes(), mn))
        located = []
        for r in map_records:
            original_item = int(r["item_index"])
            off, x, y = find_pickup_offset(bytes(dec), original_item)
            located.append((r, off, x, y))
        for r, off, x, y in located:
            new_item = destinations[int(r["location_id"])]
            struct.pack_into("<I", dec, off + 12, new_item)
            manifest_entries.append({
                "location_id": int(r["location_id"]),
                "gamemode": int(r["gamemode"]),
                "room_id": int(r["room_id"]),
                "map_number": mn,
                "x": x,
                "y": y,
                "location_name": r["location_name"],
                "original_item_index": int(r["item_index"]),
                "placed_item_index": new_item,
            })
        if mn < 86 and weapon_mode != "Vanilla":
            assignments = shuffle.apply(mn, dec)
            torches.extend(assignments)
            if not assignments and not map_records:
                continue
        (OVERRIDE_DIR / f"map{mn:03d}.dat").write_bytes(crypt_map(bytes(dec), mn))

    item_names: dict[tuple[int, int], str] = {}
    for r in records:
        name = str(r["location_name"])
        if name.startswith("(Bunny) "):
            name = name[len("(Bunny) "):]
        elif name.startswith("(Chelsea) "):
            name = name[len("(Chelsea) "):]
        item_names[(int(r["gamemode"]), int(r["item_index"]))] = name

    manifest_entries.sort(key=lambda x: x["location_id"])
    for e in manifest_entries:
        e["placed_item_name"] = item_names.get((e["gamemode"], e["placed_item_index"]), f"Item {e['placed_item_index']}")

    manifest = {
        "version": VERSION,
        "seed": seed,
        "randomized_modes": sorted(selected_modes) if item_mode=='Randomized' else [],
        "weapon_mode": weapon_mode, "weapon_torches": torches,
        "item_mode": item_mode, "bunny_map_mode": bunny_map_mode,
        "logic_version": "0.8.0", "logic_difficulty": "Easy" if easy else "Hard",
        "progression_spheres": spheres,
        "location_count": len(manifest_entries),
        "entries": manifest_entries,
    }
    if chelsea_layout:manifest['chelsea_entrances']=chelsea_layout
    if entrance_layout is not None:manifest['bunny_entrances']=entrance_layout

    suffix='_gears14' if easy else ''
    if entrance_layout or chelsea_layout:
        objective=bunny_map_mode.lower().replace(' ','_')
        suffix=f'_map{(entrance_layout or chelsea_layout)["version"]}_{objective}'
        if chelsea_layout:suffix+=f'_both_c{chelsea_layout["version"]}'
    if item_mode=='Vanilla':
        suffix += '_vanilla_items_v1710' if entrance_layout else '_vanilla_items'
    if weapon_mode != 'Vanilla':suffix+='_'+weapon_mode.lower().replace(' ','_')
    seed_dir = SEEDS_DIR / f"v2_{seed}_{'easy' if easy else 'hard'}{suffix}"
    seed_dir.mkdir(parents=True, exist_ok=True)
    manifest_text = json.dumps(manifest, indent=2, ensure_ascii=False)
    (seed_dir / "seed_manifest.json").write_text(manifest_text, encoding="utf-8")
    (OVERRIDE_DIR / "seed_manifest.json").write_text(manifest_text, encoding="utf-8")

    spoiler_lines = [f"Bunny Must Die Randomizer {VERSION}", f"Seed: {seed}", ""]
    if entrance_layout is not None:
        from entrance_world import destinations, DISABLED, INSIDE_FIRST
        ports=destinations()
        spoiler_lines.extend([f'Bunny map: {bunny_map_mode}',
            f"Reachable rooms: {len(entrance_layout['reachable_rooms'])}/86; reachable Bunny checks: {len(entrance_layout['reachable_locations'])}/50",''])
        spoiler_lines.extend([f"Alternate inventories checked: {entrance_layout['escape_inventory_states']}",
                              f"Distinct one-way cases certified: {entrance_layout['one_way_witnesses']}", ''])
        for source,target in sorted(entrance_layout['connections'].items()):
            spoiler_lines.append(ports[source]['label']+' -> '+('Ending (room 82)' if target=='goal' else ports[target]['label']))
        spoiler_lines.extend(['','Physically unreachable original opening: '+', '.join(f'Room {r} exit {n}' for r,n in sorted(DISABLED)),
            'Approach from inside first: '+', '.join(f'Room {r} exit {n}' for r,n in sorted(INSIDE_FIRST))])
        spoiler_lines.append('One-way drops stay open; every reachable branch has an onward return route with the items available in its progression sphere.')
        spoiler_lines.append('')
    if chelsea_layout:
        spoiler_lines.append(f'Chelsea map · {bunny_map_mode}')
        for source,target in sorted(chelsea_layout['connections'].items()):
            spoiler_lines.append(f'Room.exit {source} → {target}')
    for e in manifest_entries:
        spoiler_lines.append(
            f"[{'Bunny' if e['gamemode'] == 0 else 'Chelsea'}] {e['location_name']} "
            f"(room {e['room_id']}, map{e['map_number']:03d}) -> {e['placed_item_name']} [ID {e['placed_item_index']}]"
        )
    if torches:
        spoiler_lines.extend(['', 'Weapons: ' + weapon_mode])
        for torch in torches:
            before=BUNNY_WEAPON_ITEMS[31+torch['original']]
            after=BUNNY_WEAPON_ITEMS[31+torch['assigned']]
            spoiler_lines.append(f"Room {torch['room']} ({torch['x']}, {torch['y']}): {before} -> {after}")
    spoiler = "\n".join(spoiler_lines) + "\n"
    (seed_dir / "spoiler.txt").write_text(spoiler, encoding="utf-8")
    (OVERRIDE_DIR / "spoiler.txt").write_text(spoiler, encoding="utf-8")
    return manifest


FAKE_NAMES = {
    "remote": [
        ("Other Player", "Other Game", "Item"),
        ("Mira", "A Link to the Past", "20 Rupees"),
        ("Alex", "Super Metroid", "Missile Pack"),
        ("Rin", "Kingdom Hearts", "Potion"),
        ("Other Player", "Other Game", "Item"),
    ],
}


def weapon_location_records() -> list[dict]:
    rows = [r.copy() for r in raw_mapping() if r.get("category") == "weapon" and int(r.get("gamemode", -1)) == 0]
    for r in rows:
        iid = int(r["item_index"])
        r["location_name"] = f"(Bunny) {BUNNY_WEAPON_ITEMS.get(iid, strip_mode_prefix(str(r['location_name'])))}"
    return sorted(rows, key=lambda r: int(r["location_id"]))


def boss_location_records() -> list[dict]:
    return sorted(
        [r.copy() for r in raw_mapping() if r.get("category") == "boss" and int(r.get("gamemode", -1)) in (0, 1)],
        key=lambda r: int(r["location_id"]),
    )


def boss_location_id(gamemode: int, room: int, name: str) -> int | None:
    for r in boss_location_records():
        if int(r["gamemode"]) == gamemode and int(r["room_id"]) == room and strip_mode_prefix(str(r["location_name"])) == name:
            return int(r["location_id"])
    return None














def remove_checked_pickup_from_runtime(entry: dict) -> None:
    if entry.get("category") != "item":
        return
    path = OVERRIDE_DIR / f"map{int(entry['map_number']):03d}.dat"
    if not path.exists():
        return
    mn = int(entry["map_number"])
    dec = bytearray(crypt_map(path.read_bytes(), mn))
    off = find_pickup_exact(dec, int(entry["x"]), int(entry["y"]), int(entry["marker_item_id"]))
    dec[off:off + 16] = b"\x00" * 16
    encrypted = crypt_map(bytes(dec), mn)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(encrypted)
    os.replace(tmp, path)


def launch_runtime(mode='Local') -> subprocess.Popen:
    exe = RUNTIME_DIR / "bunnymustdie_rando.exe"
    if not exe.exists():
        raise RuntimeError("Runtime has not been set up yet.")
    from native_ap import launch_protected_game
    return launch_protected_game(exe,mode)


def load_config() -> dict:
    if not CONFIG_PATH.exists() and not CONFIG_PATH.with_name(CONFIG_PATH.name+'.bak').exists():
        return {}
    try:
        from ap_session import read_json_state
        return read_json_state(CONFIG_PATH,lambda data:None)[0]
    except Exception:
        return {}


def save_config(data: dict) -> None:
    from ap_session import atomic_json
    atomic_json(CONFIG_PATH,data,backup=True)


class MemoryBasicInformation(ctypes.Structure):
    # Native layout for the bundled 64-bit Windows Python. PartitionId and
    # its alignment padding occupy the gap before RegionSize.
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", ctypes.c_uint32),
        ("PartitionId", ctypes.c_uint16),
        ("RegionSize", ctypes.c_size_t),
        ("State", ctypes.c_uint32),
        ("Protect", ctypes.c_uint32),
        ("Type", ctypes.c_uint32),
    ]


class WinProcessMemory:
    PROCESS_VM_OPERATION = 0x0008
    PROCESS_VM_READ = 0x0010
    PROCESS_VM_WRITE = 0x0020
    PROCESS_QUERY_INFORMATION = 0x0400

    def __init__(self, pid: int):
        if os.name != "nt":
            raise RuntimeError("Live AP memory test requires Windows.")
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.kernel32.OpenProcess.restype = wintypes.HANDLE
        self.kernel32.ReadProcessMemory.argtypes = [
            wintypes.HANDLE, wintypes.LPCVOID, wintypes.LPVOID, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
        ]
        self.kernel32.ReadProcessMemory.restype = wintypes.BOOL
        self.kernel32.VirtualQueryEx.argtypes = [
            wintypes.HANDLE, wintypes.LPCVOID, ctypes.POINTER(MemoryBasicInformation), ctypes.c_size_t
        ]
        self.kernel32.VirtualQueryEx.restype = ctypes.c_size_t
        self.kernel32.WriteProcessMemory.argtypes = [
            wintypes.HANDLE, wintypes.LPVOID, wintypes.LPCVOID, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
        ]
        self.kernel32.WriteProcessMemory.restype = wintypes.BOOL
        self.kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self.kernel32.CloseHandle.restype = wintypes.BOOL
        access = self.PROCESS_QUERY_INFORMATION | self.PROCESS_VM_READ | self.PROCESS_VM_WRITE | self.PROCESS_VM_OPERATION
        self.handle = self.kernel32.OpenProcess(access, False, pid)
        if not self.handle:
            raise OSError(ctypes.get_last_error(), "OpenProcess failed")

    def close(self):
        if getattr(self, "handle", None):
            self.kernel32.CloseHandle(self.handle)
            self.handle = None

    def _memory_region(self, addr: int) -> tuple[bool, str]:
        region = MemoryBasicInformation()
        size = self.kernel32.VirtualQueryEx(self.handle, addr, ctypes.byref(region), ctypes.sizeof(region))
        if not size:
            return False, f"VirtualQueryEx error={ctypes.get_last_error()}"
        base = region.BaseAddress or 0
        committed = region.State == 0x1000
        readable = (
            committed and not (region.Protect & 0x100)
            and (region.Protect & 0xff) in (2, 4, 8, 0x20, 0x40, 0x80)
            and addr + 4 <= base + region.RegionSize
        )
        return readable, (
            f"base=0x{base:08X} size=0x{region.RegionSize:X} state=0x{region.State:X} "
            f"protect=0x{region.Protect:X} type=0x{region.Type:X} "
            f"committed={committed} readable={readable}"
        )

    def _read_word(self, addr: int) -> tuple[bool, int, bytes]:
        buf = (ctypes.c_ubyte * 4)()
        got = ctypes.c_size_t()
        ok = self.kernel32.ReadProcessMemory(self.handle, addr, ctypes.byref(buf), 4, ctypes.byref(got))
        error = ctypes.get_last_error() if not ok else 0
        return bool(ok and got.value == 4), error, bytes(buf[:got.value])

    def describe_word(self, addr: int) -> str:
        readable, region = self._memory_region(addr)
        data = "not read"
        if readable:
            ok, error, raw = self._read_word(addr)
            data = f"{raw.hex(' ') or '<none>'} ({len(raw)}/4)"
            if not ok:
                data += f" RPM error={error or 299}"
        return f"0x{addr:08X}: {region}; bytes={data}"

    def read_u32(self, addr: int) -> int:
        ok, error, raw = self._read_word(addr)
        if not ok:
            _, region = self._memory_region(addr)
            raise OSError(error or 299, (
                f"ReadProcessMemory failed at 0x{addr:08X}; "
                f"bytes={raw.hex(' ') or '<none>'} ({len(raw)}/4); {region}"
            ))
        return int.from_bytes(raw, "little")

    def read_i32(self, addr: int) -> int:
        v = self.read_u32(addr)
        return v - 0x100000000 if v & 0x80000000 else v

    def write_u32(self, addr: int, value: int) -> None:
        buf = ctypes.c_uint32(value & 0xFFFFFFFF)
        got = ctypes.c_size_t()
        ok = self.kernel32.WriteProcessMemory(self.handle, ctypes.c_void_p(addr), ctypes.byref(buf), 4, ctypes.byref(got))
        if not ok or got.value != 4:
            raise OSError(ctypes.get_last_error(), f"WriteProcessMemory failed at 0x{addr:08X}")

    def write_bytes(self, addr, data):
        buf = ctypes.create_string_buffer(data)
        got = ctypes.c_size_t()
        ok = self.kernel32.WriteProcessMemory(self.handle, ctypes.c_void_p(addr), buf, len(data), ctypes.byref(got))
        if not ok or got.value != len(data):
            raise OSError(ctypes.get_last_error(), f"WriteProcessMemory failed at 0x{addr:08X}")

    def or_u32(self, addr: int, mask: int) -> None:
        self.write_u32(addr, self.read_u32(addr) | (mask & 0xFFFFFFFF))

class LauncherBase(tk.Tk):
    def __init__(self):
        from instance_lock import InstanceLock
        self.instance_lock = InstanceLock(INSTALL_DIR if INSTALL_DIR != APP_DIR else BASE_DIR)
        try:
            if INSTALL_DIR != APP_DIR:migrate_legacy(INSTALL_DIR,BASE_DIR)
        except Exception:
            self.instance_lock.close();raise
        super().__init__()
        self.title(f"{APP_NAME} v{VERSION}")
        width=min(1030,self.winfo_screenwidth()-32)
        height=min(800,self.winfo_screenheight()-80)
        self.geometry(f"{width}x{height}")
        self.minsize(min(930,width),min(700,height))

        cfg = load_config()
        self.game_folder = tk.StringVar(value=cfg.get("game_folder", ""))
        self.seed = tk.StringVar(value=str(cfg.get("seed", random.randint(1, 2_147_483_647))))
        self.local_difficulty = tk.StringVar(value=cfg.get("local_difficulty", "Easy"))
        if self.local_difficulty.get() not in ("Easy", "Hard"): self.local_difficulty.set("Easy")
        from entrance_world import PLAYABLE_MODES as MODES
        saved_mode = cfg.get('local_map_mode','Off')
        if saved_mode in ('All Rooms Required','Short Adventure'):
            saved_mode = 'Full Completion'
        self.local_map_mode=tk.StringVar(value=saved_mode)
        if self.local_map_mode.get() not in MODES:self.local_map_mode.set('Vanilla')
        self.local_items=tk.StringVar(value='Randomized' if cfg.get('local_items')=='Randomized' else 'Vanilla')
        saved_weapons=cfg.get('local_weapons','Vanilla')
        self.local_weapons=tk.StringVar(value=saved_weapons if saved_weapons in WEAPON_MODES else 'Vanilla')
        self.local_weapon_help=tk.StringVar()
        self.local_item_help=tk.StringVar()
        self.local_logic_help=tk.StringVar()
        self.local_map_help=tk.StringVar()
        self.elixir_deathlink = tk.BooleanVar(value=bool(cfg.get("elixir_deathlink", True)))

        self.bunny_item_choice = tk.StringVar()
        self.chelsea_item_choice = tk.StringVar()
        self.weapon_choice = tk.StringVar(value="0 - Sylph Shooter")

        self.status = tk.StringVar(value="Ready.")
        self.ap_event = tk.StringVar(value="No Archipelago session running.")
        self.session_state = tk.StringVar(value="No game session running.")
        self.tracking_status = tk.StringVar(value="")
        self.boss_state = tk.StringVar(value="No boss event yet.")
        self.death_state = tk.StringVar(value="No death event yet.")

        self.session_process: subprocess.Popen | None = None
        self.session_mem: WinProcessMemory | None = None
        self.session_thread: threading.Thread | None = None
        self.session_stop = threading.Event()
        self.session_kind: str | None = None  # local | ap
        self.session_elixir_deathlink = True

        self.ap_state: dict | None = None
        self.ap_session_dir: Path | None = None
        self.ap_entries_by_id: dict[int, dict] = {}
        self.ap_checked: set[int] = set()
        self.ap_last_marker_active = False
        self.ap_last_weapon_serial = 0
        self.ap_weapon_message_until = 0.0

        self.activity_until = 0.0
        self.last_player_hp = None
        self.pending_player_death = None
        self.elixir_revival_latch_until = 0.0
        self.death_event_latch_until = 0.0
        self.incoming_deathlink_latch_until = 0.0
        self.death_count = 0
        self.last_phase = None
        self.last_boss_bits = None
        self.boss_room_key = None
        self.tracked_boss = None
        self.boss_started = False
        self.force_gear_seen = False
        self.force_gear_completed = False
        self.honey_seen = False
        self.dechronus_seen = False
        self.dechronus_completed = False
        self.dechronus_last_state = None
        self.dechronus_scripted_death_latch = False
        self.encountered_bosses: set[str] = set()
        self.completed_bosses: set[str] = set()
        self.last_reconcile = 0.0
        self.ap_receive_delay_until = 0.0

        self.debug_log_path = BASE_DIR / 'Logs' / DEBUG_LOG_NAME
        self.check_log_path = BASE_DIR / 'Logs' / CHECKS_LOG_NAME
        self.log_lock = threading.Lock()

        from ui_bridge import UIBridge
        self.ui_bridge = UIBridge()
        self.monitor_heartbeat = time.monotonic()
        self.watchdog_process = None
        self.watchdog_heartbeat_path = BASE_DIR / "Client_State" / "Monitoring" / "watchdog_heartbeat.json"
        # Retire the old root-level heartbeat after acquiring this instance's lock.
        try:(BASE_DIR/'watchdog_heartbeat.json').unlink(missing_ok=True)
        except OSError:pass
        self._build_ui()
        self._build_help_menu()
        self.after(50, self._drain_ui)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_help_menu(self):
        bar = tk.Menu(self)
        help_menu = tk.Menu(bar, tearoff=False)
        help_menu.add_command(label='README', command=lambda: self._open_help_path(
            INSTALL_DIR/'README.txt' if INSTALL_DIR != APP_DIR else APP_DIR/'README.txt'))
        help_menu.add_command(label='Archipelago setup guide', command=lambda: self._open_help_path(
            INSTALL_DIR/'APWorld'/'SETUP.txt'))
        help_menu.add_separator()
        help_menu.add_command(label='Open log folder', command=self._open_log_folder)
        help_menu.add_command(label='Export diagnostics…', command=self.export_diagnostics)
        help_menu.add_separator()
        help_menu.add_command(label='About', command=self._show_about)
        bar.add_cascade(label='Help', menu=help_menu)
        self.configure(menu=bar)
        self.help_menu = help_menu

    def _open_help_path(self, path):
        path = Path(path)
        try:
            if not path.exists():
                raise FileNotFoundError(f'Missing help file: {path}\nExtract the complete client ZIP again, '
                                        'keeping your Data folder.')
            if os.name == 'nt':os.startfile(str(path))
            elif sys.platform == 'darwin':subprocess.Popen(['open',str(path)])
            else:subprocess.Popen(['xdg-open',str(path)])
        except Exception as exc:messagebox.showerror(APP_NAME,str(exc))

    def _open_log_folder(self):
        try:
            path = BASE_DIR/'Logs';path.mkdir(parents=True,exist_ok=True)
            self._open_help_path(path)
        except OSError as exc:messagebox.showerror(APP_NAME,f'Cannot open the log folder: {exc}')

    def _show_about(self):
        messagebox.showinfo(APP_NAME,
            f'Client {VERSION}\nBundled APWorld {APWORLD_VERSION}\n'
            f'Tested with Archipelago {TESTED_AP_VERSION}\n\n'
            'APWorld 0.8.0–0.8.3 seeds remain supported; no regeneration needed.\n'
            f'Logs: {BASE_DIR / "Logs"}')

    def _build_ui(self):
        ttk.Label(self, text="Bunny Must Die Randomizer", font=("Segoe UI", 18, "bold")).pack(pady=(10, 2))
        self.launch_header = tk.StringVar()
        self.generating_seed = None
        self.running_seed = None
        from recent_seeds import RecentSeeds
        self.seed_history = RecentSeeds(BASE_DIR)
        self.history_active = None
        self.connection_label = ttk.Label(self, textvariable=self.launch_header, wraplength=920)
        self.connection_label.pack(fill="x", padx=12, pady=3)
        self.network_status.trace_add('write',self._update_connection_color)
        self._update_connection_color()
        ttk.Label(self,textvariable=self.tracking_status,foreground='#aa2020',wraplength=920).pack(fill='x',padx=12)

        game = ttk.LabelFrame(self, text="Original game folder (read-only)")
        game.pack(fill="x", padx=12, pady=(8, 4))
        row = ttk.Frame(game); row.pack(fill="x", padx=10, pady=8)
        ttk.Entry(row, textvariable=self.game_folder).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse...", command=self.browse).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Validate Folder", command=self.validate_game).pack(side="left", padx=(8, 0))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=12, pady=6)
        main = ttk.Frame(notebook)
        debug = ttk.Frame(notebook)
        notebook.add(main, text="Randomizer")
        self._build_rush_ui(notebook)
        self._build_yaml_ui(notebook)
        self._build_network_ui(notebook)
        notebook.add(debug, text="Debug / Grants")
        from connections_map import ConnectionsMap
        settings=ttk.Frame(main)
        settings.pack(fill='both',expand=True)
        self.connections_view=ConnectionsMap(main)
        def show_settings():
            self.connections_view.pack_forget()
            settings.pack(fill='both',expand=True)
        def show_connections():
            settings.pack_forget()
            self.connections_view.pack(fill='both',expand=True)
            self.connections_view.fit()
        ttk.Button(self.connections_view.legend,text='Back to settings',command=show_settings).pack(side='right')
        self._poll_connections()
        self.entrance_page = None
        notebook.hide(debug)
        typed=''
        def reveal_tools(event):
            nonlocal typed
            if not event.char:return
            typed=(typed+event.char.lower())[-5:]
            if typed=='debug' and self.entrance_page is None:
                notebook.add(debug)
                try:
                    ok, msg = validate_game_folder(self.game_path())
                    if not ok: raise ValueError(msg)
                except (OSError, ValueError, RuntimeError) as exc:
                    messagebox.showerror(APP_NAME, str(exc))
                    return
                self._build_entrance_test_ui(notebook)
        self.bind_all('<KeyPress>',reveal_tools,add='+')

        opts = ttk.LabelFrame(settings, text="Local randomizer")
        opts.pack(fill="x", padx=12, pady=(8, 4))
        r,entry=seed_row(opts,self.seed,self.random_local_seed)
        entry.bind('<FocusIn>',lambda event:setattr(self,'seed_before_edit',self._history_key()))
        entry.bind('<FocusOut>',self._history_after_edit)
        from recent_seeds import show_history
        ttk.Button(r,text='Recent Seeds',command=lambda:show_history(self)).pack(side='left',padx=6)
        from entrance_world import PLAYABLE_MODES as MODES
        options=ttk.Frame(opts)
        options.pack(fill='x',padx=12,pady=4)
        options.columnconfigure(2,weight=1)
        for row,(label,var,values,help_text) in enumerate((
                ('Items',self.local_items,('Vanilla','Randomized'),self.local_item_help),
                ('Map',self.local_map_mode,MODES,self.local_map_help),
                ('Weapons',self.local_weapons,WEAPON_MODES,self.local_weapon_help),
                ('Logic difficulty',self.local_difficulty,('Easy','Hard'),self.local_logic_help))):
            control=ttk.Combobox(options,textvariable=var,values=values,state='readonly',width=18)
            option_row(options,row,label,control,variable=help_text)
            var.trace_add('write',self._update_local_map_help)
        self._update_local_map_help()
        ttk.Button(opts,text="Launch Local Randomizer",command=self.play_randomized).pack(anchor="w",padx=12,pady=(4, 0))
        ttk.Button(opts,text="Map Tracker",command=show_connections).pack(anchor="w",padx=12,pady=(6, 8))
        ttk.Label(opts,text="To resume, choose the seed in Recent Seeds, launch it, then load your in-game slot.",
                  wraplength=860,justify="left").pack(fill="x",padx=12,pady=(0,8))
        mf = ttk.Frame(settings); mf.pack(fill="x", padx=12, pady=4)
        ttk.Button(mf, text="Open Runtime Folder", command=lambda: self.open_folder(RUNTIME_DIR)).pack(side="left")
        ttk.Button(mf, text="Open Generated Seeds", command=lambda: self.open_folder(SEEDS_DIR)).pack(side="left", padx=8)
        status_line(settings,self.status)
        ttk.Label(settings, textvariable=self.session_state, anchor="w", wraplength=920).pack(fill="x", padx=12)


        death = ttk.LabelFrame(debug, text="DeathLink diagnostics")
        death.pack(fill="x", padx=12, pady=8)
        dr = ttk.Frame(death); dr.pack(fill="x", padx=10, pady=8)
        ttk.Checkbutton(dr, text="Chelsea Elixir revivals send DeathLink", variable=self.elixir_deathlink, command=self.update_deathlink).pack(side="left")
        ttk.Button(dr, text="Incoming DeathLink Test", command=self.kill_player).pack(side="right")

        bunny = ttk.LabelFrame(debug, text="Bunny remote item grant")
        bunny.pack(fill="x", padx=12, pady=6)
        br = ttk.Frame(bunny); br.pack(fill="x", padx=10, pady=8)
        self.bunny_item_combo = ttk.Combobox(br, textvariable=self.bunny_item_choice, values=[f"{i:02d} - {n}" for i,n in item_catalog(0)], width=52, state="readonly")
        self.bunny_item_combo.pack(side="left")
        ttk.Button(br, text="Grant", command=lambda: self.grant_selected_mode(0)).pack(side="left", padx=8)
        ttk.Button(br, text="Grant Next", command=lambda: self.grant_next_mode(0)).pack(side="left")

        chelsea = ttk.LabelFrame(debug, text="Chelsea remote item grant")
        chelsea.pack(fill="x", padx=12, pady=6)
        cr = ttk.Frame(chelsea); cr.pack(fill="x", padx=10, pady=8)
        self.chelsea_item_combo = ttk.Combobox(cr, textvariable=self.chelsea_item_choice, values=[f"{i:02d} - {n}" for i,n in item_catalog(1)], width=52, state="readonly")
        self.chelsea_item_combo.pack(side="left")
        ttk.Button(cr, text="Grant", command=lambda: self.grant_selected_mode(1)).pack(side="left", padx=8)
        ttk.Button(cr, text="Grant Next", command=lambda: self.grant_next_mode(1)).pack(side="left")

        weapons = ttk.LabelFrame(debug, text="Bunny weapon grant")
        weapons.pack(fill="x", padx=12, pady=6)
        wr = ttk.Frame(weapons); wr.pack(fill="x", padx=10, pady=8)
        self.weapon_combo = ttk.Combobox(wr, textvariable=self.weapon_choice, values=[f"{i} - {n}" for i,n in BUNNY_WEAPON_MODES.items()], width=42, state="readonly")
        self.weapon_combo.pack(side="left")
        ttk.Button(wr, text="Grant / Equip", command=self.grant_or_test_weapon).pack(side="left", padx=8)

        states = ttk.LabelFrame(debug, text="Session diagnostics")
        states.pack(fill="x", padx=12, pady=8)
        for var in (self.session_state, self.boss_state, self.death_state):
            ttk.Label(states, textvariable=var, wraplength=900, justify="left").pack(fill="x", padx=10, pady=3)


        bunny_vals = [f"{i:02d} - {n}" for i,n in item_catalog(0)]
        chelsea_vals = [f"{i:02d} - {n}" for i,n in item_catalog(1)]
        if bunny_vals: self.bunny_item_choice.set(bunny_vals[0])
        if chelsea_vals: self.chelsea_item_choice.set(chelsea_vals[0])


    # ------------------------------------------------------------------
    # Basic launcher helpers
    # ------------------------------------------------------------------
    def remember(self):
        save_config({
            "game_folder": self.game_folder.get(),
            "seed": self.seed.get(),
            "local_difficulty": self.local_difficulty.get(),
            "local_map_mode": self.local_map_mode.get(),
            "local_items": self.local_items.get(),
            "local_weapons": self.local_weapons.get(),
            "elixir_deathlink": self.elixir_deathlink.get(),
        })

    def _poll_connections(self):
        self._update_connection_color()
        if self.session_kind=='local' and self.session_mem and self.history_active and self._recent_gameplay():
            mem=self.session_mem
            try:
                slot=mem.read_u32(IMAGE_BASE+OFF_PLAYER_SLOT)
                gm=read_game_mode(mem,slot)
                if gm in (0,1):
                    lo,hi=self.history_masks[gm]
                    count=(mem.read_u32(IMAGE_BASE+OFF_BITS_HI+slot*4)&lo).bit_count()
                    count+=(mem.read_u32(IMAGE_BASE+OFF_BITS_MID+slot*4)&hi).bit_count()
                    if read_game_mode(mem,slot)==gm and mem.read_u32(IMAGE_BASE+OFF_PLAYER_SLOT)==slot:
                        self.seed_history.progress(self.history_active,gm,count)
            except (ValueError,OSError):
                pass
        view=self.connections_view
        if (self.session_kind=='local' and self.session_mem and self._recent_gameplay()
                and any(getattr(self,'local_layouts',()))):
            try:
                mem=self.session_mem
                slot=mem.read_u32(IMAGE_BASE+OFF_PLAYER_SLOT)
                gm=read_game_mode(mem,slot)
                if gm in (0,1):
                    if view.campaign!=gm:view.load(self.local_layouts[gm],self.local_tracker_directory,gm)
                    room=mem.read_u32(IMAGE_BASE+OFF_CURRENT_ROOM)
                    if room<=85+gm and slot<ENTITY_SLOT_COUNT:
                        flags=mem.read_u32(IMAGE_BASE+OFF_BITS_HI+slot*4)
                        flags |= mem.read_u32(IMAGE_BASE+OFF_BITS_MID+slot*4)<<40
                        view.switch_bits=mem.read_u32(0xf6b828+slot*4)
                        if gm:
                            flags |= ((flags>>8)&15)<<64
                            view.visited13=bool(mem.read_u32(0xf73848+slot*4)&(1<<25))
                        view.poll(mem,room,flags)
            except (OSError,ValueError) as exc:
                view.status.set(f'Connection tracking will retry: {exc}')
        self.after(200,self._poll_connections)

    def _update_local_map_help(self,*args):
        mode=self.local_map_mode.get()
        if mode=='Vanilla':mode='Off'
        shuffled=self.local_items.get()=='Randomized'
        self.local_weapon_help.set({
            'Vanilla':'Weapon torches drop their original weapons.',
            'Shuffle by Type':'Each weapon type is replaced by a different one everywhere in the seed.',
            'Randomize Each Spawn':'Each weapon torch gets an independent roll that stays fixed for the seed.'
        }[self.local_weapons.get()])
        self.local_item_help.set('Shuffles pickups using the selected map and difficulty.' if shuffled
                                 else 'Items stay in their original locations.')
        self.local_map_help.set({
            'Off':'Entrances lead to their original destinations.',
            'Full Completion':'Shuffles each campaign around its bosses and progression routes.',
            'Truly Random':'Only a route to the ending is required. It could be one door from spawn.'
        }[mode])
        if mode=='Off' and not shuffled:
            description='Items and entrances use their original locations.'
        elif self.local_difficulty.get()=='Easy':
            prefix='Bunny starts with Gears to the Past. ' if shuffled else ''
            if shuffled and mode!='Off':prefix+='Chelsea starts with Ladder or Grenade and can reach mana. '
            description=prefix+{
                'Off':'Item placement follows Easy requirements on the vanilla map.',
                'Full Completion':'Required routes avoid difficult movement. Bosses generally follow vanilla order.',
                'Truly Random':'Required routes avoid difficult movement. Earlier encounters favor earlier bosses. Bosses can be skipped.'
            }[mode]
        else:
            description={
                'Off':'Item placement uses minimum movement requirements on the vanilla map.',
                'Full Completion':'Boss order is randomized. Difficult rooms can be required before you find movement abilities.',
                'Truly Random':'The route can skip bosses or lead through difficult rooms with minimal gear.'
            }[mode]
        self.local_logic_help.set(description)

    def browse(self):
        p = filedialog.askdirectory(title="Select Bunny Must Die game folder")
        if p:
            self.game_folder.set(p); self.remember()

    def game_path(self) -> Path:
        text = self.game_folder.get().strip().strip('"')
        if not text: raise RuntimeError("Select the original Bunny Must Die folder first.")
        return Path(text)

    def validate_game(self):
        try:
            ok, msg = validate_game_folder(self.game_path())
            self.status.set(msg.replace("\n", " "))
            (messagebox.showinfo if ok else messagebox.showerror)(APP_NAME, msg)
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc))

    def _parse_seed(self, var: tk.StringVar) -> int:
        text = var.get().strip()
        try: value = int(text, 10)
        except ValueError: value = int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16)
        return value & 0x7FFFFFFF

    def _history_fields(self):
        return self.seed,self.local_items,self.local_map_mode,self.local_weapons,self.local_difficulty

    def _history_key(self):
        return [str(self._parse_seed(self.seed)),*[var.get() for var in self._history_fields()[1:]]]

    def _history_after_edit(self,event=None):
        previous=getattr(self,'seed_before_edit',None)
        if previous and previous[0]!=self._history_key()[0]:
            self.seed_history.remember(previous)
        self.seed_before_edit=None

    def random_local_seed(self):
        self._history_after_edit()
        self.seed_history.remember(self._history_key())
        self.seed.set(str(random.randint(1, 2_147_483_647))); self.remember()


    def ensure_runtime(self,mode='Local'):
        prepare_runtime(self.game_path(), mode)

    def _assert_no_game_running(self):
        if self.generating_seed is not None:
            raise RuntimeError("A local game is already being prepared.")
        if self.session_process is not None and self.session_process.poll() is None:
            raise RuntimeError("Bunny Must Die is already running from this launcher. Close it first.")

    def open_folder(self, path: Path):
        path.mkdir(parents=True, exist_ok=True)
        try:
            if os.name == "nt": os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin": subprocess.Popen(["open", str(path)])
            else: subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc: messagebox.showerror(APP_NAME, str(exc))

    def open_file(self, path: Path):
        if not path.exists(): path.write_text("", encoding="utf-8")
        try:
            if os.name == "nt": os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin": subprocess.Popen(["open", str(path)])
            else: subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc: messagebox.showerror(APP_NAME, str(exc))

    # ------------------------------------------------------------------
    # Logs
    # ------------------------------------------------------------------
    def _append_log(self, path: Path, widget_name: str, text: str):
        stamp = time.strftime("%H:%M:%S")
        line = f"[{stamp}] {text}"
        with self.log_lock:
            try:
                if path.exists() and path.stat().st_size>=5*1024*1024:
                    older=path.with_name(path.name+'.2');previous=path.with_name(path.name+'.1')
                    older.unlink(missing_ok=True)
                    if previous.exists():previous.replace(older)
                    path.replace(previous)
            except OSError:pass
            try:
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open("a", encoding="utf-8") as f: f.write(line + "\n")
            except Exception: pass
        if widget_name in self.__dict__:self.ui_bridge.append(widget_name, line)

    def _drain_ui(self):
        variables, lines = self.ui_bridge.drain()
        for var, value in variables: var.set(value)
        grouped = {}
        for name, line in lines: grouped.setdefault(name, []).append(line)
        for name, messages in grouped.items():
            widget = self.__dict__.get(name)
            if widget:
                widget.configure(state="normal")
                widget.insert("end", "\n".join(messages) + "\n")
                # Bound widget history; complete history remains in the log file.
                try:
                    if int(widget.index("end-1c").split(".")[0]) > 5000:
                        widget.delete("1.0", "1000.0")
                except (AttributeError, ValueError): pass
                widget.see("end"); widget.configure(state="disabled")
        self._watchdog_pulse()
        for message in self.ui_bridge.take_alerts():messagebox.showerror(APP_NAME,message)
        self.after(50, self._drain_ui)

    def _watchdog_pulse(self):
        if self.watchdog_process is None: return
        if self.session_process is None or self.session_process.poll() is not None:
            self.watchdog_process = None; return
        if self.watchdog_process.poll() is not None:
            self.watchdog_process = None
            self._fail_tracking(self.session_process,'The independent monitoring safeguard stopped unexpectedly.')
            return
        now = time.monotonic()
        if now - getattr(self, "last_watchdog_pulse", 0) < 0.5: return
        self.last_watchdog_pulse = now
        from ap_session import atomic_json
        try:
            atomic_json(self.watchdog_heartbeat_path, {"game_pid": self.session_process.pid,
                        "ui": now, "monitor": self.monitor_heartbeat})
        except OSError: pass

    def _update_connection_color(self, *args):
        network=self.network_status.get() if self.ap_attempted else ''
        text=network
        if self.generating_seed is not None:
            text=f'Generating randomizer seed {self.generating_seed}…'
        elif self.session_process and self.session_process.poll() is None:
            if self.session_kind=='local':
                text=f'Running Randomizer · Seed {self.running_seed}'
            elif self.session_kind=='rush':
                text='Running Boss Rush'
            elif self.session_kind=='entrance':
                text='Running Entrance Test'
            elif self.session_kind=='ap':
                text='Running Archipelago' + (' · '+network if network else '')
        if text!=self.launch_header.get():
            self.launch_header.set(text)
        if text==network and network and not network.lower().startswith(('connected','connecting','retrying')):
            color='#aa2020'
        elif text.startswith(('Running','Connected')):
            color='#188038'
        else:
            color='#222222'
        self.connection_label.configure(foreground=color)

    def _start_watchdog(self, process):
        if os.name != "nt": return
        from ap_session import atomic_json
        now = time.monotonic(); self.monitor_heartbeat = now
        atomic_json(self.watchdog_heartbeat_path, {"game_pid": process.pid, "ui": now, "monitor": now})
        self.watchdog_process = subprocess.Popen([
            sys.executable, str(APP_DIR / "watchdog.py"), "--game", str(process.pid),
            "--parent", str(os.getpid()), "--heartbeat", str(self.watchdog_heartbeat_path),
            "--log", str(self.debug_log_path)], creationflags=subprocess.CREATE_NO_WINDOW)

    def _log(self, text: str): self._append_log(self.debug_log_path, "log_text", text)
    def _check_log(self, text: str): self._append_log(self.check_log_path, "check_text", text)



    def _set_ui_var(self, var, value):
        self.ui_bridge.set(var, value)

    # ------------------------------------------------------------------
    # Memory / grant helpers
    # ------------------------------------------------------------------
    def _live_mem(self) -> WinProcessMemory:
        if not self.session_mem or not self.session_process or self.session_process.poll() is not None:
            raise RuntimeError("Launch a game session first.")
        return self.session_mem

    def _detected_mode(self) -> int | None:
        try:
            return read_game_mode(self._live_mem()) if self._recent_gameplay() else None
        except Exception: return None

    def _flag_owned_mem(self, mem: WinProcessMemory, gm: int, iid: int, slot: int) -> bool:
        if is_weapon(gm, iid):
            # In AP mode the vanilla weapon bitfield is reserved for controlling
            # vanilla weapon-location spawn/check state. Received weapon ownership
            # is represented by the AP ledger + last_weapon_mode instead.
            if self.session_kind == "ap":
                return False
            bits = mem.read_u32(IMAGE_BASE + OFF_WEAPON_BITS + slot * 4)
            return bool(bits & (1 << (iid - 8)))
        return all(bool(mem.read_u32(addr) & mask) for addr, mask in persistent_flag_locations(iid, slot))

    def _force_popup_mem(self, mem: WinProcessMemory, gm: int, iid: int, slot: int):
        msgid = popup_message_id(gm, iid)
        mem.write_u32(IMAGE_BASE + OFF_MESSAGE_ID + slot * 4, msgid)
        mem.write_u32(IMAGE_BASE + OFF_MESSAGE_ACTIVE + slot * 4, 0x1000)
        return msgid

    def _grant_memory(self, mem: WinProcessMemory, gm: int, iid: int, name: str, *, popup: bool, log_event: bool, ap_weapon_receive: bool=False):
        slot = mem.read_u32(IMAGE_BASE + OFF_PLAYER_SLOT)
        pidx = mem.read_u32(IMAGE_BASE + OFF_PLAYER_ENTITY)
        if slot > 255 or pidx > 255: raise RuntimeError(f"Unexpected player slot/entity: {slot}/{pidx}")
        already = self._flag_owned_mem(mem, gm, iid, slot)
        detail=[]
        if is_weapon(gm, iid):
            wid=iid-32
            if not ap_weapon_receive:
                addr=IMAGE_BASE+OFF_WEAPON_BITS+slot*4
                before=mem.read_u32(addr); mem.or_u32(addr,1<<(iid-8)); detail.append(f"weapon bits {before:08X}->{mem.read_u32(addr):08X}")
            cur=IMAGE_BASE+OFF_WEAPON_CURRENT+pidx*4
            beforew=mem.read_i32(cur); mem.write_u32(cur,wid); detail.append(f"equipped {beforew}->{wid}")
        else:
            for addr,mask in grant_flag_locations(gm,iid,slot): mem.or_u32(addr,mask)
            if not already and 12 <= iid <= 19:
                ma=IMAGE_BASE+OFF_HP_MAX+pidx*4; ca=IMAGE_BASE+OFF_HP_CUR+pidx*4
                before=mem.read_i32(ma); after=before+10; mem.write_u32(ma,after); mem.write_u32(ca,after); detail.append(f"HP {before}->{after}")
            elif not already and 22 <= iid <= 31:
                ma=IMAGE_BASE+OFF_TIME_MAX+pidx*4; ca=IMAGE_BASE+OFF_TIME_CUR+pidx*4
                before=mem.read_i32(ma); delta=60 if gm==0 else 1; after=before+delta; mem.write_u32(ma,after); mem.write_u32(ca,after); detail.append(f"{'Time' if gm==0 else 'Mana'} {before}->{after}")
            elif not already and 40 <= iid <= 63:
                da=IMAGE_BASE+OFF_DOLLS+slot*4; before=mem.read_i32(da); mem.write_u32(da,before+1); detail.append(f"{'Doll' if gm==0 else 'Elixir'} {before}->{before+1}")
        msgid=self._force_popup_mem(mem,gm,iid,slot) if popup else None
        if log_event:
            self._log(f"GRANT [{'Bunny' if gm==0 else 'Chelsea'}] ID {iid} {name}: {'already owned' if already else 'new'}; {'; '.join(detail) or 'flag/state ensured'}" + (f"; popup {msgid}" if msgid is not None else ""))
        return already

    def _combo_value(self, gm: int) -> tuple[int,str]:
        raw=(self.bunny_item_choice if gm==0 else self.chelsea_item_choice).get().strip()
        iid=int(raw.split('-',1)[0].strip())
        names=dict(item_catalog(gm))
        if iid not in names: raise RuntimeError("Select a valid item.")
        return iid,names[iid]

    def grant_selected_mode(self, gm: int):
        try:
            iid,name=self._combo_value(gm)
            if self.session_kind == "ap":
                self._add_received_item(f"manual:{gm}:{iid}",gm,iid,name,manual=True)
                mode=self._detected_mode()
                if mode==gm: self._reconcile_ap_inventory(force=True)
                else: self._log(f"AP MANUAL RECEIVE queued for {'Bunny' if gm==0 else 'Chelsea'}: {name}.")
            else:
                mode=self._detected_mode()
                if mode != gm: raise RuntimeError(f"Switch to {'Bunny' if gm==0 else 'Chelsea'} in-game before granting this item.")
                self._grant_memory(self._live_mem(),gm,iid,name,popup=True,log_event=True)
        except Exception as exc: messagebox.showerror(APP_NAME,str(exc))

    def grant_next_mode(self, gm: int):
        var=self.bunny_item_choice if gm==0 else self.chelsea_item_choice
        vals=[f"{i:02d} - {n}" for i,n in item_catalog(gm)]
        try: idx=vals.index(var.get())
        except ValueError: idx=-1
        if vals: var.set(vals[(idx+1)%len(vals)]); self.grant_selected_mode(gm)

    def grant_or_test_weapon(self):
        try:
            wid=int(self.weapon_choice.get().split('-',1)[0].strip())
            if wid not in BUNNY_WEAPON_MODES: raise RuntimeError("Invalid weapon mode.")
            if self.session_kind == "ap":
                if self.ap_state is None: raise RuntimeError("AP state is not loaded.")
                self.ap_state["last_weapon_mode"]=wid
                self.ap_reconcile_pending = True
                if 0 <= wid <= 4:
                    self._add_received_item(f"manual:weapon:{wid}",0,32+wid,BUNNY_WEAPON_MODES[wid],manual=True)
                self._save_ap_state()
                if self._detected_mode()==0: self._reconcile_ap_inventory(force=True)
                else: self._log(f"AP weapon {wid} {BUNNY_WEAPON_MODES[wid]} queued until Bunny is active.")
                return
            if self._detected_mode()!=0: raise RuntimeError("Switch to Bunny in-game first.")
            mem=self._live_mem(); pidx=mem.read_u32(IMAGE_BASE+OFF_PLAYER_ENTITY)
            if wid<=4: self._grant_memory(mem,0,32+wid,BUNNY_WEAPON_MODES[wid],popup=True,log_event=True)
            else:
                addr=IMAGE_BASE+OFF_WEAPON_CURRENT+pidx*4; before=mem.read_i32(addr); mem.write_u32(addr,wid); self._log(f"WEAPON MODE {wid} {BUNNY_WEAPON_MODES[wid]}: {before}->{wid}.")
        except Exception as exc: messagebox.showerror(APP_NAME,str(exc))

    def kill_player(self):
        try:
            mem=self._live_mem(); pidx=mem.read_u32(IMAGE_BASE+OFF_PLAYER_ENTITY); addr=IMAGE_BASE+OFF_HP_CUR+pidx*4; before=mem.read_i32(addr)
            self.incoming_deathlink_latch_until=time.monotonic()+1.5; mem.write_u32(addr,0); self._log(f"INCOMING DEATHLINK TEST: HP {before}->0; outgoing echo suppressed.")
        except Exception as exc: messagebox.showerror(APP_NAME,str(exc))

    # ------------------------------------------------------------------
    # AP bible / state / check send
    # ------------------------------------------------------------------
    def _save_ap_state(self):
        if self.ap_state is not None:raise RuntimeError("AP session is not initialized.")

    def _add_received_item(self, source_key, gm: int, iid: int, name: str, manual: bool=False):
        if self.ap_state is None: return
        key=str(source_key)
        recs=self.ap_state.setdefault("received_items",[])
        if any(str(r.get("source_key"))==key for r in recs): return
        recs.append({
            "source_key": key,
            "gamemode": gm,
            "item_id": iid,
            "item_name": name,
            "kind": 'weapon' if gm==0 and 32<=iid<=36 else 'item',
            "manual": bool(manual),
            "applied_once": False,
        })
        if gm==0 and 32 <= iid <= 36: self.ap_state["last_weapon_mode"]=iid-32
        self._save_ap_state()
        self.ap_reconcile_pending = True
        self._log(f"AP RECEIVE LEDGER: {key} -> {'Bunny' if gm==0 else 'Chelsea'} {name}.")


    def _send_ap_check(self, location_id, name):
        return False

    def _weapon_location_entry(self, wid: int):
        iid=32+wid
        for e in self.ap_entries_by_id.values():
            if e.get("category")=="weapon" and int(e.get("item_index",-1))==iid: return e
        return None

    def _sync_weapon_location_bits(self, mem, initialize=False):
        return

    def _received_item_missing(self, mem: WinProcessMemory, gm: int, iid: int, slot: int) -> bool:
        """True only when a previously received unique item is genuinely absent."""
        if is_weapon(gm, iid):
            return False
        return not self._flag_owned_mem(mem, gm, iid, slot)

    def _apply_restore_wave(self, mem: WinProcessMemory, gm: int, records: list[dict]) -> bool:
        """Restore all missing previously-received items in one reconciliation wave.

        This is only for rollback restoration. Brand-new AP receives still use
        _grant_memory individually so they retain their normal one-item popup and
        grant semantics.

        The final state is equivalent to replaying every missing one-time grant,
        but stat/count updates are aggregated and written once.
        """
        if not records:
            return False

        slot = mem.read_u32(IMAGE_BASE + OFF_PLAYER_SLOT)
        pidx = mem.read_u32(IMAGE_BASE + OFF_PLAYER_ENTITY)
        if slot > 255 or pidx > 255:
            return False

        missing = []
        seen_iids = set()
        for rec in records:
            iid = int(rec["item_id"])
            if iid in seen_iids:
                continue
            seen_iids.add(iid)
            if self._received_item_missing(mem, gm, iid, slot):
                missing.append(rec)

        if not missing:
            return False

        # Compute the complete restore plan before mutating game memory.
        hp_count = 0
        power_count = 0
        consumable_count = 0
        names = []

        for rec in missing:
            iid = int(rec["item_id"])
            name = str(rec["item_name"])
            names.append(name)

            if 12 <= iid <= 19:
                hp_count += 1
            elif 22 <= iid <= 31:
                power_count += 1
            elif 40 <= iid <= 63:
                consumable_count += 1

        # First restore every unique acquisition bit/form mirror required by the
        # native grant semantics. Dynamite Body still uses persistent ownership
        # to decide whether it is missing, so normal-form Bunny is not regranted.
        for rec in missing:
            iid = int(rec["item_id"])
            for addr, mask in grant_flag_locations(gm, iid, slot):
                mem.or_u32(addr, mask)

        details = []

        # HP vessels: sequential native grants end at max + 10*N and current=max.
        if hp_count:
            max_addr = IMAGE_BASE + OFF_HP_MAX + pidx * 4
            cur_addr = IMAGE_BASE + OFF_HP_CUR + pidx * 4
            before = mem.read_i32(max_addr)
            after = before + 10 * hp_count
            mem.write_u32(max_addr, after)
            mem.write_u32(cur_addr, after)
            details.append(f"HP {before}->{after} ({hp_count} missing)")

        # Bunny Time / Chelsea Mana: aggregate all missing unique upgrades.
        if power_count:
            max_addr = IMAGE_BASE + OFF_TIME_MAX + pidx * 4
            cur_addr = IMAGE_BASE + OFF_TIME_CUR + pidx * 4
            before = mem.read_i32(max_addr)
            per_item = 60 if gm == 0 else 1
            after = before + per_item * power_count
            mem.write_u32(max_addr, after)
            mem.write_u32(cur_addr, after)
            details.append(
                f"{'Time' if gm==0 else 'Mana'} {before}->{after} "
                f"({power_count} missing)"
            )

        # Dolls/Elixirs: aggregate missing one-time receives into one count write.
        if consumable_count:
            count_addr = IMAGE_BASE + OFF_DOLLS + slot * 4
            before = mem.read_i32(count_addr)
            after = before + consumable_count
            mem.write_u32(count_addr, after)
            details.append(
                f"{'Dolls' if gm==0 else 'Elixirs'} {before}->{after} "
                f"({consumable_count} missing)"
            )

        self._log(
            f"AP RESTORE WAVE [{'Bunny' if gm==0 else 'Chelsea'}]: "
            f"{len(missing)} item(s) restored at once: "
            + ", ".join(names)
            + (f" | {'; '.join(details)}" if details else "")
        )
        return True


    def _reconcile_ap_inventory(self, force=False):
        return

    # ------------------------------------------------------------------
    # Boss helpers
    # ------------------------------------------------------------------
    def _entity_type(self, idx: int) -> int | None:
        mem=self._live_mem(); flags=mem.read_u32(IMAGE_BASE+OFF_ENTITY_TYPE_FLAGS+idx*4)
        return int(flags&0x0FFF) if (flags&0x2000) else None
    def _entity_state(self, idx:int)->int:
        # Native rendering at 0x448E68 applies this mask: animation/facing flags
        # belong to the upper bits, not to the boss phase.
        return self._live_mem().read_u32(IMAGE_BASE+OFF_ENTITY_STATE+idx*4) & 0x3FFFFF
    def _entity_state_timer(self,idx:int)->int: return self._live_mem().read_i32(IMAGE_BASE+OFF_ENTITY_STATE_TIMER+idx*4)
    def _slots_of_type(self,type_id:int):
        mem=self._live_mem(); out=[]
        for idx in range(ENTITY_SLOT_COUNT):
            try:
                if self._entity_type(idx)!=type_id: continue
                out.append((idx,mem.read_i32(IMAGE_BASE+OFF_HP_CUR+idx*4),mem.read_i32(IMAGE_BASE+OFF_HP_MAX+idx*4)))
            except Exception: pass
        return out
    def _best_slot_for_type(self,type_id:int,expected_hp:int|None=None):
        slots=self._slots_of_type(type_id)
        if not slots:return None
        live=[x for x in slots if x[1]>0 and x[2]>0]; pool=live or slots
        pool.sort(key=(lambda x:(abs(x[2]-expected_hp),-x[2],x[0])) if expected_hp is not None else (lambda x:(-x[2],x[0])))
        return pool[0]

    def _save_boss_tracking(self):
        if self.session_kind=="ap" and self.ap_state is not None: self._save_ap_state()

    def _mark_boss_encountered(self,gm:int,room:int,name:str):
        key=boss_key(gm,room,name)
        if key not in self.encountered_bosses:
            self.encountered_bosses.add(key)
            try:self._save_boss_tracking()
            except Exception:
                self.encountered_bosses.discard(key)
                raise
            self._log(f"BOSS ARMED: {name} ({key}).")
        self.activity_until=max(self.activity_until,time.monotonic()+2.0); return key

    def _mark_boss_completed(self,gm:int,room:int,name:str,detail:str):
        key=boss_key(gm,room,name)
        loc=boss_location_id(gm,room,name) if self.session_kind=="ap" else None
        if key in self.completed_bosses:
            # Crash-safe reconciliation: completed state and sent-check state are
            # stored separately, so recover the check if the program closed
            # between the two writes.
            if loc is not None and loc not in self.ap_checked:
                self._send_ap_check(loc,f"({'Bunny' if gm==0 else 'Chelsea'}) {name}")
            return False
        self._log(f"BOSS DEFEAT CONFIRMED: {name} room {room} ({detail}).")
        self._set_ui_var(self.boss_state,f"Boss defeated: {name}.")
        if loc is not None:
            self._send_ap_check(loc,f"({'Bunny' if gm==0 else 'Chelsea'}) {name}")
        self.completed_bosses.add(key); self._save_boss_tracking()
        return True

    def _reset_room_diagnostics(self,gm:int,room:int):
        self.boss_room_key=(gm,room); self.tracked_boss=None; self.boss_started=False
        if not(gm==1 and room==79): self.force_gear_seen=False; self.honey_seen=False
        if not(gm==1 and room==82): self.dechronus_seen=False; self.dechronus_last_state=None; self.dechronus_scripted_death_latch=False

    def _track_regular_boss_presence(self,gm:int,room:int):
        meta=BOSS_META.get((gm,room))
        if not meta or (gm,room)==(1,82):return
        name,typ,expected=meta; cand=self._best_slot_for_type(typ,expected)
        if cand and cand[1]>0:
            idx,cur,mx=cand; self._mark_boss_encountered(gm,room,name)
            if self.tracked_boss is None or self.tracked_boss.get("idx")!=idx:
                label="BOSS START" if not self.boss_started else "BOSS REACQUIRED"; self.boss_started=True
                self._log(f"{label}: {name} room {room}, type {typ}, entity {idx}, HP {cur}/{mx}.")
                self.tracked_boss={"idx":idx,"type":typ,"name":name}
        elif self.tracked_boss is not None:
            # Deliberately silent. Entity disappearance is common on legitimate
            # boss deaths and room reloads and is never itself a check.
            self.tracked_boss=None

    def _track_boss_flags(self,gm:int,slot:int,gameplay_recent:bool):
        mem=self._live_mem(); bits=mem.read_u32(IMAGE_BASE+OFF_BOSS_FLAGS+slot*4); self.last_boss_bits=bits
        if not gameplay_recent:return bits
        for bit,name in sorted(BOSS_FLAG_NAMES.get(gm,{}).items()):
            if not(bits&(1<<bit)):continue
            room=BOSS_NAME_TO_ROOM.get(gm,{}).get(name)
            if name=="Bunny Honeywhite":room=79
            if room is None:continue
            key=boss_key(gm,int(room),name)
            if key in self.encountered_bosses:
                loc = boss_location_id(gm,int(room),name)
                if key not in self.completed_bosses or (self.session_kind=='ap' and loc in self.ap_entries_by_id and loc not in self.ap_checked):
                    self._mark_boss_completed(gm,int(room),name,f"persistent flag bit {bit}")
        return bits

    def _track_force_gear_and_honey(self,room:int):
        controller=self._best_slot_for_type(FORCE_GEAR_CONTROLLER_TYPE,999999); honey=self._best_slot_for_type(BUNNY_HONEYWHITE_TYPE,1200)
        if controller and controller[1]>0 and not self.force_gear_seen:
            idx,cur,mx=controller; self.force_gear_seen=True; self._mark_boss_encountered(1,room,"Force Gear"); self._log(f"BOSS START: Force Gear room {room}, entity {idx}, HP {cur}/{mx}.")
        if honey and honey[1]>0 and not self.honey_seen:
            hidx,hcur,hmx=honey; fk=boss_key(1,room,"Force Gear")
            if fk in self.encountered_bosses and fk not in self.completed_bosses:self.force_gear_completed=True; self._mark_boss_completed(1,room,"Force Gear","native Bunny Honeywhite transition")
            self.honey_seen=True; self._mark_boss_encountered(1,room,"Bunny Honeywhite"); self._log(f"BOSS START: Bunny Honeywhite room {room}, entity {hidx}, HP {hcur}/{hmx}.")

    def _dechronus_info(self):
        cand=self._best_slot_for_type(DECHRONUS_TYPE,1200)
        if not cand:return None
        idx,cur,mx=cand
        try:return {"idx":idx,"hp":cur,"max_hp":mx,"state":self._entity_state(idx),"timer":self._entity_state_timer(idx)}
        except Exception:return None

    def _track_dechronus(self,room:int,info):
        if not info:return
        idx,cur,mx,state,timer=info["idx"],info["hp"],info["max_hp"],info["state"] & 0x3FFFFF,info["timer"]
        info['state'] = state
        if not self.dechronus_seen:self.dechronus_seen=True; self._mark_boss_encountered(1,room,"DeChronus"); self._log(f"BOSS START: DeChronus room {room}, entity {idx}, HP {cur}/{mx}.")
        if state!=self.dechronus_last_state:self._log(f"DECHRONUS STATE: {self.dechronus_last_state if self.dechronus_last_state is not None else '?'}->{state}; timer={timer}, HP={cur}/{mx}."); self.dechronus_last_state=state
        if state in (DECHRONUS_SCRIPTED_DEATH_STATE,DECHRONUS_RESCUE_STATE):
            self.dechronus_scripted_death_latch=True
        elif state not in (DECHRONUS_SCRIPTED_DEATH_STATE,DECHRONUS_RESCUE_STATE):self.dechronus_scripted_death_latch=False
        pending_check = self.session_kind=='ap' and 1224 in self.ap_entries_by_id and 1224 not in self.ap_checked
        if state==DECHRONUS_DEFEAT_STATE and (not self.dechronus_completed or pending_check):
            self._mark_boss_completed(1,room,"DeChronus","native state 20")
            self.dechronus_completed=True

    # ------------------------------------------------------------------
    # Death / revive tracking
    # ------------------------------------------------------------------
    def _emit_outgoing_death(self,label:str,previous_hp:int,room:int):
        if time.monotonic()<self.incoming_deathlink_latch_until:self._log(f"{label}: outgoing DeathLink suppressed (incoming test)."); return
        self.death_count+=1; msg=f"DEATHLINK EVENT #{self.death_count}: {label}; room {room}."; self._log(msg); self._set_ui_var(self.death_state,msg)

    def _resolve_elixir_revival(self,room:int,source:str):
        if room==82 and self.dechronus_scripted_death_latch:
            self.pending_player_death=None
            self.elixir_revival_latch_until=time.monotonic()+0.75
            self.death_event_latch_until=time.monotonic()+0.75
            self._log('SCRIPTED DECHRONUS REVIVAL: DeathLink suppressed.')
            return
        self.pending_player_death=None
        self.elixir_revival_latch_until=time.monotonic()+0.75
        self.death_event_latch_until=time.monotonic()+0.75
        if time.monotonic()<self.incoming_deathlink_latch_until:
            msg=f"ELIXIR REVIVAL ({source}); incoming echo suppressed."
        elif self.session_elixir_deathlink:
            self.death_count+=1
            msg=f"DEATHLINK EVENT #{self.death_count}: ELIXIR REVIVAL ({source}); room {room}."
        else:
            msg=f"ELIXIR REVIVAL ({source}); DeathLink disabled for Elixir revivals."
        self._log(msg)
        self._set_ui_var(self.death_state,msg)

    def _begin_player_death(self,gm:int,room:int,previous_hp:int,dechronus_info):
        state=(dechronus_info["state"] & 0x3FFFFF) if dechronus_info else None
        scripted=gm==1 and room==82 and (
            state in (DECHRONUS_SCRIPTED_DEATH_STATE,DECHRONUS_RESCUE_STATE)
            or self.dechronus_scripted_death_latch
        )
        if scripted:
            self.pending_player_death=None
            self.death_event_latch_until=time.monotonic()+0.75
            msg=f"SCRIPTED DECHRONUS DEATH: state={state}; DeathLink suppressed."
            self._log(msg); self._set_ui_var(self.death_state,msg)
            return
        if gm==1:
            # Chelsea: wait for the exact native Elixir branch counter/message.
            self.pending_player_death={
                "started":time.monotonic(),
                "room":room,
                "previous_hp":previous_hp,
            }
            return
        # Bunny Doll / Recall still counts as a real DeathLink death.
        self.death_event_latch_until=time.monotonic()+0.75
        self._emit_outgoing_death("normal/Bunny Doll death",previous_hp,room)

    def _update_pending_player_death(self,gameplay_live:bool):
        p=self.pending_player_death
        if not p:return
        if p['room']==82 and self.dechronus_scripted_death_latch:
            self.pending_player_death=None
            self._log('SCRIPTED DECHRONUS DEATH: pending DeathLink suppressed.')
            return
        elapsed=time.monotonic()-float(p["started"])
        timeout=0.75 if gameplay_live else 0.30
        if elapsed>=timeout:
            prev=int(p["previous_hp"]); oldroom=int(p["room"])
            self.pending_player_death=None
            self.death_event_latch_until=time.monotonic()+0.75
            self._emit_outgoing_death("normal death",prev,oldroom)

    # ------------------------------------------------------------------
    # Activity / AP pickup monitor
    # ------------------------------------------------------------------
    def _gameplay_heartbeat_live(self,mem:WinProcessMemory)->bool:
        now=time.monotonic()
        hb=mem.read_u32(GAMEPLAY_HEARTBEAT_ADDR)
        if self.last_gameplay_heartbeat is None:
            self.last_gameplay_heartbeat=hb
            return False
        if hb!=self.last_gameplay_heartbeat:
            self.last_gameplay_heartbeat=hb
            self.last_gameplay_heartbeat_time=now
        return self._recent_gameplay(now)

    def _recent_gameplay(self, now=None):
        stamp = self.last_gameplay_heartbeat_time
        return stamp > 0 and ((time.monotonic() if now is None else now) - stamp) < 0.75

    def _update_health_lock(self,gameplay_live:bool,gm:int,pidx:int,slot:int,hp:int,max_hp:int)->bool:
        valid=(
            gameplay_live and gm in (0,1) and
            0<=pidx<256 and 0<=slot<256 and
            0<hp<=max_hp<=10000
        )
        key=(gm,pidx,slot)
        if valid:
            if not self.health_locked or self.health_lock_key!=key:
                self.health_locked=True
                self.health_lock_key=key
                self.ap_reconcile_pending=True
                self.weapon_restore_ticks=3
                self._log(
                    f"PLAYER HEALTH LOCK: {'Bunny' if gm==0 else 'Chelsea'}, "
                    f"HP {hp}/{max_hp}. AP state will reconcile once."
                )
            return True
        self.health_locked=False
        self.health_lock_key=None
        self.ap_reconcile_ready=False
        return False

    def _handle_item_marker_check(self, gm, room, px, py):
        return

    def _handle_weapon_check(self,wid:int):
        e=self._weapon_location_entry(wid)
        if not e:self._log(f"Weapon check mode {wid} had no enabled AP location."); return
        self._send_ap_check(int(e["location_id"]),str(e["location_name"]))
        if self.session_mem:self._sync_weapon_location_bits(self.session_mem)

    # ------------------------------------------------------------------
    # Unified live monitor
    # ------------------------------------------------------------------
    def _fail_tracking(self, proc, reason):
        message = 'Game tracking stopped: '+str(reason)
        try:
            if proc.poll() is None:proc.terminate()
            message += ' The randomizer game was closed. Restart and load your last in-game save.'
        except Exception as exc:
            message += f' Close the game now; it could not be stopped automatically ({exc}).'
        self._log(message)
        var = self.__dict__.get('tracking_status')
        if var is not None:self._set_ui_var(var,message)
        bridge = self.__dict__.get('ui_bridge')
        if bridge is not None:bridge.alert(message)

    def _start_session_monitor(self,proc:subprocess.Popen,kind:str):
        self.stop_session_monitor(); self.session_process=proc; self.session_kind=kind; self.session_stop.clear(); self.session_elixir_deathlink=bool(self.elixir_deathlink.get())
        self._native_collection_ready=False
        var=self.__dict__.get('tracking_status')
        if var is not None:self._set_ui_var(var,'')
        self.activity_until=0.0; self.last_player_hp=None; self.pending_player_death=None; self.death_event_latch_until=0.0; self.last_phase=None; self.boss_room_key=None; self.tracked_boss=None; self.boss_started=False; self.force_gear_seen=False; self.honey_seen=False; self.dechronus_seen=False; self.dechronus_last_state=None; self.ap_last_marker_active=False; self.last_reconcile=0.0; self.ap_receive_delay_until=0.0; self.ap_reconcile_ready=False; self.ap_reconcile_pending=False; self.health_locked=False; self.health_lock_key=None; self.last_gameplay_heartbeat=None; self.last_gameplay_heartbeat_time=0.0; self.last_elixir_event_counter=None; self.last_elixir_message_active=False
        if kind=="ap" and self.ap_state is not None:
            self.encountered_bosses={str(x) for x in self.ap_state.get("encountered_bosses",[])}; self.completed_bosses={str(x) for x in self.ap_state.get("completed_bosses",[])}
        else:self.encountered_bosses=set(); self.completed_bosses=set()
        self.force_gear_completed=boss_key(1,79,"Force Gear") in self.completed_bosses; self.dechronus_completed=boss_key(1,82,"DeChronus") in self.completed_bosses

        def run():
            from tracking_health import ProcessingHealth
            health = ProcessingHealth()
            last_warning = 0.0
            mem=None
            reported_mode=None
            try:
                time.sleep(0.25)
                if proc.poll() is not None:return
                mem=WinProcessMemory(proc.pid)
                self.session_mem=mem
                mem.write_u32(GAMEPLAY_HEARTBEAT_ADDR,0)
                mem.write_u32(ELIXIR_EVENT_COUNTER_ADDR,0)
                self.last_gameplay_heartbeat=0
                self.last_gameplay_heartbeat_time=0.0
                self.last_elixir_event_counter=0
                self.last_elixir_message_active=False
                if kind=="ap":
                    if self._is_network_game():
                        from native_ap import WEAPON_MODE_ADDR
                        self._sync_weapon_location_bits(mem,initialize=True)
                        import native_ap
                        mem.write_u32(native_ap.WEAPON_TOUCH_MASK_ADDR,0)
                        mem.write_u32(native_ap.EVENT_SERIAL_ADDR,0)
                        self.ap_last_pickup_event=0
                initialize_map=getattr(type(self),'_initialize_native_map',None)
                if initialize_map is not None:initialize_map(self,mem,kind)
                self._log(f"MONITOR ATTACHED: PID {proc.pid}, mode={kind}. Waiting for gameplay.")
                self._log("Legacy address diagnostic (unused): " + mem.describe_word(LEGACY_MODE_PROBE_ADDR))

                while not self.session_stop.is_set() and proc.poll() is None:
                    try:
                        now=time.monotonic()
                        mem.write_u32(ADDR_CHARACTER_PROGRESS,2)
                        if kind=='rush':
                            self._rush_poll(mem,proc)
                            health.success()
                            self.monitor_heartbeat=now
                            time.sleep(0.02)
                            continue
                        heartbeat_live=self._gameplay_heartbeat_live(mem)
                        gm=None
                        pidx=slot=0
                        if heartbeat_live:
                            room=mem.read_u32(IMAGE_BASE+OFF_CURRENT_ROOM)
                            pidx=mem.read_u32(IMAGE_BASE+OFF_PLAYER_ENTITY)
                            slot=mem.read_u32(IMAGE_BASE+OFF_PLAYER_SLOT)
                            gm=read_game_mode(mem,slot)
                            if gm is None or not 0<=pidx<256:
                                raise ValueError(f"Live gameplay has invalid player state (slot={slot}, entity={pidx})")
                            if gm != reported_mode:
                                address=IMAGE_BASE+OFF_SLOT_FLAGS+slot*4
                                self._log(f"CAMPAIGN: {'Chelsea' if gm else 'Bunny'}, slot={slot}. "
                                          + mem.describe_word(address))
                                reported_mode=gm

                        elixir_event=mem.read_u32(ELIXIR_EVENT_COUNTER_ADDR)

                        if not heartbeat_live:
                            # Completed native collision events remain safe in a
                            # pause/map/results screen; no save-preview reads or
                            # grants are needed to drain this dedicated queue.
                            if kind=='ap' and self._is_network_game():self._poll_native_ap_checks(mem)
                            # If Chelsea just died and gameplay stopped before the
                            # monitor sampled the native Elixir event, the private
                            # hook counter is still safe to inspect here because it
                            # cannot be populated by save-menu data.
                            if (
                                self.pending_player_death is not None and
                                self.last_elixir_event_counter is not None and
                                elixir_event!=self.last_elixir_event_counter
                            ):
                                self._resolve_elixir_revival(
                                    int(self.pending_player_death["room"]),
                                    "native Chelsea Elixir branch",
                                )
                            else:
                                self._update_pending_player_death(False)
                            self.last_elixir_event_counter=elixir_event

                            self._update_health_lock(False,gm,pidx,slot,0,0)
                            self.last_player_hp=None
                            self.last_elixir_message_active=False
                            if kind=="ap":self.ap_reconcile_ready=False
                            self._set_ui_var(
                                self.session_state,
                                "MENU / NON-GAMEPLAY — live player simulation is stopped"
                                if reported_mode is not None else "STARTUP — waiting for live gameplay"
                            )
                            if health.failed_since is not None:
                                var=self.__dict__.get('tracking_status')
                                if var is not None:self._set_ui_var(var,'')
                            health.success(); self.monitor_heartbeat=time.monotonic()
                            time.sleep(0.02)
                            continue

                        hp=mem.read_i32(IMAGE_BASE+OFF_HP_CUR+pidx*4)
                        max_hp=mem.read_i32(IMAGE_BASE+OFF_HP_MAX+pidx*4)
                        x=mem.read_i32(IMAGE_BASE+OFF_X+pidx*4)
                        y=mem.read_i32(IMAGE_BASE+OFF_Y+pidx*4)
                        phase=mem.read_i32(IMAGE_BASE+OFF_PHASE_COUNTER+pidx*4)
                        raw_elixirs=mem.read_i32(IMAGE_BASE+OFF_DOLLS+slot*4) if gm==1 else 0
                        elixir_tracker=mem.read_i32(IMAGE_BASE+OFF_ELIXIR_TRACKER+pidx*4) if gm==1 else 0
                        usable_elixirs=max(0,raw_elixirs-elixir_tracker) if gm==1 else 0
                        health_live=self._update_health_lock(True,gm,pidx,slot,hp,max_hp)

                        # Boss tracking exists only during the actual gameplay loop.
                        if self.boss_room_key!=(gm,room):self._reset_room_diagnostics(gm,room)
                        deinfo=None
                        if gm==1 and room==79:self._track_force_gear_and_honey(room)
                        elif gm==1 and room==82:
                            deinfo=self._dechronus_info(); self._track_dechronus(room,deinfo)
                        elif room in BOSS_ROOMS.get(gm,set()):self._track_regular_boss_presence(gm,room)

                        self._network_live_tick(mem,gm,room,pidx,hp,deinfo)

                        # Exact native Chelsea Elixir branch counter.
                        if (
                            self.last_elixir_event_counter is not None and
                            elixir_event!=self.last_elixir_event_counter
                        ):
                            scripted=(
                                gm==1 and room==82 and
                                (self.dechronus_scripted_death_latch or
                                 (deinfo and deinfo["state"] in (DECHRONUS_SCRIPTED_DEATH_STATE,DECHRONUS_RESCUE_STATE)))
                            )
                            if scripted:
                                self.pending_player_death=None
                                self.death_event_latch_until=now+0.75
                                self._log("NATIVE CHELSEA ELIXIR EVENT inside DeChronus scripted window; DeathLink suppressed.")
                            elif gm==1 and now>=self.elixir_revival_latch_until:
                                self._resolve_elixir_revival(room,"native Chelsea Elixir branch")
                        self.last_elixir_event_counter=elixir_event

                        # Native message 91 is a second direct Elixir confirmation.
                        msg_active=mem.read_u32(IMAGE_BASE+OFF_MESSAGE_ACTIVE+slot*4)
                        msg_id=mem.read_u32(IMAGE_BASE+OFF_MESSAGE_ID+slot*4)
                        elixir_message=(gm==1 and msg_active==0x1000 and msg_id==91)
                        if (
                            elixir_message and not self.last_elixir_message_active and
                            now>=self.elixir_revival_latch_until
                        ):
                            self._resolve_elixir_revival(room,"native Elixir textbox 91")
                        self.last_elixir_message_active=elixir_message

                        # Lethal HP starts a Chelsea pending death. No raw-count
                        # inference is used; the exact native Elixir event wins.
                        if (
                            self.last_player_hp is not None and self.last_player_hp>0 and
                            hp<=0 and max_hp>0 and now>=self.death_event_latch_until
                        ):
                            self._begin_player_death(gm,room,int(self.last_player_hp),deinfo)
                        self._update_pending_player_death(True)
                        self.last_player_hp=hp

                        bits=self._track_boss_flags(gm,slot,True)
                        if gm==0 and room==79 and phase!=self.last_phase:
                            self._log(f"MAMANAJU PHASE: {self.last_phase}->{phase}.")
                        self.last_phase=phase

                        if kind=="ap":
                            # Only touch AP state once we KNOW the gameplay loop is live.
                            self._sync_weapon_location_bits(mem)

                            if self._is_network_game():
                                self._poll_native_ap_checks(mem)

                            self.ap_reconcile_ready=bool(health_live)
                            self._reconcile_ap_inventory()
                        else:self.ap_reconcile_ready=False

                        label=(
                            f"GAMEPLAY | {'Bunny' if gm==0 else 'Chelsea'} | room {room} | "
                            f"HP {hp}/{max_hp}"
                        )
                        if gm==1:
                            label+=(
                                f" | Elixir pool {raw_elixirs}, native used {elixir_tracker}, "
                                f"usable {usable_elixirs}"
                            )
                        if deinfo:label+=f" | DeChronus {deinfo['state']}"
                        self._set_ui_var(self.session_state,label)
                        if health.failed_since is not None:
                            var=self.__dict__.get('tracking_status')
                            if var is not None:self._set_ui_var(var,'')
                        health.success(); self.monitor_heartbeat=time.monotonic()
                    except Exception as exc:
                        if self.session_stop.is_set() or proc.poll() is not None:break
                        moment=time.monotonic()
                        if moment-last_warning>=1:
                            phase = "startup" if self.last_gameplay_heartbeat_time == 0 else "after gameplay started"
                            self._log(f"MONITOR WARNING ({phase}): {exc}");last_warning=moment
                            var=self.__dict__.get('tracking_status')
                            if var is not None:self._set_ui_var(var,'Tracking retry: '+str(exc))
                        if health.failed(moment,exc):
                            self._fail_tracking(proc,exc);break
                    time.sleep(0.02)
            except Exception as exc:
                if not self.session_stop.is_set() and proc.poll() is None:self._fail_tracking(proc,exc)
            finally:
                if mem:
                    try:mem.close()
                    except Exception:pass
                self._session_ended()
                self._native_collection_ready=False
                self.session_mem=None; self._log("SESSION ENDED."); self._set_ui_var(self.session_state,"Session ended.")
        self.session_thread=threading.Thread(target=run,daemon=True); self.session_thread.start()
        try:self._start_watchdog(proc)
        except Exception as exc:
            self._fail_tracking(proc,'The monitoring safeguard could not start: '+str(exc))

    def stop_session_monitor(self):
        self.session_stop.set(); th=self.session_thread
        if self.session_mem:
            try:self.session_mem.close()
            except Exception:pass
        if th and th.is_alive() and th is not threading.current_thread():
            try:th.join(timeout=0.5)
            except Exception:pass
        self.session_thread=None; self.session_mem=None; self.session_process=None; self.session_kind=None

    # ------------------------------------------------------------------
    # Launch modes
    # ------------------------------------------------------------------
    def play_randomized(self):
        self._assert_no_game_running()
        game_folder = self.game_path()
        seed = self._parse_seed(self.seed)
        self.seed.set(str(seed))
        history_key = self._history_key()
        args = (seed, self.local_difficulty.get()=="Easy", self.local_map_mode.get(),
                self.local_items.get(), self.local_weapons.get())
        messages = queue.SimpleQueue()
        dialog = tk.Toplevel(self)
        dialog.title(f"Preparing seed {seed}")
        dialog.transient(self)
        dialog.protocol("WM_DELETE_WINDOW", dialog.bell)
        self.status.set("Preparing game files…")
        ttk.Label(dialog, textvariable=self.status, padding=18).pack()
        try:
            dialog.grab_set()
        except tk.TclError:
            dialog.destroy()
            raise
        self.generating_seed = seed
        self._update_connection_color()

        def prepare():
            stage = None
            started = time.monotonic()
            def report(label):
                nonlocal stage, started
                now = time.monotonic()
                if stage:
                    self._log(f"LOCAL {seed}: {stage} took {now-started:.2f}s")
                stage, started = label, now
                messages.put(("stage", label))
            try:
                report("Preparing game files")
                prepare_runtime(game_folder, "Local")
                manifest = generate_item_seed(*args, report_stage=report)
                report("Configuring game")
                set_weapon_pickup_checks(False)
                set_fake_ap_pickup_patch(False)
                import native_ap
                exe = RUNTIME_DIR / 'bunnymustdie_rando.exe'
                native_ap.configure(exe, 0, session_kind='local', placements=manifest)
                if manifest.get('bunny_entrances') or manifest.get('chelsea_entrances'):
                    import native_entrances
                    native_entrances.configure(exe, manifest.get('bunny_entrances'), manifest.get('chelsea_entrances'))
                report("Starting game")
                messages.put(("ready", manifest))
            except Exception as exc:
                self._log(f"LOCAL {seed}: {stage} failed after {time.monotonic()-started:.2f}s: {exc}")
                messages.put(("error", str(exc)))

        def poll():
            try:
                while True:
                    kind, value = messages.get_nowait()
                    if kind == "stage":
                        self.status.set(value + "…")
                        continue
                    if kind == "error":
                        raise RuntimeError(value)
                    started = time.monotonic()
                    self._finish_local_launch(seed, history_key, value)
                    self._log(f"LOCAL {seed}: Starting game took {time.monotonic()-started:.2f}s")
                    break
            except queue.Empty:
                self.after(50, poll)
                return
            except Exception as exc:
                self.status.set(f"Launch failed: {exc}")
                messagebox.showerror(APP_NAME, str(exc), parent=dialog)
            dialog.destroy()
            self.generating_seed = None
            self._update_connection_color()

        try:
            threading.Thread(target=prepare, name="Local seed preparation", daemon=True).start()
        except Exception:
            dialog.destroy()
            self.generating_seed = None
            self._update_connection_color()
            raise
        self.after(50, poll)

    def _finish_local_launch(self, seed, history_key, manifest):
        self.running_seed = seed
        self.local_layouts=(manifest.get('bunny_entrances'),manifest.get('chelsea_entrances'))
        self.connections_view.load(self.local_layouts[0],self.local_tracker_directory)
        self._history_after_edit()
        self.history_active=history_key
        self.history_masks=[[0,0],[0,0]]
        for row in manifest['entries']:
            address,bit=persistent_flag_locations(row['placed_item_index'],0)[0]
            self.history_masks[row['gamemode']][int(address==IMAGE_BASE+OFF_BITS_MID)] |= bit
        self.seed_history.remember(self.history_active)
        self.remember(); proc=launch_runtime(); self._start_session_monitor(proc,"local"); self.status.set(f"Local seed: {seed}"); self._log(f"LOCAL RANDOMIZER LAUNCH: seed {seed}.")

    def on_close(self):
        try:self.remember(); self._save_ap_state()
        except Exception:pass
        self.stop_session_monitor(); self.destroy(); self.instance_lock.close()


from ap_client import NetworkMixin
from entrance_test_ui import EntranceTestMixin

from boss_rush import BossRushMixin

class Launcher(BossRushMixin, EntranceTestMixin, NetworkMixin, LauncherBase):
    pass


if __name__ == "__main__":
    required_assets=[MAPPING_PATH,ASSET_DIR / "map-sha256.txt"]
    if not all(p.exists() for p in required_assets):
        messagebox.showerror(APP_NAME,"Required assets are missing. Keep the assets folder next to this script.")
        raise SystemExit(1)
    Launcher().mainloop()

"""Validated x86 hooks for the single supported executable. No assembler needed."""
import struct
import subprocess
from pathlib import Path

STATE_BASE = 0x317a000
WEAPON_MODE_ADDR = STATE_BASE
WEAPON_UNLOCK_MASK_ADDR = STATE_BASE + 4
WEAPON_TOUCH_MASK_ADDR = STATE_BASE + 8
EVENT_SERIAL_ADDR = STATE_BASE + 12
EVENT_RING_ADDR = STATE_BASE + 128
EVENT_CAPACITY = 128
EVENT_RECORD_SIZE = 24
CAMPAIGN_ADDR = STATE_BASE + 16
TEXT_ADDR = STATE_BASE + 3200
TEXT_BYTES = 768
MAP_MODE_ADDR = STATE_BASE + 3968  # 0 native, 1 local, 2 AP
COLLECTED_ADDR = STATE_BASE + 3972  # two words per campaign; no inventory alias
HINTED_ADDR = STATE_BASE + 3988  # same item indices; independent of ownership
MAP_CHECKED_ADDR = STATE_BASE + 4004  # local/server checks, separate from physical %
ROOM_BITMAP_ADDR = STATE_BASE - 0x1000 + 3840  # read-only, 28 words per mode
CHECK_MESSAGE = 0x424D4401
RECEIVE_MESSAGE = 0x424D4402
from native_code import CODE

# File offsets in the supported executable's original .text section.
SCORE_SUBMISSIONS = (0x450ad0, 0x450ba0)
SCORE_DISABLED = bytes.fromhex('31c0c20800')

# Existing conditional branches around Steam writes in the supported build.
# Always take the game's own skip path, preserving stack handling and local results.
STEAM_ACHIEVEMENT_BRANCHES = (
    (0x42e676, 0x15), (0x42e71c, 0x15),  # campaign awards
    (0x433204, 0x1d), (0x4332d7, 0x15), (0x43339f, 0x15), (0x433444, 0x15),
    (0x450158, 0x15),  # common award function
    (0x44fff0, 0x1a), (0x45025b, 0x1a), (0x45037b, 0x1a), (0x4504ab, 0x1a),  # progress stats
)


def launch_protected_game(exe,mode):
    from native_saves import SAVE
    with exe.open('rb') as image:
        # Native remote lookup uses the narrow name; remote writes and local
        # I/O use the wide name. Check the strings the game actually references.
        for offset,encoding in ((0x2428a8,'ascii'),(0x24288c,'utf-16le')):
            expected=(SAVE+'\0').encode(encoding)
            image.seek(offset)
            if image.read(len(expected))!=expected:
                raise RuntimeError(f'Launch stopped: the game is not configured for the {mode} save.')
        for address in SCORE_SUBMISSIONS:
            image.seek(address-0x400c00)
            if image.read(len(SCORE_DISABLED))!=SCORE_DISABLED:
                raise RuntimeError('Launch stopped because Steam leaderboard protection could not be verified.')
        for address, distance in STEAM_ACHIEVEMENT_BRANCHES:
            image.seek(address-0x400c00)
            if image.read(2) != bytes((0xeb, distance)):
                raise RuntimeError('Launch stopped because Steam achievement protection could not be verified.')
    return subprocess.Popen([str(exe)],cwd=str(exe.parent))

def _jump(origin, destination, length=5):
    return b'\xe9'+struct.pack('<i',destination-origin-5)+b'\x90'*(length-5)


def item_map_index(item_id):
    if item_id!=int(item_id):raise ValueError('Invalid native item ID')
    item_id=int(item_id)
    index=item_id-56 if item_id>=64 else item_id-8 if item_id>=40 else item_id
    if not 0<=index<56:raise ValueError('Invalid item-map index')
    return index


def collection_words(rows, collected):
    words=[0,0,0,0]
    for row in rows:
        if row['category']!='item' or row['location_id'] not in collected:continue
        index=item_map_index(row['item_index'])
        words[row['gamemode']*2+index//32]|=1<<(index%32)
    return words


def room_map_words():
    """Real room cells from bundled vanilla headers, not exploration state."""
    from game_map_assets import crypt_room
    words=[0]*56
    for gm,count in ((0,86),(1,87)):
        for room in range(count):
            number=room+gm*88
            path=Path(__file__).resolve().parent/'assets'/'maps'/f'map{number:03d}.dat'
            header=struct.unpack('<16i',crypt_room(path.read_bytes()[:64],number))
            x,y,w,h=header[8:12]
            if not (0<=x<32 and 0<=y<28 and 0<w<=32-x and 0<h<=28-y):
                raise ValueError('Invalid native map room bounds.')
            for row in range(y,y+h):
                for col in range(x,x+w):words[gm*28+row]|=0x80000000>>col
    return words


def configure(exe, mode, campaign_mode=2, *, session_kind='ap', placements=None, collected=None, hinted=None, map_checked=None):
    if mode not in (0,1,2): raise ValueError('Invalid weapon mode')
    if campaign_mode not in (0,1,2): raise ValueError('Invalid campaign mode')
    if session_kind not in ('ap','local'):raise ValueError('Invalid native session kind')
    path = Path(exe); data = bytearray(path.read_bytes())
    pe = struct.unpack_from('<I',data,0x3c)[0]
    count = struct.unpack_from('<H',data,pe+6)[0]
    opt = pe+24; table = opt+struct.unpack_from('<H',data,pe+20)[0]
    sections = [table+40*i for i in range(count)]
    added = next((off for off in sections if data[off:off+8].rstrip(b'\0')==b'.bmdap'),None)
    if added is None:
        align, file_align = struct.unpack_from('<II',data,opt+32)
        round_up = lambda n,a:(n+a-1)//a*a
        rva = round_up(max(struct.unpack_from('<I',data,off+12)[0]+max(struct.unpack_from('<II',data,off+8)[0],struct.unpack_from('<I',data,off+16)[0]) for off in sections),align)
        raw = round_up(len(data),file_align); raw_size = round_up(4096,file_align)
        added = table+40*count
        headers_size = struct.unpack_from('<I',data,opt+60)[0]
        if added+40>headers_size or any(data[added:added+40]): raise ValueError('No free PE section header.')
        data.extend(b'\0'*(raw+raw_size-len(data)))
        struct.pack_into('<8sIIIIIIHHI',data,added,b'.bmdap',4096,rva,raw_size,raw,0,0,0,0,0x60000020)
        struct.pack_into('<H',data,pe+6,count+1)
        struct.pack_into('<I',data,opt+56,round_up(rva+4096,align))
        struct.pack_into('<I',data,opt+4,struct.unpack_from('<I',data,opt+4)[0]+raw_size)
    struct.pack_into('<I',data,added+8,4096)
    rva, raw = struct.unpack_from('<I',data,added+12)[0],struct.unpack_from('<I',data,added+20)[0]
    if 0x400000+rva != STATE_BASE-0x1000:
        raise ValueError('Unexpected native AP code address.')
    if struct.unpack_from('<I',data,added+16)[0] < 4096:
        raise ValueError('Old native AP section: rebuild the runtime from the original game executable.')
    state_header = next((off for off in sections if data[off:off+8].rstrip(b'\0')==b'.bmdst'),None)
    if state_header is None:
        count = struct.unpack_from('<H',data,pe+6)[0]
        state_header = table+40*count
        if state_header+40>struct.unpack_from('<I',data,opt+60)[0] or any(data[state_header:state_header+40]):
            raise ValueError('No free state section header.')
        state_rva = rva+0x1000
        state_raw=(len(data)+511)//512*512
        data.extend(b'\0'*(state_raw+4096-len(data)))
        struct.pack_into('<8sIIIIIIHHI',data,state_header,b'.bmdst',4096,state_rva,4096,state_raw,0,0,0,0,0xC0000040)
        struct.pack_into('<H',data,pe+6,count+1)
        struct.pack_into('<I',data,opt+8,struct.unpack_from('<I',data,opt+8)[0]+4096)
        struct.pack_into('<I',data,opt+56,state_rva+4096)
    if struct.unpack_from('<I',data,state_header+12)[0]+0x400000 != STATE_BASE:
        raise ValueError('Unexpected native AP state address.')
    state_size,state_raw=struct.unpack_from('<II',data,state_header+16)
    if state_size<4096:raise ValueError('Old native state section: rebuild the game runtime.')
    words=[0,0,0,0] if collected is None else list(collected)
    if len(words)!=4 or any(type(w) is not int or not 0<=w<=0xffffffff for w in words):
        raise ValueError('Invalid initial collection flags.')
    data[state_raw:state_raw+4096]=b'\0'*4096
    struct.pack_into('<I',data,state_raw,mode)
    struct.pack_into('<I',data,state_raw+16,campaign_mode)
    struct.pack_into('<I4I',data,state_raw+3968,2 if session_kind=='ap' else 1,*words)
    hints=[0,0,0,0] if hinted is None else list(hinted)
    if len(hints)!=4 or any(type(w) is not int or not 0<=w<=0xffffffff for w in hints):
        raise ValueError('Invalid initial hint flags.')
    struct.pack_into('<4I',data,state_raw+3988,*hints)
    checked=words if map_checked is None else list(map_checked)
    if len(checked)!=4 or any(type(w) is not int or not 0<=w<=0xffffffff for w in checked):
        raise ValueError('Invalid initial map check flags.')
    struct.pack_into('<4I',data,state_raw+4004,*checked)
    def file_offset(va):
        for header in sections:
            size,start,raw_size,offset=struct.unpack_from('<IIII',data,header+8)
            if start<=va-0x400000<start+raw_size:return offset+va-0x400000-start
        raise ValueError(f'Unknown native address {va:X}')
    coordinates=file_offset(0x6e9548)
    # Preserve the original table inside unused RX-section data so repeated
    # local/AP configuration cannot compound the local seed's permutation.
    if bytes(data[raw+2936:raw+2944])==b'BMDMAP01':
        original_coordinates=bytes(data[raw+2944:raw+3840])
    elif bytes(data[raw+2040:raw+2048])==b'BMDMAP01':
        original_coordinates=bytes(data[raw+2048:raw+2944])
    else:original_coordinates=bytes(data[coordinates:coordinates+896])
    if len(CODE)>2936:raise ValueError('Native code overlaps map data.')
    data[raw:raw+4096]=bytes(4096)
    data[raw:raw+len(CODE)]=CODE
    data[raw+2936:raw+2944]=b'BMDMAP01'
    data[raw+2944:raw+3840]=original_coordinates
    struct.pack_into('<56I',data,raw+3840,*room_map_words())
    data[coordinates:coordinates+896]=original_coordinates
    if session_kind=='local':
        if not isinstance(placements,dict) or len(placements.get('entries',[]))!=100:
            raise ValueError('Local map requires the complete seed manifest.')
        reordered=bytearray(896);seen=set()
        for row in placements['entries']:
            gm=row['gamemode'];source=gm*448+item_map_index(row['original_item_index'])*8
            target=gm*448+item_map_index(row['placed_item_index'])*8
            if gm not in (0,1) or target in seen:raise ValueError('Invalid local map permutation.')
            seen.add(target);reordered[target:target+8]=original_coordinates[source:source+8]
        data[coordinates:coordinates+896]=reordered
    hooks = [('weapon',0,0x24128,0x424d28,bytes.fromhex('8d7509e8a0')),
             ('spawn',256,0x622c,0x406e2c,bytes.fromhex('85049d486af700')),
             ('drop',384,0x4036b,0x440f6b,bytes.fromhex('853495486af700')),
             ('marker',512,0x24087,0x424c87,bytes.fromhex('83fd167561')),
             ('torch',768,0x7462,0x408062,bytes.fromhex('3bc2742584db')),
             ('text',896,0x2d890,0x42e490,bytes.fromhex('81ec00020000')),
             ('position',1024,0x2ddfb,0x42e9fb,bytes.fromhex('568d9c2444080000')),
             ('dispatch',1152,0x40295,0x440e95,bytes.fromhex('3dc80000007d08')),
             ('map_low',1216,file_offset(0x42ddb8),0x42ddb8,bytes.fromhex('85048d2867f7000f95c084c0')),
             ('map_high',1280,file_offset(0x42dfd4),0x42dfd4,bytes.fromhex('85048d68bef600')),
             ('menu_count',1536,file_offset(0x430ed0),0x430ed0,bytes.fromhex('81c100000100')),
             ('result_b',1792,file_offset(0x4318c0),0x4318c0,bytes.fromhex('8b5c242403db')),
             ('result_a',1856,file_offset(0x432f26),0x432f26,bytes.fromhex('8b4424246a00')),
             ('map_rooms',1920,file_offset(0x42db6e),0x42db6e,bytes.fromhex('8511750b807c241300')),
             ('room_tint',2112,file_offset(0x42dc20),0x42dc20,bytes.fromhex('8986c099b800')),
             ('item_tint',2240,file_offset(0x42de6e),0x42de6e,bytes.fromhex('8986c099b800'))]
    for name,delta,offset,va,original in hooks:
        origin = 0x400000+rva+delta
        patched = _jump(va,origin,len(original))
        current = bytes(data[offset:offset+len(original)])
        allowed = {original,patched}
        if name=='weapon':allowed.add(bytes.fromhex('e993601a00'))
        if name=='marker':allowed.add(bytes.fromhex('e904611a00'))
        if current not in allowed:raise ValueError(f'Unrecognized {name} hook bytes.')
        native = ((session_kind=='local' and name in ('weapon','spawn','drop','marker','torch','text','position','dispatch'))
                  or (mode==0 and name in ('weapon','spawn','drop','torch')))
        data[offset:offset+len(original)] = original if native else patched
    # Both score submission entry points return without calling Steam. Local
    # timers/results remain intact; the functions use callee cleanup of 8 bytes.
    for va in SCORE_SUBMISSIONS:
        offset=file_offset(va);original=bytes.fromhex('515355568b');blocked=SCORE_DISABLED
        if bytes(data[offset:offset+5]) not in (original,blocked):raise ValueError('Unknown leaderboard function')
        data[offset:offset+5]=blocked
    for address, distance in STEAM_ACHIEVEMENT_BRANCHES:
        offset = file_offset(address)
        original = bytes((0x75, distance))
        disabled = bytes((0xeb, distance))
        if data[offset:offset+2] not in (original, disabled):
            raise ValueError(f'Unrecognized Steam achievement branch at {address:#x}.')
        data[offset:offset+2] = disabled
    # Skip only each campaign's low-item achievement block in AP builds.
    for va,target,original in ((0x43347a,0x4335a3,bytes.fromhex('837c2424080f8d1e010000')),
                               (0x43358e,0x4335a3,bytes.fromhex('83ff087d10'))):
        offset=file_offset(va);blocked=_jump(va,target,len(original))
        if bytes(data[offset:offset+len(original)]) not in (original,blocked):raise ValueError('Unknown low-percent achievement branch')
        data[offset:offset+len(original)]=blocked if session_kind=='ap' else original
    path.write_bytes(data)

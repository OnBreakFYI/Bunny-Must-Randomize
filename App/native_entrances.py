"""One-shot testing or immutable, seed-specific Bunny doorway routing."""
import secrets
import struct
from pathlib import Path
from entrance_code import CODE

CODE_ADDR=0x317b000
STATE=0x317c000
SIGNATURE=0x32544e45
COMMIT_SITE=0x42a24b


def configure(path, layout=None, chelsea=None, *, rush=False):
    data=bytearray(Path(path).read_bytes())
    pe=struct.unpack_from('<I',data,60)[0];opt=pe+24
    table=opt+struct.unpack_from('<H',data,pe+20)[0]
    count=struct.unpack_from('<H',data,pe+6)[0]
    if not any(data[table+i*40:table+i*40+8].rstrip(b'\0')==b'.bmdst' for i in range(count)):
        raise ValueError('Configure the standard native runtime before entrance testing.')
    def sections():return [table+i*40 for i in range(struct.unpack_from('<H',data,pe+6)[0])]
    def offset(va):
        for off in sections():
            size,rva,n,raw=struct.unpack_from('<IIII',data,off+8)
            if rva<=va-0x400000<rva+n:return raw+va-0x400000-rva
        raise ValueError('Unknown entrance hook address')
    regions=[(b'.bmdex',CODE_ADDR,0x60000020,4096),(b'.bmdes',STATE,0xc0000040,16384)]
    if rush:regions.append((b'.bmdrush',STATE+16384,0x60000020,8192))
    for name,va,flags,length in regions:
        existing=next((s for s in sections() if data[s:s+8].rstrip(b'\0')==name),None)
        if existing is None:
            count=struct.unpack_from('<H',data,pe+6)[0];s=table+count*40
            if s+40>struct.unpack_from('<I',data,opt+60)[0] or any(data[s:s+40]):
                raise ValueError('No free entrance-test section header')
            align,file_align=struct.unpack_from('<II',data,opt+32)
            rva=va-0x400000
            end=max(struct.unpack_from('<I',data,h+12)[0]+max(struct.unpack_from('<I',data,h+8)[0],struct.unpack_from('<I',data,h+16)[0]) for h in sections())
            if (end+align-1)//align*align!=rva:raise ValueError('Unexpected entrance-test code address')
            raw=(len(data)+file_align-1)//file_align*file_align
            data.extend(bytes(raw+length-len(data)))
            struct.pack_into('<8sIIIIIIHHI',data,s,name,length,rva,length,raw,0,0,0,0,flags)
            struct.pack_into('<H',data,pe+6,count+1)
            size_field=opt+4 if flags&0x20000000 else opt+8
            struct.pack_into('<I',data,size_field,struct.unpack_from('<I',data,size_field)[0]+length)
            struct.pack_into('<I',data,opt+56,rva+length)
        else:
            if struct.unpack_from('<I',data,existing+12)[0]!=va-0x400000:raise ValueError('Wrong entrance section address')
            if struct.unpack_from('<I',data,existing+16)[0]!=length:raise ValueError('Refresh the runtime before changing entrance hook format.')
        raw=offset(va);data[raw:raw+length]=bytes(length)
    if len(CODE)>4096:raise ValueError('Entrance hook too large')
    raw=offset(CODE_ADDR);data[raw:raw+len(CODE)]=CODE
    struct.pack_into('<I',data,offset(STATE),SIGNATURE)
    if layout is not None:
        from entrance_world import route_rows
        rows=route_rows(layout)
        if not 0<len(rows)<=240:raise ValueError('Invalid entrance route table size')
        struct.pack_into('<I',data,offset(STATE)+80,len(rows))
        for i,row in enumerate(rows):
            struct.pack_into('<8I',data,offset(STATE)+256+i*32,*(v&0xffffffff for v in row))
    if chelsea is not None:
        from chelsea_world import route_rows as chelsea_rows
        rows = chelsea_rows(chelsea)
        if not 0 < len(rows) <= 240:
            raise ValueError('Invalid Chelsea route table size')
        base = offset(STATE)+8192
        struct.pack_into('<I',data,base+80,len(rows))
        for i,row in enumerate(rows):
            struct.pack_into('<8i',data,base+256+i*32,*row)
    # Restore the two early selector hooks from1.3.4 when reconfiguring an
    # already prepared test executable. New launches start from the original.
    for site,target in ((0x448bb8,CODE_ADDR),(0x44ba04,CODE_ADDR+64)):
        original=bytes.fromhex('c704bda828f70000000000')
        raw=offset(site);old=b'\xe9'+struct.pack('<i',target-site-5)+b'\x90'*(len(original)-5)
        if bytes(data[raw:raw+len(original)]) not in (original,old):
            raise ValueError('Unsupported legacy entrance selector bytes')
        data[raw:raw+len(original)]=original
    for site,target,original in ((0x43da47,CODE_ADDR+3840,bytes.fromhex('a1d8f4be00')),
                                 (COMMIT_SITE,CODE_ADDR,bytes.fromhex('8b148da8abf600')),
                                 (0x424510,CODE_ADDR+2048,bytes.fromhex('8b04b5880cf700'))):
        raw=offset(site);patch=b'\xe9'+struct.pack('<i',target-site-5)+b'\x90'*(len(original)-5)
        if bytes(data[raw:raw+len(original)]) not in (original,patch):
            raise ValueError('Unsupported entrance selector bytes')
        data[raw:raw+len(original)]=patch
    Path(path).write_bytes(data)


def arm(mem,target):
    if mem.read_u32(STATE)!=SIGNATURE:raise ValueError('Close the game and launch the updated entrance-test game first.')
    gm=target['gamemode'];room=target['room'];code=target['code']
    if gm not in (0,1) or not 0<=room<=85+gm or code not in (9,10,11,12):raise ValueError('Invalid entrance target')
    token=secrets.randbelow(0x7ffffffe)+1
    mem.write_u32(STATE+4,0)
    mem.write_bytes(STATE+8,struct.pack('<5I',gm,room,code,target['world_x'],target['world_y']))
    mem.write_u32(STATE+4,token)
    return token


def disarm(mem):
    if mem.read_u32(STATE)!=SIGNATURE:raise ValueError('Not an entrance-test runtime')
    mem.write_u32(STATE+128,0)
    mem.write_u32(STATE+4,0)


def event(mem):
    token=mem.read_u32(STATE+36)
    if not token:return None
    values=[mem.read_u32(STATE+off) for off in (40,44,48,52,56,64)]
    if mem.read_u32(STATE+36)!=token:return None
    def signed(v):return v if v<0x80000000 else v-0x100000000
    return dict(token=token,source_room=values[0],source_x=signed(values[1]),source_y=signed(values[2]),
                source_direction=values[3],target_room=values[4],gamemode=values[5])


def select_test_pair(mem, rows):
    if mem.read_u32(STATE) != SIGNATURE or mem.read_u32(STATE+80):
        raise ValueError('Launch Entrance Test before selecting a pair.')
    active = mem.read_u32(STATE+128)
    previous = active or mem.read_u32(STATE+132)
    generation = (previous + 1) & 0xffffffff or 2
    bank = STATE+7936 + (generation & 1)*64
    mem.write_bytes(bank, struct.pack('<16i', *rows[0], *rows[1]))
    mem.write_u32(STATE+4, 0)
    mem.write_u32(STATE+128, generation)
    return generation

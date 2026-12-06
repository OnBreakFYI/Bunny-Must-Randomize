"""Stable physical-doorway identities derived from the supported room files."""
from copy import deepcopy
from functools import lru_cache
import json
import struct
from pathlib import Path
from game_map_assets import crypt_room

DIRECTIONS = {1:'Right', 2:'Right', 3:'Right', 4:'Down', 5:'Left', 6:'Left', 7:'Left', 8:'Up'}
OPPOSITE = {'Right':'Left', 'Left':'Right', 'Down':'Up', 'Up':'Down'}
ENTRY_CODE = {'Left':9, 'Up':10, 'Right':11, 'Down':12}
INWARD = {9:(64,0), 10:(0,64), 11:(-64,0), 12:(0,-64)}
STATUSES = ('Untested', 'Open', 'Requirements', 'Locked', 'One-way', 'Unsafe')


def build_catalog(directory=None):
    if directory is None:
        # Consumers annotate their own port records. Keep the cached originals private.
        return deepcopy(_bundled_catalog())
    return _read_catalog(Path(directory))


@lru_cache(maxsize=1)
def _bundled_catalog():
    return _read_catalog(Path(__file__).parent/'assets'/'maps')


def _read_catalog(directory):
    rooms, ports = {}, []
    for gm, count in ((0,86),(1,87)):
        for room_id in range(count):
            number = room_id + gm*88
            raw = crypt_room((directory/f'map{number:03}.dat').read_bytes(),number)
            header = struct.unpack_from('<32I',raw)
            w,h = header[1:3]
            if not (0 < w*h <= 2520 and 128+w*h*4+1920 <= len(raw)):
                raise ValueError('Unsupported room geometry')
            tiles = struct.unpack_from(f'<{w*h}I',raw,128)
            room = dict(gamemode=gm,room=room_id,file_number=number,width=w,height=h,
                        origin=[header[8]*640,header[9]*448],exits=[])
            rooms[(gm,room_id)] = room
            for tag in range(1,9):
                remaining = {(i%w,i//w) for i,t in enumerate(tiles) if t&511 == tag}
                segments = []
                while remaining:
                    todo=[remaining.pop()];segment=[]
                    while todo:
                        x,y=todo.pop();segment.append((x,y))
                        for p in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                            if p in remaining:remaining.remove(p);todo.append(p)
                    segments.append(sorted(segment))
                for index,segment in enumerate(sorted(segments)):
                    direction=DIRECTIONS[tag]
                    axis=1 if direction in ('Left','Right') else 0
                    lo,hi=min(t[axis] for t in segment),max(t[axis] for t in segment)
                    # Match the engine's normal inset for entry from this side.
                    x,y=(segment[0][0]*32,segment[0][1]*32)
                    if direction in ('Left','Right'):
                        x=32 if direction=='Left' else (w-2)*32;y=(lo+hi)*16
                    else:
                        y=32 if direction=='Up' else (h-2)*32;x=(lo+hi)*16
                    p=dict(key=f'{gm}:{room_id:03}:t{tag}:s{index}',gamemode=gm,room=room_id,
                           number=len(room['exits'])+1,tag=tag,segment=index,direction=direction,
                           destination=header[15+tag],tiles=segment,arrival=[x,y],
                           span=[lo*32+room['origin'][axis],hi*32+room['origin'][axis]],
                           shared_slot=len(segments)>1,arrival_only=False)
                    room['exits'].append(p);ports.append(p)
    # Identify original counterparts by opposite side and overlapping world span.
    arrivals=[]
    for p in ports:
        target=rooms[(p['gamemode'],p['destination'])]
        peers=[q for q in target['exits'] if q['direction']==OPPOSITE[p['direction']]
               and max(p['span'][0],q['span'][0])<=min(p['span'][1],q['span'][1])]
        p['counterparts']=[q['key'] for q in peers]
        if not peers:
            source=rooms[(p['gamemode'],p['room'])]
            tile=p['tiles'][len(p['tiles'])//2]
            code=ENTRY_CODE[OPPOSITE[p['direction']]];dx,dy=INWARD[code]
            xy=[source['origin'][0]+tile[0]*32-target['origin'][0]+dx,
                source['origin'][1]+tile[1]*32-target['origin'][1]+dy]
            i=sum(a['gamemode']==p['gamemode'] and a['room']==p['destination'] for a in arrivals)+1
            arrivals.append(dict(key=f'{p["gamemode"]}:{p["destination"]:03}:arrival:{p["key"]}',
                gamemode=p['gamemode'],room=p['destination'],number=i,tag=None,segment=None,
                direction=OPPOSITE[p['direction']],destination=None,tiles=[],arrival=xy,
                shared_slot=False,arrival_only=True,source=p['key'],counterparts=[]))
    # This opening is solid in map003 until room13's event turns it into exit
    # tiles. Its original identity preserves all previously exported notes.
    extra=next(a for a in arrivals if a['key']=='0:003:arrival:0:011:t5:s0')
    extra.update(arrival_only=False,virtual=True,number=6,tag=3,segment=1,
                 destination=11,tiles=[(19,58),(19,59)],counterparts=['0:011:t5:s0'])
    rooms[0,3]['exits'].append(extra)
    next(p for p in ports if p['key']=='0:011:t5:s0')['counterparts']=[extra['key']]
    entries=sorted(ports+arrivals,key=lambda p:(p['gamemode'],p['room'],p['arrival_only'],p['number']))
    for p in entries:
        name='Bunny' if p['gamemode']==0 else 'Chelsea'
        kind='Arrival' if p['arrival_only'] else 'Exit'
        p['label']=f'{name} · Room {p["room"]} · {kind} {p["number"]} · {p["direction"]}'
        if p.get('virtual'):p['label']='Bunny · Room 3 · Exit 2B · Right (room 13 event)'
        if p['arrival_only']:p['label']+=' (no return door)'
    return rooms,entries


def landing(room,entry,dx=0,dy=0):
    if type(dx) is not int or type(dy) is not int:raise ValueError('Offsets must be whole numbers.')
    x,y=entry['arrival'][0]+dx,entry['arrival'][1]+dy
    if not (0<=x<room['width']*32 and 0<=y<room['height']*32):
        raise ValueError('Landing is outside the room. Adjust the offsets.')
    code=ENTRY_CODE[entry['direction']];ix,iy=INWARD[code]
    return dict(gamemode=entry['gamemode'],room=entry['room'],code=code,x=x,y=y,
                world_x=room['origin'][0]+x-ix,world_y=room['origin'][1]+y-iy)


class Notes:
    def __init__(self,path):
        self.path=Path(path);self.data={'format':1,'entries':{},'history':[]}
        self.recovered=False
        if self.path.exists() or self.path.with_name(self.path.name+'.bak').exists():
            from ap_session import read_json_state
            def validate(data):
                if (data.get('format')!=1 or not isinstance(data.get('entries'),dict) or not isinstance(data.get('history'),list)
                        or any(not isinstance(v,dict) or v.get('status','Untested') not in STATUSES for v in data['entries'].values())):
                    raise ValueError('Unsupported entrance notes file; preserve it before continuing.')
            self.data,self.recovered=read_json_state(self.path,validate)

    def save(self):
        from ap_session import atomic_json
        atomic_json(self.path,self.data,backup=True)

    def entry(self,key):
        return self.data['entries'].get(key,{})

    def set(self,key,**values):
        if values.get('status','Untested') not in STATUSES:raise ValueError('Unknown test status')
        self.data['entries'][key]=values;self.save()

    def record(self,event):
        self.data['history'].append(event)
        try:self.save()
        except Exception:
            self.data['history'].pop();raise

    def export(self,path,entries):
        from ap_session import atomic_json
        atomic_json(Path(path),dict(format=1,entries=[dict(p,notes=self.entry(p['key'])) for p in entries],
                                   vertical_pairs=self.data.get('vertical_pairs',{}),history=self.data['history']))

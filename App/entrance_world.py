"""Bunny paired entrance layouts, reviewed traversal rules and item-aware fill.

The prose test export is bundled as evidence, not executed. These explicit
rules replace vanilla inter-room prerequisites; pickup rules below retain only
requirements within a room. Ordinary doorways always have reciprocal partners;
blocked arrivals must first be approached and opened from inside their room.
Natural one-way landings and drops must have an onward return loop.
"""
import collections
import functools
import random
import struct
from pathlib import Path
from entrance_catalog import build_catalog, landing, OPPOSITE
from game_map_assets import crypt_room
from bmd_logic.data import ITEMS
from bmd_logic.rules import compile_rule
from bmd_logic.local import Inventory
from bmd_logic.rules import ALIASES

VERSION = 12
MODES = PLAYABLE_MODES = ('Vanilla', 'Full Completion', 'Truly Random')
BUNNY_ROWS = tuple(r for r in ITEMS if r['gamemode'] == 0 and r['category'] == 'item')
PROGRESSION = frozenset((0,1,2,3,4,5,6,7,8,*range(22,32)))
# Recorded offsets, corrected with playtest confirmations. R9 E2 stays zero.
OFFSETS = {(5,2):(48,47), (9,1):(-48,0), (30,1):(-32,0), 
           (43,1):(0,-128), (44,1):(-32,0), (66,3):(-32,0),
           (69,2):(64,48), (75,1):(0,-112), (79,1):(-80,48)}
# These gates/stubs may be left after approaching from the room's usable side.
# They retain their reciprocal partner, but cannot be a first way into the room.
INSIDE_FIRST = frozenset(((3,1),(3,2),(11,4),(12,4),(12,6),(20,1),
    (35,3),(41,2),(48,2),(48,4),(53,1),(61,2),(74,1),(77,2),(78,2)))
# These arrivals cannot reach the room interior: the two downward openings
# fall back out, and R52 E3 is the receiving end of an internal one-way drop.
# Keep every exit open and paired; escape is proved through the wider graph.
NO_INTERIOR = frozenset(((26,2),(42,2),(52,3)))
# Playtest notes identify this one opening as physically unreachable, not a
# usable exit. It is left untouched in the room file.
DISABLED = frozenset(((6,1),(76,1)))
BOSSES = frozenset((5,9,29,30,43,44,63,65,67,69,79))
# Existing item-specific movement/timing requirements, without the old route
# into that room. Access to room subareas is checked separately below.
PICKUP_RULES = {0:'True',1:'True',2:'True',3:'wall',4:'True',5:'True',6:'True',
 7:'easy_platform',8:'True',12:'True',13:'True',14:'True',15:'True',16:'True',
 17:'run or heels',18:'run and (heels or wall)',19:'easy_platform',22:'True',
 23:'gears or wall',24:'True',25:'True',26:'True',27:'time4',28:'True',
 29:'wall or run',30:'time2 and (gears or wall)',31:'easy_platform',
 40:'wall or (run and gears)',41:'time2',42:'True',43:'True',44:'True',45:'True',
 46:'True',47:'True',48:'True',49:'wall',50:'easy_platform',51:'easy_platform',
 52:'wall or gears or run',53:'time1',54:'True',55:'(run or wall) and easy_long',
 56:'True',57:'True',58:'True',59:'True',60:'easy_short',61:'easy_platform',62:'True'}

@functools.lru_cache(maxsize=2)
def catalog():
    rooms, entries = build_catalog()
    ports = [dict(p,number='2B' if p.get('virtual') else p['number'])
             for p in entries if p['gamemode']==0 and not p['arrival_only']]
    ports.sort(key=lambda p:(p['room'],str(p['number'])))
    return rooms, {p['key']:p for p in ports}


@functools.lru_cache(maxsize=1)
def arrival_points():
    """The game's real landings with no return door, excluding the ending and
    the landing belonging to the physically unreachable R6 E1 opening.

    These are distinct endpoints, never aliases for an already paired door.
    Their three unmatched orientations balance the original physical exits.
    """
    return {p['key']:dict(p,number=f'Arrival {p["number"]}')
            for p in build_catalog()[1] if p['gamemode']==0 and p['arrival_only']
            and p['room'] not in (5,75,82)}


@functools.lru_cache(maxsize=1)
def destinations():
    return dict(catalog()[1],**arrival_points())

@functools.lru_cache(maxsize=256)
def predicate(formula, easy=True):
    return compile_rule(formula,0,1,easy)


def eligible(p):
    return not p.get('arrival_only') and (p['room'],p['number']) not in DISABLED


def door_event(r,n):
    return f'door:{r}:{n}'


def opened(r,n,events):
    return events is not None and door_event(r,n) in events


def entry_allowed(p, have, visits=None, events=None):
    r,n=p['room'],p['number']
    if (r,n) in DISABLED:return False
    if (r,n) in INSIDE_FIRST and not opened(r,n,events):return False
    # Guaranteed progression through the arena. Earlier fights can be retried.
    if r==9:return have('gears or wall')
    if (r,n) in ((19,2),(36,1)):return have('wall')
    if r==12 and n==3:return have('gears or wall')
    if r==3 and n=='2B':return visits is None or 13 in visits
    if r==72 and n==2:return events is None or 72 in events
    return True


def traverse(r, src, dst, have, visits, events):
    """Directed movement from an arrival to an outgoing door in the SAME room."""
    if (r,src) in DISABLED or (r,dst) in DISABLED:return False
    if (r,src) in NO_INTERIOR:return src==dst
    if r==9 and not have('gears or wall'):return False
    # Returning through the entrance remains valid unless explicitly excluded.
    if src==dst:
        if r==3 and dst=='2B':return 13 in visits
        if (r,dst) in ((71,1),(78,1),(84,2),(18,3)):return have('wall')
        if (r,dst)==(81,2):return have('wall or (run and gears)')
        if (r,dst)==(50,2):return have('wall or gears')
        return True
    if r==7:return have('time1')
    if r==0 and dst==3:return have('wall') and bool(visits & (set(range(12,25))|{85}))
    if r==1:
        if src==2:return 13 in visits
        if dst==2:return 13 in visits or have('time2')
    if r==3:
        if src in (1,2) and not opened(r,src,events):return False
        if src=='2B' and 13 not in visits:return False
        if dst==1:return opened(r,dst,events) or have('purple')
        if dst==2:return opened(r,dst,events) or have('red')
        if dst=='2B':return 13 in visits
    if r==11:
        if dst==1:return False
        if dst==4:return opened(r,dst,events) or have('green')
    if r==12:
        if src==2 and 24 not in visits:return False
        if src==3 and not have('gears or wall'):return False
        if dst==2:return 24 in visits
        if dst==3:return have('gears or wall')
        if dst==4:return opened(r,dst,events) or have('red')
        if dst==6:return opened(r,dst,events) or have('purple')
    if r==18 and dst==3:return have('wall')
    if r==20 and dst==1:return opened(r,dst,events) or have('yellow')
    if r==35 and dst==3:return opened(r,dst,events) or have('green')
    if r==36:return have('wall') and bool(visits & (set(range(72,80))|{83,84}))
    if r==39 and src in (3,'Arrival 1') and dst!=3:return have('wall or time1')
    if r==41 and dst==2:return opened(r,dst,events) or have('green')
    if r==45 and dst==2:return have('wall') or 'button45' in events
    if r==48:
        if src==4:return False
        if dst==2:return opened(r,dst,events) or have('yellow')
        if dst==4:return {47,48,50,52} <= events
    if r==50 and dst==2:return have('gears or wall')
    if r==52:
        if src in (1,3):return dst==3 and src==1
        return dst in (2,4) and have('time2')
    if r==53:
        if src==1:return False
        if src==3:return have('purple') or 'event5' in events
        if dst==3:return 'event5' in events
    if r==57 and dst==2:return have('gears')
    if r==61 and dst==2:return opened(r,dst,events) or have('red')
    if r==71 and dst==2:return have('wall')
    if r==72:
        if src==2:return 72 in events
        if dst==2:return have('purple') or 72 in events
    if r==74:return opened(74,1,events) or have('yellow')
    if r==77:
        if src==2:return opened(77,2,events)
        return dst==2 and have('time1 and purple')
    if r==78:
        if src==2:return have('wall and run')
        if dst==2:return 'event5' in events and (opened(r,dst,events) or have('red'))
        return have('wall')
    if r==81 and dst==2:return have('wall or (run and gears)')
    if r==84 and dst==2:return have('wall')
    return True


def interior(p, have, visits, events):
    r,n=p['room'],p['number']
    if (r,n) in DISABLED or (r,n) in NO_INTERIOR:return False
    if (r,n) in INSIDE_FIRST and not opened(r,n,events):return False
    if r==48 and n==4:return False
    if r==72 and n==2:return 72 in events
    if r==3 and n=='2B':return 13 in visits
    if r==12 and n==2:return 24 in visits
    if r==53 and n==1:return False
    if r==53 and n==3:return have('purple') or 'event5' in events
    return True


def pickup_allowed(room, original, have, easy, events, reward=None, *, side=None):
    if room==29 and side==1:return have('heels and wall')
    if room == 42:return have('wall')
    if room == 37:
        return have('time6') or (reward in range(22,32) and have('time3'))
    if room == 76:
        return not easy or have('gears and wall and run and time1')
    if room == 85:
        return 'button45' in events
    return have(PICKUP_RULES[original])


def explore(layout, items=(), easy=True, safe_items=True, placements=None):
    """Fixed point over reachable arrivals, opened gates, boss and event states.

    Events are monotone and can be revisited through the graph. Pickup access
    is limited to nodes from which room0 can be reached again, so a progression
    grant cannot be assumed from a one-way trap with no established escape.
    """
    rooms,physical=catalog();ports=destinations();state=Inventory(0,items)
    have=functools.lru_cache(None)(lambda f:predicate(f,easy)(state))
    nodes={'start'};visits={0};events=set();edges=collections.defaultdict(set)
    byroom=collections.defaultdict(list)
    for p in physical.values():byroom[p['room']].append(p)
    goal = False
    while True:
        before = (len(visits), len(events))
        pending = collections.deque(sorted(nodes))
        while pending:
            key = pending.popleft()
            p=ports[key] if key!='start' else dict(room=0,number=2)
            r,src=p['room'],p['number']
            inside=interior(p,have,visits,events)
            if r == 52 and src in (1,3):events.add(52)
            if inside:
                visits.add(r)
                if r==45 and 41 in visits:events.add('button45')
                if r in BOSSES:events.add('boss'+str(r))
                if r in (47,48,50) or r==52 and src==1:events.add(r)
                if r==52 and src==1 and 24 in visits and 'boss5' in events:events.add('event52')
                if r==5 and 'event52' in events:events.add('event5')
                if r==72 and src==1 and have('purple'):events.add(72)
            for q in byroom[r]:
                if not traverse(r,src,q['number'],have,visits,events):continue
                target=layout['connections'].get(q['key'])
                if target is None:continue
                # Opening a blocked doorway is earned from this room's usable
                # side. It never changes the partner or creates a new entrance.
                if (r,q['number']) in INSIDE_FIRST:
                    events.add(door_event(r,q['number']))
                if target=='goal':
                    edges[key].add('goal');goal=True
                    continue
                dest=ports[target]
                if not entry_allowed(dest,have,visits,events):continue
                edges[key].add(target)
                if target not in nodes:
                    nodes.add(target);pending.append(target)
        if before == (len(visits), len(events)):
            break
    # Reverse reachability to the actual initial position, including arrivals
    # in room0 that can walk to it. This is an escape proof, not just room IDs.
    reverse=collections.defaultdict(set)
    for a,bs in edges.items():
        for b in bs:reverse[b].add(a)
    safe={'start'}
    safe.update(k for k in nodes if k!='start' and ports[k]['room']==0 and interior(ports[k],have,visits,events))
    todo=list(safe)
    while todo:
        for a in reverse[todo.pop()]:
            if a not in safe:safe.add(a);todo.append(a)
    accessible = collections.defaultdict(set)
    for key in safe if safe_items else nodes:
        p = ports[key] if key != 'start' else dict(room=0, number=2)
        if interior(p, have, visits, events):
            accessible[p['room']].add(p['number'])
    locations=set()
    for row in BUNNY_ROWS:
        r=int(row['room_id']);iid=row['item_index']
        sides = accessible[r]
        if not any(pickup_allowed(r,iid,have,easy,events,(placements or {}).get(row['location_id']),side=side) for side in sides):continue
        if r==52 and 1 not in sides:continue
        if r==39 and not sides & {3,'Arrival 1'} and not have('time1'):continue
        locations.add(row['location_id'])
    return dict(nodes=nodes,rooms=visits,events=events,locations=locations,safe=safe,
                unsafe=nodes-safe,goal=goal,edges=edges)


def valid_connections(layout):
    """Fixed physical pairs, plus unique real landings with no return door."""
    if layout.get('version')!=VERSION:return False
    ports=catalog()[1];connections=layout.get('connections',{})
    expected={k for k,p in ports.items() if eligible(p)}
    goals=[k for k in expected if connections.get(k)=='goal']
    if len(goals)!=1:return False
    goal=goals[0]
    expected.remove(goal)
    if set(connections)!=expected|{goal} or connections.get(goal)!='goal':return False
    targets=[connections[k] for k in expected]
    if len(targets)!=len(set(targets)):return False
    allports=destinations();arrivals=arrival_points()
    if not set(arrivals)<=set(targets):return False
    for source in expected:
        target=connections[source]
        if target not in expected and target not in arrivals:return False
        if ports[source]['room']==allports[target]['room']:return False
        if target in expected and connections.get(target)!=source:return False
        if allports[target]['direction']!=OPPOSITE[ports[source]['direction']]:return False
    return True


def reversible_orb_branches(layout):
    """Each socket cuts off a retraceable branch, counting drops as connections too."""
    from entrance_audit import SOCKET
    ports=destinations()
    links=layout['connections']
    neighbors=collections.defaultdict(list)
    gates=[]
    for src,dst in links.items():
        if dst=='goal':continue
        a,b=ports[src],ports[dst]
        color=SOCKET.get((a['room'],a['number']))
        if color is not None:
            gates.append((src,dst,color))
        if links.get(dst)==src and dst<src:continue
        edge=frozenset((src,dst))
        paired=links.get(dst)==src
        neighbors[a['room']].append((b['room'],edge,paired))
        neighbors[b['room']].append((a['room'],edge,paired))
    if len(gates)!=len(SOCKET):return False
    for src,dst,color in gates:
        if links.get(dst)!=src:return False
        boundary=frozenset((src,dst))
        # Starting behind the door, even a drop entering the branch from
        # outside would form an alternate approach to the back of the gate.
        todo=[ports[dst]['room']]
        seen=set(todo)
        while todo:
            room=todo.pop()
            if room in (0,ports[src]['room']):return False
            for other,edge,paired in neighbors[room]:
                if edge==boundary:continue
                if not paired:return False
                if any(SOCKET.get((ports[k]['room'],ports[k]['number']))==color for k in edge):
                    return False
                if other not in seen:
                    seen.add(other);todo.append(other)
    return True


@functools.lru_cache(maxsize=64)
def _escape_audit(connections, placements, easy, audit_commitments=True):
    """Check alternate pickup orders, not only collect-everything spheres.

    Time grants are interchangeable for traversal, so track their count rather
    than all subsets of their numbered identities. Four is the highest time
    requirement anywhere in the reviewed entrance/pickup rules. Other filler
    does not affect movement. At most 256 * 5 ability states need exploration.
    """
    from entrance_audit import Map
    layout={'connections':dict(connections)};placed=dict(placements)
    world = Map(layout, placed, easy)
    proved = {}
    abilities=frozenset(ALIASES[0].values());times=frozenset(range(22,32))
    todo=collections.deque([(frozenset(),0)]);seen={(frozenset(),0)}
    while todo:
        owned,count=todo.popleft();items=set(owned)|set(range(22,22+count))
        result=world.rescue(explore(layout,items,easy,placements=world.placements), items, fail_fast=True)
        if result['unsafe']:
            result['inventory']=items
            return result,len(seen),len(proved)
        failure = world.commitment_failure(items, result, proved) if audit_commitments else None
        if failure:
            result['inventory'] = items
            result['unsafe'] = {failure['arrival']}
            result['commitment'] = failure
            return result, len(seen), len(proved)
        available={placed[lid] for lid in result['locations']}
        choices=[(owned|{iid},count) for iid in sorted(available&abilities-owned)]
        if count<min(6,len(available&times)):choices.append((owned,count+1))
        for child in choices:
            if child not in seen:seen.add(child);todo.append(child)
    return None,len(seen),len(proved)


def ending_without_room(layout, placements, easy, forbidden, omitted_item=None, *, target_room=None):
    """Optimistic reachability: a bypass must be impossible even when pickups
    are credited before the trip home and opened sockets remain available."""
    ports = destinations()
    cut = {src: dst for src,dst in layout['connections'].items()
           if ports[src]['room'] != forbidden and
           (dst == 'goal' or ports[dst]['room'] != forbidden)}
    items = set()
    while True:
        reach = explore({'connections':cut}, items, easy, safe_items=False, placements=placements)
        if (reach['goal'] if target_room is None else target_room in reach['rooms']):
            return True
        grants = {placements[lid] for lid in reach['locations']} - {omitted_item}
        if grants <= items:
            return False
        items.update(grants)


def _progression_candidate(layout, placements, easy=True):
    if not valid_connections(layout) or not reversible_orb_branches(layout):return False,[],None
    if set(placements)!={r['location_id'] for r in BUNNY_ROWS} or set(placements.values())!={r['item_index'] for r in BUNNY_ROWS}:
        return False,[],None
    from entrance_audit import Map
    world = Map(layout, placements, easy)
    items=set();checked=set();spheres=[]
    while True:
        result=world.rescue(explore(layout,items,easy,placements=world.placements), items, fail_fast=True)
        # Every currently usable branch needs an escape with THIS inventory.
        # A future ability beyond the drop cannot justify entering it now.
        if result['unsafe']:
            result['inventory']=set(items)
            return False,spheres,result
        newly=sorted(result['locations']-checked)
        if not newly:break
        spheres.append(newly);checked.update(newly);items.update(placements[lid] for lid in newly)
    valid=result['goal']
    full = layout['mode']=='Full Completion'
    if full:valid=valid and result['rooms']==set(range(82))|{83,84,85} and len(checked)==50
    if valid and full:
        for room in sorted(BOSSES):
            if ending_without_room(layout,placements,easy,room):
                return False,spheres,result
            if easy and room!=79 and ending_without_room(layout,placements,easy,room,target_room=79):
                return False,spheres,result
        for r,n in ((48,4),(78,2)):
            cut={k:v for k,v in layout['connections'].items()
                 if (destinations()[k]['room'],destinations()[k]['number'])!=(r,n)}
            if ending_without_room({'connections':cut},placements,easy,-1):
                return False,spheres,result
    return valid,spheres,result


def validate(layout, placements, easy=True):
    from entrance_audit import ALL_ROOMS, Map
    valid,spheres,result=_progression_candidate(layout,placements,easy)
    if not valid:return False,spheres,result
    world=Map(layout,placements,easy)
    rooms,checks,goal=world.progression()
    if not goal:return False,spheres,result
    if layout['mode']=='Full Completion' and (rooms!=ALL_ROOMS or len(checks)!=len(BUNNY_ROWS) or set(layout['connections'])-world.crossed):return False,spheres,result
    unsafe,states,proofs=_escape_audit(tuple(sorted(layout['connections'].items())),
                                     tuple(sorted(placements.items())),easy)
    if unsafe is not None:return False,spheres,unsafe
    result.update(rooms=rooms,locations=checks)
    result.update(escape_states=states,ending_requires_orbs=[],
                  one_way_witnesses=proofs)
    return True,spheres,result


def generate(seed, mode, easy=True, vanilla_items=False):
    if mode not in MODES[1:]:
        raise ValueError('Unknown Bunny map mode')
    from full_completion import generate_layout
    return generate_layout(seed, mode, easy, vanilla_items)


@functools.lru_cache(maxsize=174)
def _room_tiles(room_id):
    raw=crypt_room((Path(__file__).parent/'assets'/'maps'/f'map{room_id:03}.dat').read_bytes(),room_id)
    width,height=struct.unpack_from('<2I',raw,4)
    return struct.unpack_from(f'<{width*height}I',raw,128)


def route_landing(entry):
    room=catalog()[0][0,entry['room']]
    key=entry['room'],entry['number']
    if key in OFFSETS:
        return landing(room,entry,*OFFSETS[key])
    if key==(9,2):  # Reviewed zero offset.
        return landing(room,entry)
    return default_landing(room,entry)


def default_landing(room,entry):
    if entry['direction'] not in ('Left','Right'):
        return landing(room,entry)
    x,y=entry['arrival']
    width,height=room['width'],room['height']
    tiles=_room_tiles(room['file_number'])
    def floor_at(center):
        columns=[foot//32 for foot in (center-8,center,center+8)]
        if min(columns)<0 or max(columns)>=width:return None
        for row in range(y//32,height):
            if any(tiles[row*width+c]&0x08000000 for c in columns):
                return row*32
        return None
    floor=floor_at(x)
    # If the inset is over a shaft, use the lip directly below the doorway
    # when possible. Keep the actor's center inside the destination room.
    if entry.get('tiles'):
        lip=(max(row for _,row in entry['tiles'])+1)*32
        if floor is None or floor>lip+32:
            sign=1 if entry['direction']=='Right' else -1
            for inset in range(1,33):
                candidate=x+sign*inset
                if floor_at(candidate)==lip:
                    return landing(room,entry,candidate-x,lip-1-y)
    if floor is None or floor<=y:
        raise ValueError(f"No clear standing position at {entry['key']}")
    return landing(room,entry,0,floor-1-y)


def route_rows(layout, with_keys=False):
    """Native immutable table: source room/direction/transverse range + landing."""
    if not valid_connections(layout):raise ValueError('This map has missing or mismatched return connections. Generate a new paired map.')
    rooms,physical=catalog();ports=destinations();rows=[];groups=collections.defaultdict(list)
    for p in physical.values():groups[p['room'],p['direction']].append(p)
    for (r,direction),group in sorted(groups.items()):
        axis=1 if direction in ('Left','Right') else 0
        group.sort(key=lambda p:p['arrival'][axis])
        for i,p in enumerate(group):
            target=layout['connections'].get(p['key'])
            if (r,p['number'])==(76,1):
                canonical=next(q['key'] for q in group if q['number']==2)
                target=layout['connections'][canonical]
            if target is None:continue
            low=-100000 if not i else (group[i-1]['arrival'][axis]+p['arrival'][axis])//2
            high=100000 if i==len(group)-1 else (p['arrival'][axis]+group[i+1]['arrival'][axis])//2
            if target=='goal':
                dest=dict(gamemode=0,room=82,direction='Left',arrival=[80,384]);xy=landing(rooms[0,82],dest)
            else:
                dest=ports[target];xy=route_landing(dest)
            # Native facing and momentum carry through; retain tested insets.
            code={'Right':9,'Down':10,'Left':11,'Up':12}[direction]
            row=[r,code,low,high,xy['room'],xy['code'],xy['world_x'],xy['world_y']]
            rows.append((p['key'],target,row) if with_keys else row)
    return rows

"""Chelsea's physical openings, paired layouts, and item-aware route validation."""
from collections import defaultdict, deque
from functools import lru_cache
import random
from itertools import count, islice
from bmd_logic import MAX_GENERATION_ATTEMPTS
from bmd_logic.data import ITEMS
from boss_pacing import nearby_order, required_bridges, strip_arenas, insert_arenas, opening_alternatives, SAVE_ROOMS
from entrance_catalog import build_catalog, landing
from entrance_world import OFFSETS, default_landing
from chelsea_logic import VERTICAL_X_OFFSETS, Gear, gate, pickup, room26_save_escape, traverse, triggers

ROWS=[r for r in ITEMS if r['gamemode']==1 and r['category']=='item']
CHECKS=defaultdict(list)
for record in ROWS:CHECKS[int(record['room_id'])].append(record['item_index'])
BOSSES=(5,9,29,30,43,44,56,63,65,67,69)
ALIASES={(6,1):2,(14,2):1,(76,1):2}
DROP_LANDINGS = {(39, 4), (41, 4)}
ARRIVALS={39:4,41:4,43:3,75:1,82:1}
@lru_cache(None)
def catalog():
    rooms,entries=build_catalog()
    ports={}
    for p in entries:
        if p['gamemode']!=1:continue
        r,n=p['room'],p['number']
        if p['arrival_only']:
            if r not in ARRIVALS:continue
            n=ARRIVALS[r]
            # A merged opening departs through its tile and uses the other landing.
            ports[r,n]=dict(ports.get((r,n),p),arrival=p['arrival'],number=n)
        elif (r,n) not in ALIASES:ports[r,n]=p
    return rooms,ports

def name(p):return f'{p[0]}.{p[1]}'
def unpack(key):return tuple(map(int,key.split('.')))

def route_landing(dst):
    b=dst['room'],dst['number']
    room_data=catalog()[0][1,b[0]]
    if dst['direction'] in ('Right','Left'):
        overrides={(5,2):(48,0),(30,1):(0,0),(30,2):(64,0),(42,1):(0,0),(72,2):(0,32),
                   (11,1):(0,47),(9,2):(0,0)}
        if b in overrides:return landing(room_data,dst,*overrides[b])
        if b in OFFSETS:return landing(room_data,dst,*OFFSETS[b])
        return default_landing(room_data,dst)
    dx=VERTICAL_X_OFFSETS.get(b,0)
    dy=-32 if dst['direction']=='Down' and b!=(26,2) else 0
    return landing(room_data,dst,dx,dy)


def route_rows(layout,with_keys=False):
    rooms,ports=catalog()
    rows=[]
    for (gm,r),room in sorted(rooms.items()):
        if gm!=1:continue
        for p in room['exits']:
            a=(r,ALIASES.get((r,p['number']),p['number']))
            b=unpack(layout['connections'][name(a)])
            dst=ports[b];direction=p['direction'];axis=int(direction in ('Left','Right'))
            peers=sorted((q for q in room['exits'] if q['direction']==direction),key=lambda q:q['arrival'][axis])
            i=peers.index(p);v=p['arrival'][axis]
            lo=(v+peers[i-1]['arrival'][axis])//2 if i else -100000
            hi=(v+peers[i+1]['arrival'][axis])//2 if i+1<len(peers) else 100000
            target=route_landing(dst)
            row=[r,{'Right':9,'Down':10,'Left':11,'Up':12}[direction],lo,hi,b[0],target['code'],target['world_x'],target['world_y']]
            rows.append((name(a),name(b),row) if with_keys else row)
    return rows

def join(edges,a,b):
    edges[a]=b;edges[b]=a

def topology(rng,full,easy):
    rooms,ports=catalog()
    edges={}
    for a,p in ports.items():
        if a in edges or a[0]==82:continue
        if p['counterparts']:
            q=next(q for q in rooms[1,p['destination']]['exits'] if q['key']==p['counterparts'][0])
            b=(q['room'],ALIASES.get((q['room'],q['number']),q['number']))
            join(edges,a,b)
    join(edges,(79,1),(82,1))
    join(edges,(27,2),(41,4))
    join(edges,(42,2),(39,4))
    reserved=set()
    if full:
        for r in BOSSES:
            if r == 43:continue  # This arena also connects to the vertical map.
            left,right=(r,2),(r,1)
            a,b=edges.pop(left),edges.pop(right)
            join(edges,a,b)
        reserved.update(((78,2),(79,2),(79,1),(82,1),(43,3),(14,1)))
    horizontal=[p for p in edges if p not in reserved and ports[p]['direction']=='Right']
    vertical=[p for p in edges if p not in reserved and ports[p]['direction']=='Up']
    # Shuffle partners while retaining connectivity of the reciprocal graph.
    def path(start,end,omit=None):
        adj=defaultdict(list)
        for a,b in edges.items():
            if a not in DROP_LANDINGS and a!=omit and b!=omit:adj[a[0]].append((a,b))
        seen={start:None};q=deque([start])
        while q:
            r=q.popleft()
            for a,b in adj[r]:
                if b[0] in seen:continue
                seen[b[0]]=(a,b);q.append(b[0])
        if end is None:return len(seen)
        route=[]
        while end!=start:
            if end not in seen:return []
            a,b=seen[end];route.append((a,b));end=a[0]
        return route[::-1]
    if full and easy:
        for landing in DROP_LANDINGS:del edges[landing]
        return build_easy_backbone(edges,ports,rng)
    size=path(0,None) if full else None
    for group in (horizontal,vertical):
        for _ in range(len(group)*3):
            a,c=rng.sample(group,2);b,d=edges[a],edges[c]
            if a[0]==d[0] or b[0]==c[0]:continue
            join(edges,a,d);join(edges,c,b)
            if full and path(0,None)<size:join(edges,a,b);join(edges,c,d)
    for landing_port in DROP_LANDINGS:
        del edges[landing_port]
    return edges


def build_easy_backbone(edges,ports,rng):
    # Begin with native room geometry. Shuffle small batches of doorway pairs
    # while preserving directed traversal and the two drop recovery routes.
    from drop_safety import safe_drops
    protected = {(43,3),(14,1),(78,2),(79,2),(79,1),(82,1)}
    groups = [[p for p,q in edges.items() if p not in protected and q not in protected
               and edges.get(q)==p and ports[p]['direction']==direction]
              for direction in ('Right','Up')]
    byroom = defaultdict(list)
    for p in edges:byroom[p[0]].append(p)
    native = {i:i for checks in CHECKS.values() for i in checks}
    gear = Gear(frozenset(native),True)
    events = {13,41,45,47,48,50,52,72}
    target_count = 87-len(BOSSES)+1
    for _ in range(rng.randint(5,12)):
        trial = edges.copy()
        for _ in range(rng.randint(2,6)):
            a,c = rng.sample(rng.choices(groups,weights=(4,1))[0],2)
            b,d = trial[a],trial[c]
            if a[0]!=d[0] and c[0]!=b[0]:
                join(trial,a,d)
                join(trial,c,b)
        reach = explore(trial,(0,0),gear,events,byroom)
        if len({r for r,n in reach})==target_count and safe_drops(trial,byroom,native,True):
            edges = trial
    opening = vary_opening(edges,ports,rng)
    return place_fixed_arena(vary_right_hallway(opening,ports,rng),ports,rng)


def vary_right_hallway(edges,ports,rng):
    # Exchange both horizontal connections of the first hallway with another
    # room. A hub keeps its additional exits, including its side branches.
    initial = edges[0,1]
    room = initial[0]
    if rng.randrange(4)==0 or room in BOSSES or room==79:return edges
    rights = [p for p in edges if p[0]==room and ports[p]['direction']=='Right']
    if not rights:return edges
    far = rng.choice(rights)
    if edges.get(edges[far])!=far:return edges
    byroom = defaultdict(list)
    for p in edges:byroom[p[0]].append(p)
    candidates = [r for r in byroom if r not in (*BOSSES,0,room,78,79,82)
                  and any(ports[p]['direction']=='Right' for p in byroom[r])]
    rng.shuffle(candidates)
    for r in candidates:
        left = [p for p in byroom[r] if ports[p]['direction']=='Left' and edges.get(edges[p])==p]
        right = [p for p in byroom[r] if ports[p]['direction']=='Right' and edges.get(edges[p])==p]
        if not left or not right:continue
        a,b = rng.choice(left),rng.choice(right)
        rename = {a:initial,initial:a,b:far,far:b}
        trial = {rename.get(p,p):rename.get(q,q) for p,q in edges.items()}
        if any(p[0]==q[0] for p,q in trial.items()):continue
        if first_pickup_reachable(trial,byroom):
            return trial
    return edges


def first_pickup_reachable(edges,byroom):
    gear = Gear(frozenset(),True)
    reached = explore(edges,(0,0),gear,set(),byroom)
    return any(r!=0 and any(pickup(r,n,i,gear,set()) for i in CHECKS[r]) for r,n in reached)


def rotate_opening(edges, ports, rng):
    # Trade the roles of an upward approach and a rightward approach with
    # two turning hallways. Every new pair still faces opposite directions.
    by_room = defaultdict(dict)
    for p,q in edges.items():
        if edges.get(q)==p and p[0] not in (*BOSSES,0,78,79,82):
            by_room[p[0]].setdefault(ports[p]['direction'],[]).append(p)
    def bend(horizontal,vertical):
        candidates = [sides for sides in by_room.values() if horizontal in sides and vertical in sides]
        sides = rng.choice(candidates)
        return rng.choice(sides[horizontal]),rng.choice(sides[vertical])
    first, upward = bend('Left','Up')
    onward, bottom = bend('Right','Down')
    forward = (0,1)
    initial = edges[forward][0]
    if (initial,1) in edges and ports[initial,1]['direction']=='Right' and rng.randrange(2):
        forward = (initial,1)
    origin = (0,3)
    starts = [forward,origin,first,upward,onward,bottom]
    ends = [edges[a] for a in starts]
    if len(set(starts+ends))!=12 or any(edges.get(b)!=a for a,b in zip(starts,ends)):
        return None
    pairs = [(forward,first),(upward,ends[1]),(origin,bottom),
             (onward,ends[0]),(ends[2],ends[4]),(ends[3],ends[5])]
    if any(a[0]==b[0] for a,b in pairs):return None
    updated = edges.copy()
    for a,b in pairs:join(updated,a,b)
    return updated


def vary_opening(edges, ports, rng):
    # Exchange like-facing reciprocal openings. Evaluate the actual item
    # checks accessible from spawn before mana, including their arrival side.
    if rng.randrange(2):
        rotated = rotate_opening(edges,ports,rng)
        if rotated:return rotated
    right = (0,1)
    up = (0,3)
    options = [p for p,q in edges.items() if ports[p]['direction']=='Right'
               and edges.get(q)==p and p[0] not in (0,43,78,79,82)
               and q[0] not in (0,43,78,79,82)]
    options.append(right)
    rng.shuffle(options)
    # Permit an upper reward spur or a gate whose solution is elsewhere.
    down = rng.choice([p for p in edges if ports[p]['direction']=='Down' and edges.get(edges[p])==p and p!=(14,1)])
    if rng.randrange(4)==0 and edges.get(edges[up])==up and edges.get(edges[down])==down:
        old,source = edges[up],edges[down]
        if source!=up and old[0]!=source[0]:
            join(edges,up,down)
            join(edges,source,old)
    byroom = defaultdict(list)
    for p in edges:byroom[p[0]].append(p)
    for source in options:
        dest,old = edges[source],edges[right]
        if dest[0]==0 or source[0]==old[0] or edges.get(old)!=right:continue
        test = edges.copy()
        join(test,right,dest)
        join(test,source,old)
        if first_pickup_reachable(test,byroom):
            return test
    return edges


def place_fixed_arena(edges, ports, rng):
    # Room 14's pickup and Room 43's third opening travel together. Place
    # their horizontal hallway on a required approach before filling items.
    doors = {p:p for p in ports}
    bare = strip_arenas(edges,doors,[43])
    if bare is None or any(a[0]==b[0] for a,b in bare.items()):return None
    choices = [slot for slot in required_bridges(bare,ports,{78,79,82})
               if 82 not in (slot[0][0],slot[1][0])]
    if not choices:return None
    insert_arenas(bare,ports,doors,[rng.choice(choices)],[43])
    return bare

def arrival_gate_allows(destination, gear, events):
    # These landings put Chelsea on the threshold before the Grenade obstruction.
    return destination in ((3,2),(26,2)) or gate(*destination,gear,events)


def neighbors(edges,pos,g,events,byroom,pace_boss=True,physical=False):
    r,a=pos
    for port in byroom[r]:
        if not traverse(r,a,port[1],g,events,physical=physical):continue
        dest=edges[port]
        if physical:
            yield port,dest
            continue
        if not arrival_gate_allows(dest,g,events):continue
        if pace_boss and dest[0]==29 and g.easy and not g.health:continue
        if dest[0]==27 and not g.pin:continue
        if dest[0]==17 and not g.climb:continue
        yield port,dest

def explore(edges,start,g,events,byroom,pace_boss=True):
    prev={start:None};q=deque([start])
    while q:
        p=q.popleft()
        if p[0]==82:continue
        for door,d in neighbors(edges,p,g,events,byroom,pace_boss):
            if d in prev:continue
            prev[d]=(p,door);q.append(d)
    return prev

def walk(prev,target):
    steps=[]
    while prev[target]:
        p,door=prev[target];steps.append((door,target));target=p
    return steps[::-1]

def available_events(room, arrival, gear, events):
    unlocked=triggers(room,arrival,gear)
    if room==45 and 41 in events:
        unlocked.add(45)
    return unlocked-events


def frontier_rewards(edges,target,owned,events,collected,choices,remaining,byroom,easy):
    # When the frontier is small, look for a reward that opens
    # another actual pickup or switch from this entrance.
    accessible = {c[3] for c in choices if c[0]==1}
    useful = []
    candidates = [j for j in remaining if j in (0,1,2,4,6,7,64,65,66,67)]
    for group in (range(22,32),range(12,20),range(40,60)):
        sample = next((j for j in remaining if j in group),None)
        if sample is not None:candidates.append(sample)
    for reward in candidates:
        upgraded = Gear(frozenset(owned|{reward}),easy)
        reachable = explore(edges,target,upgraded,events,byroom)
        if any(available_events(r,n,upgraded,events) or
               any(k not in collected and k not in accessible and
                   pickup(r,n,k,upgraded,events) for k in CHECKS[r])
               for r,n in reachable):
            useful.append(reward)
    return useful


def solve(edges,rng,easy,full,vanilla,progress=False,hints=None,plan=None,*,prepare_finale=False,fixed_fill=None):
    byroom=defaultdict(list)
    for p in edges:
        if p[0]!=82:byroom[p[0]].append(p)
    pos=(0,0);owned=set();events=set();collected=set();steps=[];waves=[]
    placed={i:i for ids in CHECKS.values() for i in ids} if vanilla else {}
    if fixed_fill is not None:placed=fixed_fill.copy()
    if plan is not None:
        fixed_mapping,allowed,initial,pos,initial_events=plan
        placed=fixed_mapping.copy()
        owned=set(initial)
        events=set(initial_events)
        collected={i for i,reward in placed.items() if reward not in allowed or reward in owned}
    stages=[]
    remaining=[i for ids in CHECKS.values() for i in ids]
    all_checks=set(remaining)
    rng.shuffle(remaining)
    priority={0,1,2,4,6,7,64,65,66,67,22,23}
    starter=rng.choice((0,1)) if easy and not vanilla else None
    if starter is not None:
        if fixed_fill is not None:starter=placed[CHECKS[0][0]]
        start_check=CHECKS[0][0]
        placed[start_check]=starter
        remaining.remove(starter)
        owned.add(starter)
        collected.add(start_check)
        waves.append([start_check,starter])
        if hints is not None:hints.append(dict(room=0,item=starter,approach=[],side=0))
    segment=0
    while True:
        g=Gear(frozenset(owned),easy);prev=explore(edges,pos,g,events,byroom)
        stages.append((pos,g,frozenset(events),frozenset(collected)))
        choices=[];seen=set()
        for p in prev:
            r,n=p;new=available_events(r,n,g,events)
            if new:choices.append((0,p,new,None))
            for i in CHECKS[r]:
                can_collect=pickup(r,n,i,g,events)
                if i not in collected and i not in seen and can_collect:
                    choices.append((1,p,None,i));seen.add(i)
        goal=(82,1)
        # Easy can leave the missable Room 60 pickup until Pinwheel is owned.
        missing=all_checks-collected
        checks_complete=not missing or (easy and not g.pin and missing==set(CHECKS[60]))
        if goal in prev and (starter is None or g.ladder or g.grenade) and (not full or checks_complete) and (not prepare_finale or g.ready_for_dechronus):
            steps.extend(walk(prev,goal))
            if hints is not None:hints.append(dict(room=82,item=None,approach=[name(a) for a,b in steps[segment:]],side=1))
            break
        if not choices:
            if not progress:return None
            frontier={a for p in prev for a in byroom[p[0]] if traverse(p[0],p[1],a[1],g,events)}
            desired={i for i in remaining if i not in collected and (i in priority or (22<=i<32 and not g.ladder))}
            return len(collected),frontier,{r for r,ids in CHECKS.items() if desired.intersection(ids)}
        # BFS insertion order minimizes retracing between objectives. Prefer
        # progression over filler when placements are already fixed.
        def rank(c):
            kind,p,ev,i=c
            if kind==0:return (0,0)
            return (1 if not vanilla or i in priority else 2,0)
        selected=min(choices,key=rank)
        if starter is not None and not (g.ladder or g.grenade) and selected[0]==1:
            # Mix nearby pickups with ones just beyond an accessible hub.
            distance={p:len(walk(prev,p)) for kind,p,_,_ in choices if kind==1}
            nearby=[choice for choice in choices
                    if choice[0]==1 and distance[choice[1]]<=min(distance.values())+2]
            if fixed_fill is not None:
                mana = [choice for choice in choices if choice[0]==1 and 22<=placed[choice[3]]<32]
                if not mana:return None
                nearest = min(distance[choice[1]] for choice in mana)
                nearby = [choice for choice in mana if distance[choice[1]]<=nearest+2]
            selected=rng.choice(nearby)
        _,target,new,i=selected
        steps.extend(walk(prev,target));pos=target
        if new:events.update(new)
        else:
            if not vanilla and fixed_fill is None:
                options=[j for j in remaining if j in priority]
                if easy and not g.health:options.extend(j for j in remaining if 12<=j<20)
                if easy and 0 in options and 4 in options:options.remove(4)
                # Keep variation without exhausting all early accessible slots.
                pool=options if options and (len(choices)<4 or rng.random()<0.65) else remaining
                if starter is not None and not (g.ladder or g.grenade):pool=[j for j in remaining if 22<=j<32]
                if prepare_finale and goal in prev and not g.ready_for_dechronus:
                    if not g.grenade and 1 in remaining:
                        pool = [1]
                    elif not (starter is not None and not (g.ladder or g.grenade)):
                        stats = [j for j in remaining if 12 <= j < 20 or 22 <= j < 32 or 40 <= j < 60]
                        if not g.mana:
                            stats = [j for j in stats if 22 <= j < 32]
                        if stats:
                            pool = stats
                if full and easy and (g.ladder or g.grenade) and len(choices)<=4:
                    pool = frontier_rewards(edges,target,owned,events,collected,choices,remaining,byroom,easy) or pool
                j=rng.choice(pool);remaining.remove(j);placed[i]=j
            collected.add(i);owned.add(placed[i]);waves.append([i,placed[i]])
            if hints is not None:
                hints.append(dict(room=target[0],item=placed[i],side=target[1],approach=[name(a) for a,b in steps[segment:]]))
            segment=len(steps)
    if not vanilla and fixed_fill is None:
        for i in sorted(set(j for ids in CHECKS.values() for j in ids)-collected):placed[i]=remaining.pop()
    return placed,waves,steps,stages

def structural(edges,full,missing=()):
    adj=defaultdict(set)
    for a,b in edges.items():
        if a[0]!=82:adj[a[0]].add(b[0])
    def flood(block):
        seen={0};todo=[0]
        while todo:
            for v in adj[todo.pop()]:
                if v!=block and v not in seen:seen.add(v);todo.append(v)
        return seen
    if full and len(flood(None))!=87-len(missing):return False
    return not full or all(82 not in flood(r) for r in (78,79))

def branch_is_safe(edges, byroom, origin, gear, events, collected, placed, onward=None, bounded=False):
    """Check physical detours, including beyond the first movement item."""
    # A detour may rejoin the route at origin, or continue through a local
    # pickup or switch. Each such action must lead to a demonstrated escape.
    recovery_states = 0

    @lru_cache(None)
    def search(start, gear, events, collected, audit):
        nonlocal recovery_states
        recovery_states += 1
        # A candidate must prove recovery within the search budget.
        if bounded and recovery_states > 512:
            return False
        reached={start}
        reverse=defaultdict(set)
        pending=deque([start])
        safe=set()
        actions=[]
        while pending:
            pos=pending.popleft()
            room,arrival=pos
            if pos==origin or pos==onward or room==82 or origin==(0,0) and pos==(0,1):
                if not audit:return True
                safe.add(pos)
            if room==82:continue
            if room==26 and not room26_save_escape(gear):
                if audit:return False
                continue
            unlocks=available_events(room,arrival,gear,events)
            if unlocks:actions.append((pos,gear,events|unlocks,collected))
            for item in CHECKS[room]:
                if item in collected:continue
                after=Gear(gear.items|{placed[item]},gear.easy)
                if not pickup(room,arrival,item,gear,events):continue
                if after!=gear:actions.append((pos,after,events,collected|{item}))
            for source,dest in neighbors(edges,pos,gear,events,byroom,physical=True):
                uncertain=(room==32 and source[1]==1 and arrival!=1 and not (gear.pin and gear.wrath))
                if uncertain and not audit:continue
                if not uncertain:reverse[dest].add(pos)
                if dest not in reached:
                    reached.add(dest)
                    pending.append(dest)

        def mark(pos):
            pending.append(pos)
            safe.add(pos)
            while pending:
                for predecessor in reverse[pending.popleft()]-safe:
                    safe.add(predecessor)
                    pending.append(predecessor)

        for pos in tuple(safe):mark(pos)
        if audit and reached<=safe:return True
        if bounded and audit:
            # Even assuming every local unlock succeeds, a sink with no
            # return, ending, or action cannot be rescued by searching.
            proven=safe.copy()
            for pos, *_ in actions:mark(pos)
            if reached-safe:return False
            safe=proven
        for pos,after,updated,picked in actions:
            if audit and pos in safe:continue
            if search(pos,after,updated,picked,False):
                if not audit:return True
                mark(pos)
                if reached<=safe:return True
        return audit and reached<=safe

    return search(origin,gear,events,collected,True)


def pace_easy_chelsea_bosses(edges, byroom, stages, rng, full=False):
    # Room 43 has a third, vertical opening and cannot exchange hallway slots.
    arenas = [room for room in BOSSES if room != 43 and (not full or room != 5)]
    first_seen = {}
    for stage, (pos, gear, events, _) in enumerate(stages):
        # Rank the slot without the old occupant's Easy combat-entry check.
        prev = explore(edges, pos, gear, events, byroom, pace_boss=False)
        for arrival in prev:
            room = arrival[0]
            if room in arenas and room not in first_seen:
                first_seen[room] = (stage, len(walk(prev, arrival)))
    slots = sorted(arenas, key=lambda room: first_seen.get(room, (float('inf'), 0)))
    order = nearby_order([5,*arenas],rng)[1:] if full else nearby_order(arenas,rng)
    rename = { (old, side): (new, side)
               for old, new in zip(slots, order) for side in (1, 2)}
    return {rename.get(src, src): rename.get(dst, dst) for src, dst in edges.items()}


def attainable(edges, placed, easy, *, pace_boss=True):
    """Optimistic reach with the actual pickups, for testing mandatory cuts."""
    ports = defaultdict(list)
    for p in edges:ports[p[0]].append(p)
    items, events = set(), set()
    while True:
        gear = Gear(frozenset(items),easy)
        reached = explore(edges,(0,0),gear,events,ports,pace_boss=pace_boss)
        grants = {placed[i] for r,n in reached for i in CHECKS[r]
                  if pickup(r,n,i,gear,events)}
        flags = set().union(*(available_events(r,n,gear,events) for r,n in reached))
        if grants <= items and not flags:return {r for r,n in reached}
        items.update(grants)
        events.update(flags)


def without_room(edges, room):
    return {a:b for a,b in edges.items() if room not in (a[0],b[0])}


def populate_chelsea(edges, placed, rng, easy):
    ports = catalog()[1]
    rooms = [r for r in BOSSES if r != 43]
    targets = {43,78,79,82}
    targets.update(r for r, checks in CHECKS.items() if any(
        placed[i] in (0,1,2,4,6,7,64,65,66,67) or 22<=placed[i]<32 for i in checks))
    slots = required_bridges(edges,ports,targets)
    options = []
    for slot in slots:
        a,b,_,lost = slot
        if 82 in (a[0],b[0]):continue
        if 82 not in lost:
            cut = edges.copy()
            del cut[a],cut[b]
            if 82 in attainable(cut,placed,easy):continue
        options.append(slot)
    if not options:return None
    if easy:
        # Pick the opening before any fixed arena or later selected slot.
        early = [s for s in options if {43,79} <= s[3]]
        if not early:return None
        opener = rng.choice(early)
        options = [s for s in options if s == opener or
                   (s[0][0] in opener[3] or s[2]>opener[2])]
        order = nearby_order(rooms,rng)
    else:
        rng.shuffle(rooms)
        order = rooms
    weights = [1 + (a[0] in SAVE_ROOMS) for a,_,_,_ in options]
    picks = rng.choices(options,weights=weights,k=len(order)-int(easy))
    picks.sort(key=lambda s:s[2])
    if easy:picks.insert(0,opener)
    result = edges.copy()
    insert_arenas(result,ports,{p:p for p in ports},picks,order)
    return result


def random_candidates(rng, easy, vanilla):
    # Fixed-pickup layout variants offer accessible resources. Occasionally
    # try one with a freshly chosen ending, retaining reciprocal door pairs.
    from vanilla_layouts import variants
    ports = catalog()[1]
    while True:
        for _ in range(1000 if vanilla else 8000):
            yield topology(rng, False, easy)
        for edges in variants(rng, 'c', easy, ports, unpack):
            goal = (82, 1)
            old_exit = edges[goal]
            options = [src for src, dst in edges.items()
                       if ports[src]['direction'] == 'Right' and src != old_exit
                       and edges.get(dst) == src and dst[0] != old_exit[0]]
            if options:
                new_exit = rng.choice(options)
                join(edges, old_exit, edges[new_exit])
                join(edges, new_exit, goal)
                yield edges


def generate(seed,mode,easy,vanilla):
    full=mode=='Full Completion'
    if not full and mode!='Truly Random':raise ValueError('Unknown Chelsea map objective')
    rng=random.Random(f'Chelsea-1|{seed}|{mode}|{easy}|{vanilla}')
    from vanilla_layouts import variant_batches, variants
    fixed = vanilla and full
    if fixed:
        maps = variant_batches(rng, 'c', easy, catalog()[1], unpack)
    elif full and easy:
        maps = (topology(rng,True,True) for _ in count())
    elif full:
        # Periodically try a validated layout with freshly shuffled rewards.
        # This keeps difficult physical pairings from exhausting the budget.
        def layouts():
            while True:
                for _ in range(250):
                    yield topology(rng,full,easy)
                yield from variants(rng,'c',easy,catalog()[1],unpack)
        maps = layouts()
    elif easy or vanilla:
        maps = random_candidates(rng, easy, vanilla)
    else:
        maps = (topology(rng,full,easy) for _ in count())
    for attempt,edges in enumerate(islice(maps, MAX_GENERATION_ATTEMPTS), 1):
        if not edges:continue
        mobile = [r for r in BOSSES if r != 43]
        if full and (5,1) in edges:
            ports = catalog()[1]
            edges = strip_arenas(edges,{p:p for p in ports},mobile)
            if edges is None:continue
        if not structural(edges,full,mobile if full else ()):continue
        byroom=defaultdict(list)
        for port in edges:byroom[port[0]].append(port)
        if full:
            gear=Gear(frozenset(i for group in CHECKS.values() for i in group),easy)
            events=set()
            while True:
                reachable=explore(edges,(0,0),gear,events,byroom)
                unlocked=set().union(*(available_events(r,n,gear,events) for r,n in reachable))
                if unlocked<=events:break
                events.update(unlocked)
            if len({r for r,_ in reachable})!=87-len(mobile):continue
        original_edges = edges
        for _ in range(1 if vanilla else 4):
            edges = original_edges
            hints=[]
            result=solve(edges,rng,easy,full,vanilla,hints=hints, prepare_finale=not full and not easy)
            if not result:continue
            if full:
                plan = result[0]
                edges = populate_chelsea(edges,plan,rng,easy)
                if edges is None:continue
                if 82 in attainable(without_room(edges,43),plan,easy):continue
                byroom = defaultdict(list)
                for port in edges:byroom[port[0]].append(port)
                hints = []
                result = solve(edges,rng,easy,full,vanilla,hints=hints,fixed_fill=plan)
                if not result:continue
            if easy:
                edges = pace_easy_chelsea_bosses(edges, byroom, result[3], rng, full)
                if not full:
                    ports = catalog()[1]
                    other = set(BOSSES)|{79}
                    if other & attainable(without_room(edges,5),result[0],easy,pace_boss=False):
                        edges = next((alt for alt in opening_alternatives(edges,ports,{p:p for p in ports},rng)
                                      if not other & attainable(without_room(alt,5),result[0],easy,pace_boss=False)),None)
                        if edges is None:continue
                # Regenerate placements, hints and the witness against the final
                # connections. The set of room exits in byroom is unchanged.
                hints = []
                result = solve(edges, rng, easy, full, vanilla, hints=hints, prepare_finale=not full,
                               fixed_fill=result[0] if full else None)
                if not result:continue
            placed,waves,steps,stages=result
            if full and len(attainable(edges,placed,easy))!=87:continue
            if full and any(82 in attainable(without_room(edges,r),placed,easy) for r in BOSSES):continue
            if easy and (set(BOSSES)|{79}) & attainable(without_room(edges,5),placed,easy,pace_boss=False):continue
            opening=((0,0),Gear(frozenset(),easy),frozenset(),frozenset())
            if not branch_is_safe(edges,byroom,*opening,placed,bounded=True):continue
            from drop_safety import safe_drops
            if not safe_drops(edges,byroom,placed,easy):continue
            waypoints=[stage[0] for stage in stages[1:]]+[(82,1)]
            if all(branch_is_safe(edges,byroom,*stage,placed,onward=next_pos,bounded=True)
                   for stage,next_pos in zip(stages,waypoints)):
                break
        else:
            continue
        return dict(version=9,campaign=1,mode=mode,easy=easy,attempts=attempt,connections={name(a):name(b) for a,b in edges.items() if a[0]!=82},
                    prepare_finale=not full,hints=hints,witness=[[name(a),name(b)] for a,b in steps]),{r['location_id']:placed[r['item_index']] for r in ROWS},waves
    raise ValueError('Could not validate this Chelsea seed within the generation budget.')


def discovered_route(rows,known,current,target,arrival,bits,events,easy,target_door=None):
    if current is None:return None
    _,ports=catalog()
    links={unpack(a):unpack(b) for a,b,_ in rows}
    available=defaultdict(list)
    for a,b in links.items():
        if name(a) in known or (links.get(b)==a and name(b) in known):
            available[a[0]].append(a)
    owned=frozenset(i for i in range(68) if bits & (1<<i))
    g=Gear(owned,easy);origin=(current,-1)
    if arrival and unpack(arrival)[0]==current:origin=unpack(arrival)
    elif current==0:origin=(0,0)
    q=deque([origin]);prev={origin:None}
    while q:
        pos=q.popleft();r,n=pos
        def interior(k):
            sides=[n] if n!=-1 else [v for room,v in ports if room==r]
            return all(traverse(r,s,k,g,events) for s in sides)
        if r==target and (target_door is None or interior(unpack(target_door)[1])):
            return [(name(a),name(b)) for a,b in walk(prev,pos)]
        for a in available[r]:
            d=links[a]
            if d not in prev and interior(a[1]) and arrival_gate_allows(d,g,events) and (
                d[0]!=27 or g.pin) and (d[0]!=17 or g.climb):
                prev[d]=pos,a;q.append(d)
    return None

"""Construct seeded maps from physical ports. Socket excursions are trees."""
import random
from itertools import count, islice
from bmd_logic import MAX_GENERATION_ATTEMPTS
from collections import defaultdict, deque
from functools import lru_cache

import entrance_world as w
from entrance_audit import SOCKET
from boss_pacing import nearby_order, required_bridges, insert_arenas, strip_arenas, opening_alternatives, BUNNY_SAVE_ROOMS


@lru_cache(None)
def port_data():
    ports={k:p for k,p in w.destinations().items() if w.eligible(p) or p.get('arrival_only')}
    doors={(p['room'],p['number']):k for k,p in ports.items()}
    sides={d:[k for k,p in ports.items() if p['direction']==d] for d in w.OPPOSITE}
    return ports,doors,sides


def build_map(rng, full, easy, vanilla=False):
    ports,door,sides=port_data()
    links={}
    used=set()
    def pair(a,b):
        if a in used or b in used or ports[a]['direction']!=w.OPPOSITE[ports[b]['direction']]:
            raise ValueError(('bad pair',a,b))
        used.update((a,b))
        if not ports[a].get('arrival_only'):links[a]=b
        if not ports[b].get('arrival_only'):links[b]=a
    def join(a,b):pair(door[a],door[b])
    for a,b in [((1,2),(13,1)),((68,1),(28,1)),((28,2),(71,1)),
                ((71,2),(81,1)),((81,2),(57,1))]:
        join(a,b)

    # These are reviewed physical drop landings. Give their receiving regions
    # an independent way out; ordinary links are filled afresh below.
    for r,landing_room in ((26,62),(42,39)):
        dest=next(k for k,p in ports.items() if p['room']==landing_room and p.get('arrival_only'))
        pair(door[r,2],dest)
    join((19,2),(18,3))
    join((11,1),(53,1))
    if full:
        # Come at the wall-only 71/78 landings from an approach with footing.
        # The visit to the 72+ region can occur anywhere on the shuffled map.
        join((68,2),(78,1))
        join((78,3),(36,1))
        join((36,2),(12,3))
        join((0,3),(20,2))
        join((13,2),(3,'2B'))
    room_ports=defaultdict(list)
    for k,p in ports.items():room_ports[p['room']].append(k)
    leaves=defaultdict(list)
    for keys in room_ports.values():
        if len(keys)==1 and not ports[keys[0]].get('arrival_only'):
            leaves[ports[keys[0]]['direction']].append(keys[0])
    if full and vanilla:
        # These two movement pickups cannot be placed behind the arenas
        # that already require them. Randomize their approach rooms instead.
        for r,choices in ((6,((3,3),(3,4),(3,5),(11,2),(11,3),(45,3),(35,4))),
                          (22,((16,2),(55,2),(48,1),(48,3),(66,1),(66,2)))):
            item_door=room_ports[r][0]
            leaves[ports[item_door]['direction']].remove(item_door)
            pair(item_door,door[rng.choice(choices)])
    for group in leaves.values():rng.shuffle(group)
    def leaf(k):
        choices=leaves[w.OPPOSITE[ports[k]['direction']]]
        pair(k,choices.pop())
    def chain(k,rooms):
        for r in rooms:
            right=ports[k]['direction']=='Right'
            pair(k,door[r,2 if right else 1])
            k=door[r,1 if right else 2]
        return k
    sockets=list(SOCKET);rng.shuffle(sockets)
    # A two-door socket room can itself sit behind another color. Its only
    # onward door is its socket, so its child has to retrace the same route.
    nested=set()
    for inner,entry in [((61,2),(61,1)),((74,1),(74,2))]:
        if rng.random()<0.5:
            opts=[q for q in sockets if q not in nested and q not in ((61,2),(74,1),(78,2))
                  and SOCKET[q]!=SOCKET[inner] and
                  ports[door[q]]['direction']==w.OPPOSITE[ports[door[entry]]['direction']]]
            if opts:
                outer=rng.choice(opts);join(outer,entry);nested.add(outer)
    corridors=[2,4,25,34,38,54,56,59,83]
    if full:
        # Reserve the mobile arena ports until the ordinary map has been paired.
        # Keep the event, pickup and protected encounter rooms in the backbone.
        for room in w.BOSSES - {5, 9, 29, 79}:
            used.update((door[room,1], door[room,2]))
        leaf(chain(door[57,3],[5]))
        leaf(chain(door[57,2],[9,24]))
        leaf(chain(door[78,2],[29,79,50]))
        nested.add((78,2))
        goal=door[48,4]
    else:
        # Room 9 closes upon entry; both ends of its short spur are protected.
        leaf(door[57,3])
        leaf(chain(door[57,2],[9]))
        goal=None
    # Some branches hold additional rooms and pickups before their return
    # point. Drawing these corridors from the same pool as the hub network
    # lets any socket receive an ordinary reward room.
    rng.shuffle(corridors)
    available_sockets=[q for q in sockets if q not in nested]
    paths={q:[] for q in available_sockets}
    for _ in range(rng.randrange(min(5,len(corridors)-1))):
        paths[rng.choice(available_sockets)].append(corridors.pop())
    for q in available_sockets:
        leaf(chain(door[q],paths[q]))
    if full:
        # Form a seed-specific core loop that includes both ends of the
        # dangerous drops. The remaining free hub doors form random chords,
        # side branches and additional loops during ordinary pairing.
        join((62,1),(64,1))
        blocks=[((64,2),(62,2))]
        for r,n in ((0,2),(18,2),(26,3),(32,3),(39,2),(48,5)):
            right=next(k for k in (1,3) if door.get((r,k)) not in used)
            blocks.append(((r,n),(r,right)))
        for r in rng.sample(corridors,rng.randint(2,min(6,len(corridors)))):
            blocks.append(((r,2),(r,1)))
        rng.shuffle(blocks)
        for i,(_,outgoing) in enumerate(blocks):
            join(outgoing,blocks[(i+1)%len(blocks)][0])
    if goal is None:
        # The native ending receives a rightward crossing. Every remaining
        # compatible departure, including spawn, participates in this draw.
        goal=rng.choice([k for k in sides['Right'] if k not in used and not ports[k].get('arrival_only')])
    links[goal]='goal';used.add(goal)
    for direction in ('Right','Up'):
        left=[k for k in sides[direction] if k not in used]
        right=[k for k in sides[w.OPPOSITE[direction]] if k not in used]
        rng.shuffle(left);rng.shuffle(right)
        for i,a in enumerate(left):
            if ports[a]['room']==ports[right[i]]['room'] or (ports[a].get('arrival_only') and ports[right[i]].get('arrival_only')):
                choices=[j for j in range(i+1,len(right)) if ports[a]['room']!=ports[right[j]]['room']
                         and ports[left[j]]['room']!=ports[right[i]]['room']]
                if not choices:return None
                j=rng.choice(choices);right[i],right[j]=right[j],right[i]
            pair(a,right[i])
    return dict(version=w.VERSION,mode='Full Completion' if full else 'Truly Random',connections=links)


def item_table(rng, easy, vanilla):
    placed={r['location_id']:r['item_index'] for r in w.BUNNY_ROWS}
    if not vanilla:
        slots=[k for k in placed if not (easy and placed[k]==8)]
        items=[placed[k] for k in slots]
        rng.shuffle(items);placed.update(zip(slots,items))
    return placed


def pace_easy_bunny_bosses(layout, placements, spheres, rng):
    # Room 9 keeps its protected approach through Room 57. The remaining
    # arenas each have one left and one right exit, including goal departures.
    full = layout['mode'] == 'Full Completion'
    arenas = sorted(w.BOSSES - ({5,9,79} if full else {9}))
    ports, doors, _ = port_data()
    first_seen = {}
    inventory = set()
    for stage, pickups in enumerate([*spheres, ()]):
        reach = w.explore(layout, inventory, easy=True, placements=placements)
        queue = deque([('start', 0)])
        seen = {'start'}
        while queue:
            key, distance = queue.popleft()
            if key != 'start':
                room = ports[key]['room']
                if room in arenas:
                    first_seen.setdefault(room, (stage, distance))
            for dest in reach['edges'].get(key, ()):
                if dest != 'goal' and dest not in seen:
                    seen.add(dest)
                    queue.append((dest, distance + 1))
        inventory.update(placements[location] for location in pickups)
    slots = sorted(arenas, key=lambda room: first_seen.get(room, (float('inf'), 0)))
    order = nearby_order([5,*arenas],rng)[1:] if full else nearby_order(arenas,rng)
    rename = {doors[old, side]: doors[new, side]
              for old, new in zip(slots, order) for side in (1, 2)}
    links = {rename.get(src, src): rename.get(dst, dst)
             for src, dst in layout['connections'].items()}
    return dict(layout, connections=links)


def fill_boss_hallways(layout, rng, easy, fixed):
    ports, doors, _ = port_data()
    mobile = sorted(w.BOSSES - {5, 9, 29, 79})
    links = layout['connections']
    if fixed:
        links = strip_arenas(links, doors, mobile)
        if links is None:return None
    else:
        links = links.copy()
    # R5 carries the portal event. Move it to a seeded approach before testing
    # the item-aware backbone, keeping the event in its real room.
    links = strip_arenas(links, doors, [5])
    if links is None:return None
    if fixed and rng.randrange(5):
        # A saved backbone is only a proposal. Exchange the two horizontal
        # connections so it does not repeatedly start between the same rooms.
        corridor = rng.choice([2,4,25,34,38,54,56,59,83])
        rename = {doors[r,n]:doors[t,n] for r,t in ((0,corridor),(corridor,0)) for n in (1,2)}
        links = {rename.get(a,a):rename.get(b,b) for a,b in links.items()}
    first_hallway = None
    # A loop through both spawn doors often permits walking around the
    # opening encounter. Sometimes insert spawn on an existing reward spur
    # instead: one side leads to the reward, the other into the wider map.
    # Its native upward connection and its real unlock conditions stay intact.
    if rng.randrange(3)==0:
        left,right = doors[0,2],doors[0,1]
        a,b = links[left],links[right]
        counts = defaultdict(int)
        for p in ports.values():counts[p['room']]+=1
        spurs = [(host,leaf) for host,leaf in links.items()
                 if links.get(leaf)==host and counts[ports[leaf]['room']]==1
                 and ports[host]['direction'] in ('Left','Right')
                 and (ports[host]['room'],ports[host]['number']) not in SOCKET
                 and ports[host]['room'] not in (0,5,9,29,79)
                 and host not in (a,b)]
        if (spurs and links.get(a)==left and links.get(b)==right and
                ports[a]['room']!=ports[b]['room']):
            host,leaf = rng.choice(spurs)
            inward,outward = (left,right) if ports[leaf]['direction']=='Right' else (right,left)
            links.update({a:b,b:a,inward:leaf,leaf:inward,outward:host,host:outward})
            first_hallway = (outward,host,0,set())
    slots = required_bridges(links, ports, {9,24,47,48,50,52,79})
    if not slots:return None
    options = [slot for slot in slots if 9 in slot[3]] if easy else slots
    # An opening hallway may be part of a hub loop. R5 itself is a
    # required event even there, and the finished map must still prove that
    # no other boss can be reached first on Easy.
    options.extend((a,b,0,set()) for a,b in links.items() if ports[a]['room']==0
                   and ports[a]['direction'] in ('Left','Right') and links.get(b)==a
                   and not any(slot[0]==a for slot in options))
    if not options:return None
    opener = first_hallway or rng.choice(options)
    insert_arenas(links, ports, doors, [opener], [5])
    # R29 has a pickup. Assign its real position before proving item reach.
    # On Hard the late Chelsea arena can occupy any eligible approach too.
    for room in ([29] if easy else [29,79]):
        links = strip_arenas(links, doors, [room])
        if links is None:return None
        targets = {5,9,24,47,48,50,52}
        if room != 79:targets.add(79)
        candidates = required_bridges(links,ports,targets)
        if easy:candidates = [s for s in candidates if 5 not in s[3] and s[3] & {9,24,79}]
        if not candidates:return None
        insert_arenas(links,ports,doors,[rng.choice(candidates)],[room])
    return dict(layout, connections=links)


def populate_bunny(layout, placed, easy, rng):
    ports, doors, _ = port_data()
    links = layout['connections']
    from entrance_audit import Map
    before = before_bonbon(layout,placed) if easy else None
    if easy and before['rooms'] & w.BOSSES:return None
    # Round-trip pickups suffice to prove this provisional route. The final
    # map still receives the complete detour and alternate-inventory audits.
    if not Map(layout,placed,easy).progression(recover_detours=False)[2]:
        return None
    # Test side branches carrying actual progression alongside the mandatory
    # event routes. A bridge to filler alone cannot make a boss compulsory.
    required = {5,9,24,47,48,50,52,79}
    required.update(int(row['room_id']) for row in w.BUNNY_ROWS
                    if placed[row['location_id']] in w.PROGRESSION)
    slots = required_bridges(links, ports, required)
    candidates = []
    rng.shuffle(slots)
    for slot in slots:
        a,b,_,lost = slot
        if easy and (5 in lost or a in before['nodes'] or b in before['nodes']):continue
        if easy and lost & {9,24,79} or not easy and lost & {5,9,24,47,48,50,52,79}:
            candidates.append(slot)
            continue
        cut = dict(links)
        del cut[a],cut[b]
        if not w.ending_without_room({'connections':cut},placed,easy,-1,
                                     target_room=79 if easy else None):
            candidates.append(slot)
    if not candidates:return None
    rooms = sorted(w.BOSSES - {5,9,29,79})
    if easy:rooms = nearby_order([5,*rooms],rng)[1:]
    else:rng.shuffle(rooms)
    picks = rng.choices(candidates, weights=[1 + (ports[a]['room'] in BUNNY_SAVE_ROOMS)
                        for a,_,_,_ in candidates], k=len(rooms))
    picks.sort(key=lambda slot:slot[2])
    links = links.copy()
    insert_arenas(links, ports, doors, picks, rooms)
    return dict(layout,connections=links)


def before_bonbon(layout, placed):
    ports = w.destinations()
    links = {a:b for a,b in layout['connections'].items()
             if ports[a]['room'] != 5 and (b=='goal' or ports[b]['room'] != 5)}
    owned = set()
    while True:
        reach = w.explore({'connections':links},owned,True,safe_items=False,placements=placed)
        if reach['rooms'] & w.BOSSES:return reach
        grants = {placed[i] for i in reach['locations']}
        if grants <= owned:return reach
        owned.update(grants)


def generate_layout(seed,mode,easy,vanilla):
    rng=random.Random(f'BMD-1.5|{seed}|{mode}|{easy}|{vanilla}')
    full=mode=='Full Completion'
    from entrance_audit import Map
    allitems=w.PROGRESSION
    fixed = vanilla and full
    if fixed:
        from vanilla_layouts import variant_batches
        maps = (dict(version=w.VERSION, mode=mode, connections=links)
                for links in variant_batches(rng, 'b', easy, port_data()[0], str))
    elif full:
        from vanilla_layouts import variants
        def backbones():
            while True:
                for _ in range(80):yield build_map(rng,full,easy)
                for links in islice(variants(rng,'b',easy,port_data()[0],str),16):
                    yield dict(version=w.VERSION,mode=mode,connections=links)
        maps = backbones()
    else:
        maps = (build_map(rng,full,easy,vanilla) for _ in count())
    def switch_variants():
        for layout in maps:
            if layout and full and not easy and rng.getrandbits(1):
                # Each switch room has one door on each side. Validate its
                # actual movement requirements after exchanging their positions.
                _,doors,_=port_data()
                swap={doors[r,n]:doors[other,n] for r,other in ((47,50),(50,47)) for n in (1,2)}
                links={swap.get(a,a):swap.get(b,b) for a,b in layout['connections'].items()}
                yield dict(layout,connections=links)
                if not fixed:continue
            yield layout
    for attempt,layout in enumerate(islice(switch_variants(), MAX_GENERATION_ATTEMPTS)):
        if layout is None:continue
        if full:
            layout = fill_boss_hallways(layout,rng,easy,port_data()[1][30,1] in layout['connections'])
            if layout is None:continue
        if not full and not w.valid_connections(layout):continue
        reach=w.explore(layout,allitems,easy,safe_items=False)
        if not reach['goal'] or full and len(reach['rooms'])!=85-len(w.BOSSES-{5,9,29,79}):continue
        if full:
            test=Map(layout,{},easy)
            # Use a full inventory and earned switch flags as a cheap upper
            # bound before attempting item fill. The final proof starts empty.
            test.expedition(allitems,reach['rooms'],reach['events'],recover_detours=False)
            if set(layout['connections'])-test.crossed:continue
        backbone = layout
        for _ in range(1 if vanilla else 6):
            placed=item_table(rng,easy,vanilla)
            layout = populate_bunny(backbone,placed,easy,rng) if full else backbone
            if layout is None:continue
            check = w._progression_candidate if easy else w.validate
            ok,spheres,proof=check(layout,placed,easy)
            if ok and easy:
                paced = pace_easy_bunny_bosses(layout, placed, spheres, rng)
                if before_bonbon(paced,placed)['rooms'] & w.BOSSES:
                    if full:continue
                    ports,doors,_ = port_data()
                    paced = next((dict(paced,connections=links) for links in
                                  opening_alternatives(paced['connections'],ports,doors,rng)
                                  if not before_bonbon({'connections':links},placed)['rooms'] & w.BOSSES),None)
                    if paced is None:continue
                ok,spheres,proof = w.validate(paced, placed, easy)
                if ok:layout = paced
            if ok:
                layout.update(attempt=attempt,reachable_rooms=sorted(proof['rooms']|{82}),
                        reachable_locations=sorted(proof['locations']),progression_spheres=spheres,
                        escape_inventory_states=proof['escape_states'],ending_requires_orbs=[],
                        one_way_witnesses=proof['one_way_witnesses'])
                return layout,placed,spheres
    raise RuntimeError('No validated map found for this seed.')

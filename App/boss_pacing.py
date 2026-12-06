"""Boss placement and encounter ordering for local randomized maps."""


def nearby_order(arenas, rng):
    """Move a boss at most four positions in the movable arena sequence."""
    remaining = list(enumerate(arenas))
    order = []
    for slot in range(len(arenas)):
        if slot == 0 or remaining[0][0] == slot - 4:
            selected = remaining[0]
        else:
            selected = rng.choice([entry for entry in remaining if entry[0] <= slot + 4])
        remaining.remove(selected)
        order.append(selected[1])
    return order


# Native save hallways. A save on the approach is a preference in the draw.
SAVE_ROOMS = {0,4, 8, 13, 16, 20, 26, 31, 35, 41, 45, 48, 54, 55, 57, 62, 64, 66, 68, 72, 77}
BUNNY_SAVE_ROOMS = SAVE_ROOMS | {2,25,28,32,61}


def required_bridges(links, ports, required):
    """Horizontal pairs whose removal cuts access to a required room from spawn."""
    from collections import defaultdict, deque
    pairs = [(a,b) for a,b in links.items()
             if links.get(b)==a and ports[a]['direction']=='Right']
    masks = {}
    for i,(a,b) in enumerate(pairs):
        masks[a] = masks[b] = 1 << i
    adj = defaultdict(list)
    for a,b in links.items():
        if b in ports:
            adj[ports[a]['room']].append((ports[b]['room'],masks.get(a,0)))

    # Intersect the doors used by every route into a room. Revisiting a room
    # through a loop removes bits and propagates that alternative downstream.
    common = {0:0}
    distance = {0:0}
    queue = deque([0])
    while queue:
        room = queue.popleft()
        for dest,mask in adj[room]:
            path = common[room] | mask
            if dest in common:
                path &= common[dest]
                if path == common[dest]:continue
            else:
                distance[dest] = distance[room]+1
            common[dest] = path
            queue.append(dest)
    if not required <= common.keys():return []
    slots = []
    for a,b in pairs:
        mask = masks[a]
        lost = {r for r in required if common[r] & mask}
        if lost:
            near,far = (b,a) if common[ports[a]['room']] & mask else (a,b)
            slots.append((near,far,distance[ports[near]['room']],lost))
    return slots


def insert_arenas(links, ports, doors, slots, rooms):
    for (a, b, *_), room in reversed(list(zip(slots, rooms))):
        old = links[a]
        entry, leave = (2, 1) if ports[a]['direction'] == 'Right' else (1, 2)
        start, end = doors[room, entry], doors[room, leave]
        links.update({a: start, start: a, end: old, old: end})


def strip_arenas(links, doors, rooms):
    links = links.copy()
    for room in rooms:
        left, right = doors[room, 2], doors[room, 1]
        a, b = links[left], links[right]
        if links.get(a) != left or links.get(b) != right:
            return None
        del links[left], links[right]
        links[a], links[b] = b, a
    return links

def opening_alternatives(links, ports, doors, rng):
    """Try the ordinary spawn hallways when a separate branch bypasses R5."""
    bare = strip_arenas(links, doors, [5])
    if bare is None:return
    slots = [(a,b) for a,b in bare.items() if ports[a]['room']==0
             and ports[a]['direction'] in ('Left','Right') and bare.get(b)==a]
    rng.shuffle(slots)
    for slot in slots:
        candidate = bare.copy()
        insert_arenas(candidate,ports,doors,[slot],[5])
        yield candidate

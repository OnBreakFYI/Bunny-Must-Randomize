"""Find a short doorway itinerary using only discovered connections."""
from collections import defaultdict, deque

from entrance_audit import SOCKET, skills
from entrance_world import INSIDE_FIRST, PROGRESSION, door_event, traverse

COLORS = {4:'red', 5:'purple', 6:'green', 7:'yellow'}


def route_to(rows, known, ports, current, target, arrival, inventory, *, conditional=False, target_door=None, purple_switch=False, portal_open=False, button45=False):
    if current is None:
        return None
    if arrival is not None and (arrival not in ports or ports[arrival]['room'] != current):
        arrival = None
    if target == current and target_door is None:
        return []
    links = {key: dest for key, dest, _ in rows}
    # When the player has seen one side of a fixed pair, the landing identifies
    # the return doorway. Neither endpoint of an unpaired drop gets such a return.
    usable = set(known) & links.keys()
    for key in tuple(usable):
        landing = links[key]
        if links.get(landing) == key:
            usable.add(landing)

    exits = defaultdict(list)
    visited = {0, current}
    events = {'event5'} if portal_open else set()
    for key in sorted(usable):
        port = ports[key]
        room, number = port['room'], port['number']
        exits[room].append(key)
        visited.add(room)
        dest = links[key]
        if dest != 'goal':
            visited.add(ports[dest]['room'])
        if key in known:
            if (room,number) in INSIDE_FIRST and (room,number) not in SOCKET:
                events.add(door_event(room,number))
            if (room,number) == (48,4):
                events.update((47,48,50,52))

    owned = frozenset(i for i in PROGRESSION if inventory & (1 << i))
    # Park each orb at one socket at a time along the itinerary. Initial
    # placement in the live save is unknown, so name needed colors in the UI.
    if button45:events.add('button45')
    if conditional:
        owned = PROGRESSION
        # Describe a possible walk along recorded connections. Relax inventory
        # and switch timing while preserving the direction of internal drops.
        visited = set(range(86))
        events.update((47,48,50,52,72,'event5','button45'))
    initial_parked = frozenset()
    if arrival is not None:
        p = ports[arrival]
        socket = (current,p['number'])
        if socket in SOCKET and arrival in known and SOCKET[socket] in owned:
            initial_parked = frozenset({socket})
    start = (arrival, initial_parked, frozenset(), purple_switch)
    queue = deque([start])
    previous = {start: None}
    while queue:
        state = queue.popleft()
        incoming, parked, moved, unlocked = state
        room = current if incoming is None else ports[incoming]['room']
        src = None if incoming is None else ports[incoming]['number']
        gate = (room,src)
        carried = parked - {gate}
        have = skills(owned - {SOCKET[g] for g in carried}, True)
        local = events | ({door_event(room,src)} if gate in parked else set())
        if room == 72 and src == 1 and have('purple'):
            unlocked = True
        if unlocked:
            local = local | {72}
        def can_reach(number):
            if src is not None:
                return traverse(room,src,number,have,visited,local)
            if room == 0:
                return traverse(0,2,number,have,visited,local)
            # After loading a save, only promise crossings valid from every
            # possible arrival until the next observed transition gives a side.
            sides={p['number'] for p in ports.values() if p['room']==room}
            return bool(sides) and all(traverse(room,side,number,have,visited,local) for side in sides)
        if room == target and target_door is not None:
            if can_reach(ports[target_door]['number']):
                steps = []
                while previous[state] is not None:
                    state, edge = previous[state]
                    steps.append(edge)
                return steps[::-1]
        for key in exits[room]:
            number = ports[key]['number']
            if not can_reach(number):
                continue
            socket = (room,number)
            active = carried
            used_colors = moved
            if socket in SOCKET:
                if not have(COLORS[SOCKET[socket]]):
                    continue
                active = carried | {socket}
                used_colors = moved | {SOCKET[socket]}
            dest = links[key]
            dest_room = 82 if dest == 'goal' else ports[dest]['room']
            if dest != 'goal':
                landing = ports[dest]
                landing_gate = (dest_room,landing['number'])
                if landing_gate in SOCKET and landing_gate not in active:
                    # A known socket may still hold its orb from before the
                    # itinerary. Once that color moves it cannot also be here.
                    color = SOCKET[landing_gate]
                    if dest not in known or color in used_colors or color not in owned:
                        continue
                    active = active | {landing_gate}
                    used_colors = used_colors | {color}
            if dest_room == target and target_door is None:
                steps = [(key,dest)]
                while previous[state] is not None:
                    state, edge = previous[state]
                    steps.append(edge)
                return steps[::-1]
            child = (dest,active,used_colors,unlocked)
            if dest != 'goal' and child not in previous:
                previous[child] = (state,(key,dest))
                queue.append(child)
    return None

def directions(rows, known, ports, current, target, arrival, inventory):
    args = (rows, known, ports, current, target, arrival, inventory)
    path = route_to(*args)
    if path is not None:
        return path, False
    path = route_to(*args, conditional=True)
    return path, path is not None

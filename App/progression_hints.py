"""Pickup objectives and the physical exits used to approach them."""
from collections import deque


def bunny_steps(layout, placed, waves, easy, initial=()):
    import entrance_world as world
    rows = {r['location_id']: r for r in world.BUNNY_ROWS}
    ports = world.destinations()
    links = layout['connections']
    source_for = {dest: src for src,dest in links.items()}
    owned = set(initial)
    hints = []
    for wave in [*waves, [None]]:
        reach = world.explore(layout, owned, easy, placements=placed)
        paths = {'start': []}
        queue = deque(['start'])
        while queue:
            node = queue.popleft()
            for dest in sorted(reach['edges'].get(node, ())):
                if dest not in paths:
                    paths[dest] = paths[node] + [source_for[dest]]
                    queue.append(dest)
        for location in wave:
            room = int(rows[location]['room_id']) if location is not None else 82
            choices = [key for key in paths if key not in ('start','goal') and ports[key]['room']==room
                       and (room!=52 or ports[key]['number']==1)]
            if room==0: choices=['start']
            if room==82: choices=['goal'] if 'goal' in paths else []
            key = min(choices,key=lambda k:len(paths[k])) if choices else None
            hints.append(dict(room=room,item=placed.get(location),approach=paths.get(key,[])))
        owned.update(placed[k] for k in wave if k is not None)
    return hints


def required_steps(view):
    """Remove a reward whenever a route to the ending still exists without it."""
    import random
    import entrance_world as world
    from entrance_audit import Map
    import chelsea_world as chelsea
    layout=view.hint_layout
    placed={int(k):v for k,v in layout['hint_placements'].items()}
    owned=frozenset(i for i in placed.values() if view.flags & (1<<i))
    key=(owned,view.current,view.arrival,view.switch_bits,view.visited13)
    if key in view.hint_cache:return view.hint_cache[key]
    candidates=set(placed.values())-owned
    if view.campaign:
        edges={chelsea.unpack(a):chelsea.unpack(b) for a,b in layout['connections'].items()}
        fixed={r['item_index']:placed[r['location_id']] for r in chelsea.ROWS}
        pos=chelsea.unpack(view.arrival) if view.arrival else (0,0)
        events={r for bit,r in ((1,47),(2,48),(3,50),(4,52),(10,72),(11,45),(12,41))
                if view.switch_bits & (1<<bit)}
        if view.visited13:events.add(13)
        def route(allowed, record=False):
            hints=[]
            solved=chelsea.solve(edges,random.Random(0),view.easy,False,True,hints=hints,
                                 plan=(fixed,allowed,owned,pos,events),
                                 prepare_finale=layout.get('prepare_finale', False))
            return hints if solved else None
    else:
        candidates.intersection_update(world.PROGRESSION)
        def route(allowed, record=False):
            # The rescue search may pick up an ability on its return walk.
            # Hide omitted rewards there as well as in the progression waves.
            usable=allowed|owned
            audit=Map(layout,{k:v if v in usable else -1 for k,v in placed.items()},view.easy)
            items=set(owned)
            rooms={0}
            events=set()
            waves=[]
            while True:
                reached,flags,locs,goal=audit.expedition(frozenset(items),rooms,events)
                if goal:
                    return bunny_steps(layout,placed,waves,view.easy,owned) if record else []
                new=sorted(k for k in locs if placed[k] in allowed-items)
                if not new and reached<=rooms and flags<=events:return None
                if new:waves.append(new)
                items.update(placed[k] for k in new)
                rooms.update(reached)
                events.update(flags)
    # First try the player's existing equipment, then prefer eliminating entire
    # classes of optional rewards before testing individual pickups.
    if route(set()) is not None:
        candidates.clear()
    else:
        for group in (set(range(40,63)),set(range(12,20)),set(range(22,32))):
            if candidates & group and route(candidates-group) is not None:candidates-=group
        for reward in sorted(candidates,reverse=True):
            if route(candidates-{reward}) is not None:candidates.remove(reward)
    steps=route(candidates,True)
    view.hint_cache={key:steps}
    return steps


def next_hint(view):
    if view.current==82:return 'You have reached the ending.',None
    if view.current is None:return 'Launch a shuffled map and enter a room to get a hint.',None
    links = {a:b for a,b,_ in view.rows}
    seen = view.known | {links[a] for a in view.known if a in links and links.get(links[a])==a}
    # Filler pickups in a Full Completion witness are optional detours.
    # Chelsea can use health and rechargeable elixirs for damage gates.
    useful = ({0,1,2,4,6,7,64,65,66,67,*range(12,20),*range(22,32),*range(40,60)}
              if view.campaign else {0,1,2,4,5,6,7,8,*range(22,32)})
    steps=required_steps(view) if getattr(view,'hint_layout',None) and 'hint_placements' in view.hint_layout else view.hints
    if steps is None:return 'No verified onward hint from this position with the recorded inventory.',None
    for step in steps:
        item,room = step['item'],step['room']
        if item is not None and (item not in useful or view.flags & (1<<item)):continue
        prefix = ''
        if (view.campaign and room in (12,45)) or (not view.campaign and room==85):
            prefix='After pressing the buttons in Rooms 41 and 45, '
        if not view.campaign and not view.flags & (1<<1) and any(
                (view.ports[k]['room'],view.ports[k]['number'])==(45,2) for k in step['approach']):
            prefix='After pressing the buttons in Rooms 41 and 45, '
        if room==82 and not view.campaign and any(
                (view.ports[k]['room'],view.ports[k]['number'])==(48,4) for k in step['approach']):
            prefix='After activating the lights in Rooms 47, 48, 50 and 52, '
        action = 'reach the ending' if item is None else f'collect the item in Room {room}'
        if item is not None and 22<=item<32:
            resource='mana upgrade' if view.campaign else 'time powerup'
            action=f'collect the {resource} in Room {room}'
        if view.campaign and room==52 and step.get('side'):
            action+=f" from the E{step['side']} side"
        goal = (prefix+action)[:1].upper()+(prefix+action)[1:]+'.'
        for key in step['approach']:
            if key in seen or key not in links:continue
            port=view.ports[key]
            if view.path_to(port['room'],key) is not None:
                return f"Take Room {port['room']} E{port['number']} ({port['direction'].lower()}). {goal}",(port['room'],key)
        return goal,(room,None)
    return 'All recorded objectives are complete.',None

"""Independent route checks on placed seeds. All searches run before launch."""
from collections import defaultdict, deque
from functools import lru_cache

import entrance_world as w

# Room 72 is the documented switch that can release its purple orb.
SOCKET = {(3, 1): 5, (3, 2): 4, (11, 4): 6, (12, 4): 4, (12, 6): 5,
          (20, 1): 7, (35, 3): 6, (41, 2): 6, (48, 2): 7, (61, 2): 4,
          (74, 1): 7, (77, 2): 5, (78, 2): 4}
START = 'start'
EMPTY = frozenset()
ALL_ROOMS = set(range(82)) | {83, 84, 85}


@lru_cache(maxsize=2048)
def skills(items, easy):
    inventory = w.Inventory(0, items)
    return lru_cache(None)(lambda expression: w.predicate(expression, easy)(inventory))


def closure(starts, edges):
    seen = set(starts)
    todo = list(seen)
    while todo:
        for nxt in edges.get(todo.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return seen


class Map:
    def __init__(self, layout, placements, easy):
        self.crossed = set()
        self.links = layout['connections']
        self.ports = {k: (p['room'], p['number']) for k, p in w.destinations().items()}
        self.ports[START] = (0, 2)
        self.ports["reload62"] = (62, 0)
        self.exits = defaultdict(list)
        for k in self.links:
            r, n = self.ports[k]
            self.exits[r].append((n, k))
        self.rows = defaultdict(list)
        for row in w.BUNNY_ROWS:
            self.rows[int(row['room_id'])].append((row['location_id'], row['item_index']))
        self.placements = placements
        self.easy = easy


    def pickups(self, r, src, have, events=EMPTY):
        if r == 52 and src != 1:
            return ()
        if r == 39 and src not in (3, 'Arrival 1') and not have('time1'):
            return ()
        return [loc for loc, original in self.rows[r] if w.pickup_allowed(r,original,have,self.easy,events,self.placements.get(loc),side=src)]

    def expedition(self, items, visits, events, *, recover_detours=True):
        """Explore actual socket occupancy. Only round trips earn persistent facts.

        On arriving through an installed gate, Bunny can reclaim the orb on
        the socket side. Taking that gate out again reinstalls it. Backside
        arrivals at a closed gate can turn around but cannot claim its room.
        """
        self.crossed = set()
        root = (START, EMPTY)
        todo = deque([root])
        seen = {root}
        reverse = defaultdict(set)
        facts = {}
        goal = False
        while todo:
            key, parked = node = todo.popleft()
            r, src = self.ports[key]
            incoming = (r, src)
            opened = incoming in parked
            behind = incoming in SOCKET and not opened
            carried = parked - {incoming} if opened else parked
            have = skills(items - {SOCKET[g] for g in carried}, self.easy)
            local = events
            if opened:
                local = events | {w.door_event(r, src)}
            p = {'room': r, 'number': src}
            inside = not behind and w.interior(p, have, visits, local)
            grants = {52} if r==52 and src in (1,3) else set()
            if inside:
                if r==45 and 41 in visits:grants.add('button45')
                if r in w.BOSSES:
                    grants.add('boss' + str(r))
                if r in (47, 48, 50) or (r == 52 and src == 1):
                    grants.add(r)
                if r == 52 and src == 1 and 24 in visits and 'boss5' in events:
                    grants.add('event52')
                if r == 5 and 'event52' in events:
                    grants.add('event5')
                if r == 72 and src == 1 and have('purple'):
                    grants.add(72)
            locs = self.pickups(r, src, have, events) if inside else ()
            for dst, exit_key in self.exits[r]:
                if behind and dst != src:
                    continue
                if not w.traverse(r, src, dst, have, visits, local):
                    continue
                gate = (r, dst)
                active = carried
                if gate in SOCKET and not behind:
                    if SOCKET[gate] not in items or any(SOCKET[g] == SOCKET[gate] for g in carried):
                        continue
                    active = carried | {gate}
                elif gate in w.INSIDE_FIRST and gate not in SOCKET:
                    grants.add(w.door_event(r, dst))
                target = self.links[exit_key]
                if target == 'goal':
                    self.crossed.add(exit_key)
                    goal = True
                    continue
                dr, dn = self.ports[target]
                if (dr, dn) not in SOCKET and not w.entry_allowed(
                        {'room': dr, 'number': dn}, have, visits, events | grants):
                    continue
                self.crossed.add(exit_key)
                nxt = (target, active)
                reverse[nxt].add(node)
                if nxt not in seen:
                    seen.add(nxt)
                    todo.append(nxt)
            facts[node] = (r if inside else None, grants, locs)
        homes = {n for n in seen if not n[1] and facts[n][0] == 0}
        rooms, earned, locs = set(), set(), set()
        safe = closure(homes, reverse)
        for node in (facts.keys() - safe if recover_detours else ()):
            key, parked = node
            if not parked and facts[node][2] and self.can_rejoin(START, key, items):
                safe.add(node)
        for node in safe:
            room, flags, checks = facts[node]
            if room is not None:
                rooms.add(room)
            earned.update(flags)
            locs.update(checks)
        return rooms, earned, locs, goal

    def progression(self, *, recover_detours=True):
        items, rooms, events, checks = set(), {0}, set(), set()
        while True:
            reached, flags, locs, goal = self.expedition(frozenset(items), rooms, events,recover_detours=recover_detours)
            if reached <= rooms and flags <= events and locs <= checks:
                return rooms, checks, goal
            rooms.update(reached)
            events.update(flags)
            checks.update(locs)
            items.update(self.placements[lid] for lid in locs)

    def can_rejoin(self, origin, target, items, visits=EMPTY, events=EMPTY, reclaimed=None):
        """Find an onward, orb-free witness starting on the committed side.

        Histories at sibling branches stay independent. A pickup on this
        walk can unlock the next ledge. A room in an unrelated branch cannot.
        """
        # No socket color is promised to be in hand after a commitment.
        movement = frozenset(items) - {4, 5, 6, 7}
        times = frozenset(range(22, 32))
        initial_time = len(times & movement)
        movement -= times
        # Fast positive and negative bounds before tracking individual walks.
        # The generous pass can only rule a route out; it never certifies one.
        def static_walk(gear, known, flags):
            have = skills(frozenset(gear), self.easy)
            first = ('reclaimed', target) if reclaimed else target
            pending = [first]
            seen = {first}
            while pending:
                step = pending.pop()
                key = step[1] if isinstance(step, tuple) else step
                r, src = self.ports[key]
                back = (r, src) in SOCKET and step == key
                if key == origin:
                    return True
                if not back and w.interior({'room': r, 'number': src}, have, known, flags):
                    if r == 0 or (r == origin_room and (r, origin_side) not in SOCKET and
                                  w.traverse(r, src, origin_side, have, known, flags)):
                        return True
                for dst, exit_key in self.exits[r]:
                    if src != dst and (back or (r, dst) in SOCKET):
                        continue
                    if not w.traverse(r, src, dst, have, known, flags):
                        continue
                    nxt = self.links[exit_key]
                    if nxt in seen or nxt == 'goal':
                        continue
                    nr, ns = self.ports[nxt]
                    if (nr, ns) not in SOCKET and (nr, ns) not in w.INSIDE_FIRST and not w.entry_allowed(
                            {'room': nr, 'number': ns}, have, known, flags):
                        continue
                    seen.add(nxt)
                    pending.append(nxt)
            return False

        origin_room, origin_side = self.ports[origin]
        if static_walk(movement | (times & set(items)), visits, events):
            return True
        upper_flags = set(events) | {47, 48, 50, 52, 72, 'boss5', 'event52', 'event5'}
        upper_flags.update(w.door_event(r, n) for r, n in w.INSIDE_FIRST)
        if not static_walk({0, 1, 2, 8, 22, 23, 24, 25, 26, 27}, ALL_ROOMS, upper_flags):
            return False
        first = ('reclaimed', target) if reclaimed else target
        todo = deque([(first, movement, EMPTY, frozenset(visits), frozenset(events))])
        dominated = defaultdict(list)
        while todo:
            state = todo.popleft()
            step, gear, local_time, visited, flags = state
            key = step[1] if isinstance(step, tuple) else step
            # A prior walk to the same spot carrying every relevant fact can
            # perform this walk's remaining actions. Loops have no depth limit.
            capability = gear | local_time | {('visit', v) for v in visited} | {('event', f) for f in flags}
            prior = dominated[step]
            if any(capability <= richer for richer in prior):
                continue
            dominated[step] = [other for other in prior if not other < capability]
            dominated[step].append(capability)
            r, src = self.ports[key]
            count = min(6, max(initial_time, len(local_time)))
            have = skills(gear | frozenset(range(22, 22 + count)), self.easy)
            p = {'room': r, 'number': src}
            socket_back = (r, src) in SOCKET and step == key
            inside = not socket_back and w.interior(p, have, visited, flags)
            if key == origin or (inside and r == 0):
                return True
            if r==52 and src in (1,3):flags=flags|{52}
            if inside:
                if r==45 and 41 in visited:flags=flags|{'button45'}
                if r == origin_room and (r, origin_side) not in SOCKET and w.traverse(
                        r, src, origin_side, have, visited, flags):
                    return True
                # Keep only visit distinctions actually read by traversal.
                if r in (13, 24, 41):
                    visited = visited | {r}
                if 12 <= r <= 24 or r == 85:
                    visited = visited | {12}
                if 72 <= r <= 79 or r in (83, 84):
                    visited = visited | {73}
                if r == 5:
                    flags = flags | {'boss5'}
                    if 'event52' in flags:
                        flags = flags | {'event5'}
                if r in (47, 48, 50) or (r == 52 and src == 1):
                    flags = flags | {r}
                if r == 52 and src == 1 and 24 in visited and 'boss5' in flags:
                    flags = flags | {'event52'}
                grants = {self.placements.get(lid) for lid in self.pickups(r, src, have, flags)}
                new_gear = gear | (grants & {0, 1, 2, 8})
                new_time = local_time | (grants & times) if count < 6 else local_time
                if (new_gear, new_time) != (gear, local_time):
                    todo.appendleft((step, new_gear, new_time, visited, flags))
                    continue
            for dst, exit_key in self.exits[r]:
                if src != dst and (socket_back or (r, dst) in SOCKET):
                    continue
                if not w.traverse(r, src, dst, have, visited, flags):
                    continue
                nxt = self.links[exit_key]
                if nxt == 'goal':
                    continue
                nr, ns = self.ports[nxt]
                # Socket and event backsides are reversible stubs. A physical
                # drop onto one still needs a way back out from that side.
                if (nr, ns) not in SOCKET and (nr, ns) not in w.INSIDE_FIRST:
                    if not w.entry_allowed({'room': nr, 'number': ns}, have, visited, flags):
                        continue
                todo.append((nxt, gear, local_time, visited, flags))
        return False

    def rescue(self, snapshot, items, fail_fast=False):
        """Credit a local pickup only after proving the trip back with it."""
        if not snapshot['unsafe']:
            return snapshot
        have = skills(frozenset(items), self.easy)
        remaining = set()
        for key in sorted(snapshot['unsafe']):
            if not self.can_rejoin(START, key, items):
                remaining.add(key)
                if fail_fast:break
                continue
            r, src = self.ports[key]
            if (r, src) not in SOCKET and w.interior(
                    {'room': r, 'number': src}, have, snapshot['rooms'], snapshot['events']):
                snapshot['locations'].update(self.pickups(r, src, have, snapshot['events']))
        snapshot['unsafe'] = remaining
        return snapshot

    def commitment_failure(self, items, snapshot, proved):
        visits, events = snapshot['rooms'], snapshot['events']
        have = skills(frozenset(items), self.easy)
        moves = frozenset(items) & {0, 1, 2, 8}
        time_count = min(6, len(set(items) & set(range(22, 32))))
        if any(self.ports[key]==(62,'Arrival 1') for key in snapshot['nodes']):
            # Test the room interior as the reload origin. No incoming
            # doorway, parked socket or optional switch is credited.
            case=('reload62',)
            if not any(g<=moves and n<=time_count for g,n in proved.get(case,())):
                if not self.can_rejoin(START,'reload62',items):
                    return dict(origin='reload62',arrival='reload62',reason='no escape after saving')
                proved.setdefault(case,[]).append((moves,time_count))
        for origin in sorted(snapshot['nodes']):
            r, src = self.ports[origin]
            for dst, exit_key in self.exits[r]:
                target = self.links[exit_key]
                if target == 'goal':
                    continue
                dr, side = self.ports[target]
                if not w.traverse(r, src, dst, have, visits, events):
                    continue
                if dr == 9 and not have('gears or wall'):
                    # An early fight can be retried from a respawn. Do not
                    # credit it as a progression route before Bunny is ready.
                    continue
                if not w.entry_allowed({'room': dr, 'number': side}, have, visits, events):
                    # The native warp still fires. A closed socket can strand
                    # Bunny on its back side even though it grants no interior.
                    if (dr, side) not in w.INSIDE_FIRST and (dr, side) != (72, 2):
                        if (dr, side) in ((19, 2), (20, 2)) and self.links.get(target) == exit_key and src == dst:
                            # Reversing immediately falls back to the same
                            # ledge the player just left on the other side.
                            continue
                        return {'origin': origin, 'exit': exit_key, 'arrival': target,
                                'inventory': sorted(items), 'reason': 'unprotected landing'}
                # If a door was used on this step its orb is still there for
                # the immediate reversal. No other branch's event is promised.
                local_flags = set()
                if (r, dst) in w.INSIDE_FIRST:
                    local_flags.add(w.door_event(r, dst))
                if r == 72 and src != dst and (src == 2 or dst == 2):
                    local_flags.add(72)
                if r == 78 and dst == 2 and src != dst:
                    local_flags.add('event5')
                if r == 48 and dst == 4 and src != dst:
                    local_flags.update((47, 48, 50, 52))
                known = {r} if w.interior({'room': r, 'number': src}, have, visits, events) else set()
                if r == 1 and src != dst and (src == 2 or (dst == 2 and not have('time2'))):
                    known.add(13)
                if (r == 3 and '2B' in (src, dst)) or (dr, side) == (3, '2B'):
                    known.add(13)
                if r == 36 and src != dst:
                    known.add(73)
                if r == 53 and (dst == 3 and src != dst or src == 3 and not have('purple')):
                    local_flags.add('event5')
                if r == 78 and src == 2 and dst != src:
                    local_flags.add('event5')
                if r == 12 and src != dst and 2 in (src, dst):
                    known.add(24)
                same_area = src == dst or w.traverse(r, dst, src, have, known, local_flags)
                if same_area and self.links.get(target) == exit_key and w.traverse(
                        dr, side, side, have, known, local_flags):
                    continue
                case = (origin, target, frozenset(known), frozenset(local_flags))
                if any(g <= moves and n <= time_count for g, n in proved.get(case, ())):
                    continue
                ok = self.can_rejoin(origin, target, items, known, local_flags)
                if not ok and (r, dst) in SOCKET and self.links.get(target) == exit_key and w.traverse(
                        dr, side, side, have, known, local_flags):
                    # Undo the reversible spur, reclaim its orb and prove the
                    # remaining onward route from inside the original room.
                    ok = self.can_rejoin(origin, exit_key, items, known, local_flags, exit_key)
                if not ok:
                    return {'origin': origin, 'exit': exit_key, 'arrival': target,
                            'inventory': sorted(items)}
                proved.setdefault(case, []).append((moves, time_count))
        return None

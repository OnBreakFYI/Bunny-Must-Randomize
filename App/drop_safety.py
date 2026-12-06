"""Certify Chelsea's arrival-only landings independently of pickup order."""
from collections import deque
from chelsea_logic import Gear, pickup, traverse


def safe_drops(edges, byroom, placed, easy):
    from chelsea_world import DROP_LANDINGS, CHECKS, available_events, explore, neighbors
    complete=frozenset(placed.values())
    events=frozenset((13,41,45,47,48,50,52,72))
    for source,landing in edges.items():
        if landing not in DROP_LANDINGS:
            continue
        def can_drop(items):
            gear=Gear(items,easy)
            todo=[(0,0)]
            seen=set(todo)
            while todo:
                pos=todo.pop()
                if pos[0]==82:continue
                for door,dest in neighbors(edges,pos,gear,events,byroom,physical=True):
                    if door==source:return True
                    if dest not in seen:
                        seen.add(dest)
                        todo.append(dest)
            return False

        def escapes(start,owned):
            todo=deque([(start,owned,frozenset())])
            seen=set()
            while todo and len(seen)<512:
                pos,items,flags=todo.popleft()
                if (pos,items,flags) in seen:continue
                seen.add((pos,items,flags))
                gear=Gear(items,easy)
                reachable=explore(edges,pos,gear,flags,byroom)
                if any(r in (0,82) for r,n in reachable):return True
                for dest in reachable:
                    r,n=dest
                    unlocked=available_events(r,n,gear,flags)
                    grants={placed[i] for i in CHECKS[r] if pickup(r,n,i,gear,flags)}
                    if unlocked or grants-items:
                        todo.append((dest,items|grants,flags|unlocked))
            return False

        # A proof with no equipment covers every richer inventory. If it
        # fails, credit only abilities unavoidable even on an optimistic
        # physical approach with all switches already active.
        # The Room 41 save is in the lower interior. E3 models the
        # lower-side climb; starting here never credits the green-door side.
        starts=[landing,(41,3)] if landing[0]==41 else [landing]
        if all(escapes(start,frozenset()) for start in starts):continue
        forced=frozenset(i for i in (0,1,2,4,6,7,64,65,66,67)
                         if not can_drop(complete-{i}))
        if not all(escapes(start,forced) for start in starts):return False
    return True

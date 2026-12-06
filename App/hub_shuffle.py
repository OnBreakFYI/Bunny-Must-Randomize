"""Change the hub network, corridor lengths, and rewards of a Full Completion seed."""
from functools import lru_cache

import entrance_world as w
from entrance_audit import SOCKET


@lru_cache(maxsize=1)
def physical_ports():
    ports = w.destinations()
    by_number = {(v['room'],v['number']): k for k,v in ports.items()}
    # Keep the reviewed physical approaches to the Room 71 intro and Room 1 ledge.
    fixed = {by_number[r,n] for r,n in ((1,2),(13,1),(68,1),(28,1),(28,2),(71,1),
                                        (71,2),(81,1),(81,2),(57,1),(48,4))}
    return ports, by_number, fixed


def vary_network(links, rng, count):
    ports, door, fixed = physical_ports()
    def pair(a,b):
        links[a], links[b] = b,a

    for _ in range(count):
        edges=[(k,v) for k,v in links.items() if v in links and links[v]==k and
               k not in fixed and v not in fixed and ports[k]['direction'] in ('Right','Up')]
        roll=rng.random()
        if roll<0.12:
            # Move a landing-only drop to another same-facing departure.
            # Transfer the reciprocal partner to the former drop source.
            drops=sorted(k for k,v in links.items() if v in w.arrival_points() and k not in fixed)
            if not drops:continue
            drop=rng.choice(drops)
            landing=links[drop]
            candidates=[k for edge in edges for k in edge
                        if ports[k]['direction']==ports[drop]['direction']
                        and ports[k]['room']!=ports[landing]['room']
                        and ports[links[k]]['room']!=ports[drop]['room']
                        and (ports[k]['room'],ports[k]['number']) not in SOCKET]
            if candidates:
                peer=rng.choice(candidates)
                pair(drop,links[peer])
                links[peer]=landing
        elif roll<0.54:
            # Lift a through-room from one passage and insert it on another.
            # This changes distances and branching order while preserving port count.
            room=rng.choice((2,4,7,24,25,34,38,54,56,59,77,83,84))
            a,b=door[room,1],door[room,2]
            x,y=links[a],links[b]
            if (x not in links or y not in links or links[x]!=a or links[y]!=b
                    or x in fixed or y in fixed or ports[x]['room']==ports[y]['room']):
                continue
            c,d=rng.choice(edges)
            if ports[c]['direction']!='Right' or {a,b,x,y}&{c,d}:
                continue
            pair(x,y)
            pair(c,b)
            pair(a,d)
        else:
            a,b=rng.choice(edges)
            choices=[(c,d) for c,d in edges if c!=a and
                     ports[c]['direction']==ports[a]['direction'] and
                     ports[a]['room']!=ports[d]['room'] and ports[c]['room']!=ports[b]['room']]
            if choices:
                c,d=rng.choice(choices)
                pair(a,d)
                pair(c,b)


def shuffle_structure(layout, rng):
    """Redistribute passages without making early movement or switches free."""
    ports,door,fixed=physical_ports()
    links=layout['connections'].copy()
    # Move equivalent hub roles and switch ordinary exits on the same wall.
    # Movement-gated exits keep their local behavior.
    port_map={}
    for group in ((16,55),(8,73),(19,32)):
        rooms=list(group)
        # R19's downward landing requires Wall Jump. Its vertical connection
        # stays attached while its two ordinary horizontal doors may exchange.
        rng.shuffle(rooms)
        for r,new in zip(group,rooms):
            for n in (1,2,3):
                k=door.get((r,n))
                if k and not (r in (19,32) and n==2):
                    port_map[k]=door[new,n]
    for r,nums in ((3,(3,4,5)),(11,(2,3)),(35,(2,4)),(45,(3,4)),
                   (48,(1,3)),(55,(1,2)),(64,(1,2)),(66,(1,2)),(75,(2,3))):
        perm=list(nums)
        rng.shuffle(perm)
        changes={door[r,n]:door[r,j] for n,j in zip(nums,perm)}
        for k in list(port_map):
            if port_map[k] in changes:
                port_map[k]=changes[port_map[k]]
        for k,v in changes.items():
            if k not in port_map:port_map[k]=v
    # Seed the opening and other passages with different lengths by taking
    # ordinary corridors out and inserting them on sampled reciprocal pairs.
    new_links={port_map.get(k,k):port_map.get(v,v) for k,v in links.items()}
    corridors=[4,34,38,56]
    rng.shuffle(corridors)
    used=set()
    for r in corridors:
        a,b=door[r,1],door[r,2]
        x,y=new_links[a],new_links[b]
        if x not in new_links or y not in new_links or ports[x]['room']==ports[y]['room']:continue
        if new_links[x]!=a or new_links[y]!=b:continue
        new_links[x],new_links[y]=y,x
        possible=[k for k,v in new_links.items() if k not in (a,b) and v not in (a,b)
                  and v in new_links and new_links[v]==k and ports[k]['direction']=='Right'
                  and k not in fixed and v not in fixed]
        # Bias some inserts toward spawn, while allowing immediate boss starts.
        openings=[k for k in possible if 0 in (ports[k]['room'],ports[new_links[k]]['room']) and k not in used]
        k=rng.choice(openings if openings and rng.random()<0.48 else possible)
        v=new_links[k]
        new_links[k],new_links[b]=b,k
        new_links[a],new_links[v]=v,a
        used.add(k)
    return dict(layout,connections=new_links)

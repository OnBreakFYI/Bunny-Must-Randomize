"""Place opposing vanilla door markers on a common map grid."""
from collections import defaultdict

# Width and height of a single-screen room, followed by the gaps at zoom 1.
CELL = (59, 45)
GAP = (28.5, 22.5)
WORLD = (640, 448)
PITCH = tuple(size + gap for size, gap in zip(CELL, GAP))


def room_box(room, zoom):
    x, y = (50 + origin / unit * pitch for origin, unit, pitch
            in zip(room['origin'], WORLD, PITCH))
    width = room['width'] * 32 / WORLD[0] * PITCH[0] - GAP[0]
    height = room['height'] * 32 / WORLD[1] * PITCH[1] - GAP[1]
    return tuple(n * zoom for n in (x, y, x + width, y + height))


def door_anchors(rooms, ports, zoom):
    walls = defaultdict(lambda: defaultdict(list))
    for key, p in ports.items():
        r = rooms[0, p['room']]
        direction = p['direction']
        normal = 0 if direction in ('Left','Right') else 1
        along = 1 - normal
        size = (r['width'] * 32, r['height'] * 32)
        far = direction in ('Right','Down')
        boundary = r['origin'][normal] + (size[normal] if far else 0)
        offset = min(max(0, p['arrival'][along]), size[along]-1)
        world = r['origin'][along] + offset
        walls[normal, boundary, world // WORLD[along]][far].append((world, key))

    anchors = {}
    for (normal, boundary, cell), sides in walls.items():
        along = 1 - normal
        # The more crowded side sets the slots. A vanilla partner on the other
        # wall takes the same slot, independent of discovery and shuffled links.
        first = max(sides, key=lambda side: len(sides[side]))
        primary = sorted(sides[first])
        count = len(primary)
        slots = {key: i for i, (_, key) in enumerate(primary)}
        other = sorted(sides.get(not first, ()))
        available = set(range(count))
        for _, key in other:
            peers = set(ports[key].get('counterparts', ()))
            hits = [i for i in sorted(available) if primary[i][1] in peers or
                    key in ports[primary[i][1]].get('counterparts', ())]
            if hits:
                slots[key] = hits[0]
                available.remove(hits[0])
        for world, key in other:
            if key not in slots:
                i = min(available, key=lambda j: (abs(world-primary[j][0]), j))
                slots[key] = i
                available.remove(i)
        for key, i in slots.items():
            p = ports[key]
            rect = room_box(rooms[0,p['room']], zoom)
            pos = [0, 0]
            pos[normal] = rect[normal + (2 if p['direction'] in ('Right','Down') else 0)]
            pos[along] = (50 + cell * PITCH[along] + CELL[along] * (i+1)/(count+1)) * zoom
            anchors[key] = tuple(pos)
    return anchors

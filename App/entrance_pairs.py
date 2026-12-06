"""Numbered Chelsea vertical doorway combinations for manual landing tests."""
from entrance_catalog import landing


def vertical_pairs(entries):
    vertical = [p for p in entries if p['gamemode'] == 1 and p['direction'] in ('Up', 'Down')]
    exits = [p for p in vertical if not p['arrival_only']]
    pairs = []
    for start in (p for p in vertical if p['direction'] == 'Up'):
        if start['room'] == 43 and not start['arrival_only'] and start['number'] == 3:
            continue  # E3 serves as the source for Arrival 1 below.
        source = start
        if start['arrival_only']:
            # Room 43's upper arrival uses E3 for the return crossing.
            if start['room'] != 43:
                continue
            source = next(p for p in exits if p['room'] == 43 and p['number'] == 3)
        for end in (p for p in exits if p['direction'] == 'Down' and p['room'] != start['room']):
            if end['room'] == 14 and end['number'] == 2:
                continue  # E1 is the common landing for both downward exits.
            up_label = f"E{source['number']}/A{start['number']}" if start['arrival_only'] else f"E{start['number']}"
            down_label = 'E1/E2' if end['room'] == 14 else f"E{end['number']}"
            label = f"#{len(pairs)+1:03}   R{start['room']} {up_label} ↑  ↔  R{end['room']} {down_label} ↓"
            pairs.append((label, start, source, end))
    return pairs


def packet(rooms, pair, offsets):
    _, start, source, end = pair
    def row(port, target, delta):
        room = rooms[1, port['room']]
        peers = sorted((p for p in room['exits'] if p['direction'] == port['direction']),
                       key=lambda p: p['arrival'][0])
        i = peers.index(port)
        x = port['arrival'][0]
        low = (peers[i-1]['arrival'][0] + x)//2 if i else -100000
        high = (peers[i+1]['arrival'][0] + x)//2 if i+1 < len(peers) else 100000
        if port['room'] == 14 and port['direction'] == 'Down':
            # Both physical segments are the same logical exit.
            low, high = -100000, 100000
        dest = landing(rooms[1, target['room']], target, *delta)
        return (room['room'], 12 if port['direction']=='Up' else 10, low, high,
                dest['room'], dest['code'], dest['world_x'], dest['world_y'])
    return row(source, end, offsets[2:]), row(end, start, offsets[:2])

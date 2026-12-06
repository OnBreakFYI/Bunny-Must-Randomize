"""Seeded partner exchanges from playable fixed-item Full Completion layouts."""
import json
from collections import Counter
from pathlib import Path


def variant_batches(rng, campaign, easy, ports, decode):
    while True:
        yield from variants(rng, campaign, easy, ports, decode)


def variants(rng, campaign, easy, ports, decode):
    folder = Path(__file__).parent / 'assets' / 'fixed_items'
    paths = sorted(folder.glob(f'{campaign}{int(easy)}-*.json'))
    data = json.loads(rng.choice(paths).read_text())
    base = {decode(a): decode(b) for a, b in data.items()}
    if campaign == 'c':
        base[(82, 1)] = (79, 1)
    # One-sided drops and the ending have no reciprocal partner to exchange.
    protected = {(1, 2), (68, 1), (28, 2), (71, 2), (81, 2), (19, 2),
                 (11, 1), (68, 2), (78, 3), (36, 2), (0, 3), (13, 2)} if campaign == 'b' else {(43, 3), (14, 1), (79, 1)}
    def movable(port):
        return (ports[port]['room'], ports[port]['number']) not in protected
    groups = [[a for a, b in base.items() if base.get(b) == a and
               movable(a) and movable(b) and ports[a]['direction'] == direction and
               ports[a]['room'] != 82 and ports[b]['room'] != 82]
              for direction in ('Right', 'Up')]
    counts = Counter(p['room'] for p in ports.values())
    # A pair of terminal reward rooms can exchange approaches without changing
    # the boss route. Their pickup and escape rules still need validation.
    leaves = [[a for a in group if counts[ports[base[a]]['room']] == 1]
              for group in groups]
    leaves += [[a for a in group if counts[ports[a]['room']] == 1] for group in groups]
    leaves = [group for group in leaves if len(group) >= 2]
    # Interchange the paired left/right ports of ordinary boss arenas. This
    # changes Hard's encounter order while retaining its progression branches.
    boss_rooms = (29, 30, 43, 44, 63, 65, 67, 69) if campaign == 'b' else (5, 9, 29, 30, 44, 56, 63, 65, 67, 69)
    by_side = {(p['room'], p['direction']): k for k, p in ports.items()}
    interchangeable = [r for r in boss_rooms if counts[r] == 2 and
                       all((r, side) in by_side for side in ('Left', 'Right'))]
    for trial in range(48):
        candidate = base.copy()
        for _ in range(rng.randint(2, max(3, 14 - trial // 3))):
            pool = rng.choice(leaves) if leaves and rng.random() < 0.70 else rng.choices(groups, weights=[5, 1])[0]
            a, c = rng.sample(pool, 2)
            b, d = candidate[a], candidate[c]
            if ports[a]['room'] == ports[d]['room'] or ports[c]['room'] == ports[b]['room']:
                continue
            candidate.update({a: d, d: a, c: b, b: c})
        corridors = [r for r in (4, 25, 34, 38, 54, 59, 83)
                     if counts[r] == 2 and all((r, side) in by_side for side in ('Left', 'Right'))]
        rename = {}
        for rooms in ([corridors] if easy else [corridors, interchangeable]):
            order = rooms.copy()
            rng.shuffle(order)
            for src, dst in zip(rooms, order):
                for side in ('Left', 'Right'):
                    rename[by_side[src, side]] = by_side[dst, side]
        candidate = {rename.get(a, a): rename.get(b, b) for a, b in candidate.items()}
        if candidate != base:
            yield candidate
    yield base

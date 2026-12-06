"""Standalone assumed fill using the APWorld 0.8.0 predicates verbatim."""
import random
from . import MAX_GENERATION_ATTEMPTS
from .data import ITEMS, LOCATIONS
from .rules import ALIASES, ITEM_BY_GAME_ID, rule_for_record

class Inventory:
    def __init__(self, mode, ids=()):
        self.names = {ITEM_BY_GAME_ID[(mode, i)] for i in ids}
    def has(self, name, player):
        return name in self.names
    def add(self, mode, iid):
        self.names.add(ITEM_BY_GAME_ID[(mode, iid)])


def validate(mode, placements, easy=True):
    rows = [r for r in ITEMS if r['gamemode']==mode and r['category']=='item']
    state = Inventory(mode)
    remaining = {r['location_id']: r for r in rows}
    spheres = []
    while remaining:
        accessible = [lid for lid,r in remaining.items() if rule_for_record(r,1,easy)(state)]
        if not accessible:
            return False, spheres
        spheres.append(sorted(accessible))
        for lid in accessible:
            state.add(mode, placements[lid]); del remaining[lid]
    goal = next(r for r in LOCATIONS if r['location_id']==(1210 if mode==0 else 1224))
    return rule_for_record(goal,1,easy)(state), spheres


def generate(seed, mode, easy=True):
    rows = [r for r in ITEMS if r['gamemode']==mode and r['category']=='item']
    rules = {r['location_id']:rule_for_record(r,1,easy) for r in rows}
    all_items = [r['item_index'] for r in rows]
    progression = set(ALIASES[mode].values()) | set(range(22,32))
    for attempt in range(MAX_GENERATION_ATTEMPTS):
        rng = random.Random(f'BMD-LOCAL-v2|{seed}|{mode}|{int(easy)}|{attempt}')
        order = sorted(progression); rng.shuffle(order)
        unplaced = set(order); placements = {}; empty = set(rules)
        if easy and mode == 0:
            start = next(r['location_id'] for r in rows if int(r['room_id']) == 0)
            placements[start] = 8
            empty.remove(start)
            unplaced.remove(8)
            order.remove(8)
        for iid in order:
            unplaced.remove(iid)
            assumed = Inventory(mode, unplaced)
            collected = set()
            while True:
                newly = [lid for lid in placements if lid not in collected and rules[lid](assumed)]
                if not newly: break
                for lid in newly:
                    collected.add(lid); assumed.add(mode, placements[lid])
            choices = sorted(lid for lid in empty if rules[lid](assumed))
            if not choices: break
            lid = rng.choice(choices); placements[lid] = iid; empty.remove(lid)
        else:
            filler = sorted(set(all_items)-progression); rng.shuffle(filler)
            for lid,iid in zip(sorted(empty),filler): placements[lid] = iid
            valid,spheres = validate(mode,placements,easy)
            if valid: return placements,spheres
    raise RuntimeError(f'Could not place a reachable local seed for mode {mode}. No maps changed.')

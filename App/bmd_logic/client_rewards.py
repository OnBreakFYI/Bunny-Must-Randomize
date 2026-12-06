"""Reusable receipt journal for the future network client; no game hooks.

Persist the journal after prepare(), BEFORE applying a grant. Apply only when
is_applied() is false, and commit only once the grant succeeds. This stabilizes
random rolls across retries and reconnects. Memory-grant crash recovery still
requires the client's existing native ownership/consumable safeguards.
"""
import hashlib
from copy import deepcopy


WEAPON_NAMES = {32:'Sylph Shooter',33:'Spike Hammer',34:'Faust Samurai',35:'Black Wing',
                36:'Roppongi Missiles',37:'Boulder Bomb',38:'Throwing Swords',39:'Chelsea',
                40:'Exploding Hands',41:'Admin'}
REGULAR_WEAPONS = tuple(range(32,37))
ALL_WEAPONS = tuple(WEAPON_NAMES)


def random_weapon_item_id(seed, ordinal, weapons=REGULAR_WEAPONS, previous_weapon=32):
    """Deterministic roll excluding the preceding weapon; Sylph starts a new run."""
    if not isinstance(ordinal, int) or ordinal < 0:
        raise ValueError('Random Weapon ordinal must be a nonnegative integer.')
    weapons = tuple(weapons)
    if weapons not in (REGULAR_WEAPONS,ALL_WEAPONS):raise ValueError('Unsupported weapon pool.')
    choices = tuple(i for i in weapons if i != previous_weapon)
    prefix = f'BMD-RANDOM-WEAPON-v3|{seed}|{len(weapons)}|{previous_weapon}|'
    digest = hashlib.sha256((prefix+str(ordinal)).encode()).digest()
    return choices[int.from_bytes(digest, 'big') % len(choices)]


class RewardJournal:
    """Track each AP receive index independently, including repeated item codes.

    Process the AP received-item stream in index order, including start items.
    Serialize export() atomically in the session's AP state file. Bind each
    journal to the exact seed AND player; never reuse it for another session.
    """
    def __init__(self, seed, player, saved=None):
        self.seed, self.player = str(seed), str(player)
        if saved is not None and not isinstance(saved,dict):
            raise ValueError('Invalid reward journal.')
        if saved is not None and (saved.get('seed'),saved.get('player')) != (self.seed,self.player):
            raise ValueError('Reward journal belongs to another seed/player.')
        self.receipts = deepcopy(saved.get('receipts',{})) if saved else {}
        if not isinstance(self.receipts,dict):raise ValueError('Invalid reward journal.')
        for key,rec in self.receipts.items():
            if not str(key).isdigit() or not isinstance(rec,dict):raise ValueError('Invalid receipt index.')
            if not isinstance(rec.get('item_code'),int) or type(rec.get('applied')) is not bool or type(rec.get('random_weapon')) is not bool:
                raise ValueError('Invalid receipt metadata.')
            action=rec.get('action')
            if not isinstance(action,dict) or action.get('kind') not in ('item','weapon','nothing'):raise ValueError('Invalid reward plan.')
            if action['kind']=='weapon' and (action.get('gamemode')!=0 or action.get('item_id') not in ALL_WEAPONS):raise ValueError('Invalid weapon plan.')

    def prepare(self, index, item_code, definitions, weapons=REGULAR_WEAPONS):
        if not isinstance(index,int) or index < 0:
            raise ValueError('AP receive index must be a nonnegative integer.')
        key = str(index)
        if key in self.receipts:
            rec = self.receipts[key]
            if rec['item_code'] != item_code:
                raise ValueError('Conflicting item for an existing AP receive index.')
            return deepcopy(rec['action'])
        if self.receipts and index <= max(map(int,self.receipts)):
            raise ValueError('Process new AP receipts in increasing index order.')
        definition = definitions.get(str(item_code))
        if definition is None:
            raise ValueError(f'Unknown or disabled BMD item code: {item_code}')
        action = deepcopy(definition)
        is_random = action['kind']=='random_weapon'
        if is_random:
            ordinal = sum(r['random_weapon'] for r in self.receipts.values())
            prior = [(int(i),r['action']['item_id']) for i,r in self.receipts.items()
                     if r['action']['kind']=='weapon']
            previous = max(prior)[1] if prior else 32
            action = {'kind':'weapon', 'gamemode':0,
                      'item_id':random_weapon_item_id(self.seed,ordinal,weapons,previous)}
        self.receipts[key] = {'item_code':item_code, 'random_weapon':is_random,
                              'action':action, 'applied':False}
        return deepcopy(action)

    def is_applied(self, index):
        return self.receipts[str(index)]['applied']

    def commit(self, index):
        self.receipts[str(index)]['applied'] = True

    def last_weapon_item_id(self):
        applied = [(int(i),r['action']['item_id']) for i,r in self.receipts.items()
                   if r['applied'] and r['action']['kind']=='weapon']
        return max(applied)[1] if applied else None

    def export(self):
        return {'seed':self.seed, 'player':self.player, 'receipts':deepcopy(self.receipts)}

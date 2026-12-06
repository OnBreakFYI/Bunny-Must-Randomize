"""Slot-aware AP names. IDs overlap across games, so lookups include the slot."""
import re
from bmd_logic.data import ITEMS, LOCATIONS

GAME = 'Bunny Must Die! Chelsea and the 7 Devils'


def display_item(name, bmd=False, gamemode=None):
    """Official names in game text; internal numbered identities stay untouched."""
    if not bmd:return str(name)
    if name == 'You got nothing!':return 'nothing'
    match = re.match(r'^\((Bunny|Chelsea)\)\s+(.*)$',str(name))
    if match:
        campaign,name = match.groups()
    else:campaign = ('Bunny','Chelsea')[gamemode] if gamemode in (0,1) else None
    name = re.sub(r'\s+\d+$','',name)
    return name + (f' ({campaign})' if campaign else '')


class Names:
    def __init__(self):
        self.players = {0: 'Server'}
        self.games = {}
        self.packages = {GAME: {
            'items': {r['ap_item_id']: r['location_name'] for r in ITEMS} |
                     {1090: 'Random Weapon', 1091: 'You got nothing!'},
            'locations': {r['location_id']: r['location_name'] for r in LOCATIONS}}}

    def connected(self, packet):
        self.team = packet.get('team', 0)
        for row in packet.get('players', []):
            if row.get('team') == self.team:
                self.players[int(row['slot'])] = row.get('alias') or row.get('name', str(row['slot']))
        for slot, info in packet.get('slot_info', {}).items():
            self.games[int(slot)] = info.get('game', GAME)
            self.players.setdefault(int(slot), info.get('name', str(slot)))
        self.players.setdefault(packet['slot'], 'You')
        self.games.setdefault(packet['slot'], GAME)

    def package(self, packet):
        for game, data in packet.get('data', {}).get('games', {}).items():
            self.packages[game] = {
                'items': {int(v): k for k, v in data.get('item_name_to_id', {}).items()},
                'locations': {int(v): k for k, v in data.get('location_name_to_id', {}).items()}}

    def player(self, slot):
        return self.players.get(int(slot), f'Player {slot}')

    def game(self, slot):
        return self.games.get(int(slot))

    def item_display(self, code, slot):
        return display_item(self.lookup('items',code,slot),self.games.get(int(slot),GAME)==GAME,0 if int(code)==1090 else None)

    def lookup(self, kind, code, slot):
        return self.packages.get(self.games.get(int(slot), GAME), {}).get(kind, {}).get(int(code), f'{kind[:-1].title()} {code}')

    def render(self, parts):
        def part(row):
            kind, value = row.get('type'), row.get('text', '')
            try:
                if kind == 'player_id': return self.player(value)
                if kind == 'item_id': return self.lookup('items', value, row.get('player', 0))
                if kind == 'location_id': return self.lookup('locations', value, row.get('player', 0))
            except (ValueError, TypeError): pass
            return str(value)
        return ''.join(part(row) for row in parts)

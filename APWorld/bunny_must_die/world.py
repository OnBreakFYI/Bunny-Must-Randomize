from BaseClasses import Region, Location, Item, ItemClassification, Tutorial
from worlds.AutoWorld import World, WebWorld
from .options import BunnyMustDieOptions
from .data import ITEMS, LOCATIONS, SYNTHETIC_ITEMS, RANDOM_WEAPON, NOTHING
from .rules import rule_for_record

GAME = 'Bunny Must Die! Chelsea and the 7 Devils'
ITEM_RECORDS = {r['location_name']: r for r in ITEMS}
GOALS = {
    0: ('(Bunny) Chelsea Mamanaju', 'Goal: Beat Bunny Must Die!'),
    1: ('(Chelsea) DeChronus', 'Goal: Beat Chelsea and the Seven Devils'),
}


class BunnyMustDieLocation(Location):
    game = GAME


class BunnyMustDieItem(Item):
    game = GAME


class BunnyMustDieWebWorld(WebWorld):
    tutorials = [Tutorial(
        'Setup Guide',
        'Install the world and client, create settings, host a game, and connect.',
        'English', 'setup_en.md', 'setup/en', ['Bunny Must Randomize'],
    )]


class BunnyMustDieWorld(World):
    """Pickup, weapon and boss logic with mode-scoped native item IDs."""
    game = GAME
    web = BunnyMustDieWebWorld()
    options_dataclass = BunnyMustDieOptions
    options: BunnyMustDieOptions
    topology_present = False  # Complete pickup predicates; no room topology.
    required_client_version = (0, 6, 3)
    item_name_to_id = {**{r['location_name']: r['ap_item_id'] for r in ITEMS}, **SYNTHETIC_ITEMS}
    location_name_to_id = {r['location_name']: r['location_id'] for r in LOCATIONS}
    item_name_groups = {
        'Bunny Yellow Powders': {r['location_name'] for r in ITEMS
                                if r['gamemode']==0 and 22 <= r['item_index'] <= 31},
        'Chelsea Golden Soul Beads': {r['location_name'] for r in ITEMS
                                    if r['gamemode']==1 and 22 <= r['item_index'] <= 31},
        'Bunny Weapons': {r['location_name'] for r in ITEMS if r['category']=='weapon'},
    }

    def active_modes(self):
        mode = self.options.bunny_chelsea_mode.value
        return (0, 1) if mode == 2 else (mode,)

    def active_locations(self):
        return [r for r in LOCATIONS if r['gamemode'] in self.active_modes()
                and (r['category'] == 'item'
                     or (r['category']=='boss' and self.options.boss_checks)
                     or (r['category']=='weapon' and self.effective_weapon_mode() != 0))]

    def effective_weapon_mode(self):
        return self.options.weapon_mode.value if 0 in self.active_modes() else 0

    def generate_early(self):
        if not hasattr(self, 'random_weapon_seed'):
            self.random_weapon_seed = str(self.random.getrandbits(64))
        invalid = [name for name in self.options.start_inventory.value
                   if name in ITEM_RECORDS and ITEM_RECORDS[name]['gamemode'] not in self.active_modes()]
        invalid.extend(name for name in self.options.start_inventory.value
                       if name in ITEM_RECORDS and ITEM_RECORDS[name]['category']=='weapon'
                       and self.effective_weapon_mode()!=1)
        if RANDOM_WEAPON in self.options.start_inventory.value and self.effective_weapon_mode()!=2:
            invalid.append(RANDOM_WEAPON)
        if invalid:
            raise ValueError(f'Bunny Must Die: starting items unavailable in selected campaign/weapon mode: {invalid}')

    def create_regions(self):
        menu = Region('Menu', self.player, self.multiworld)
        self.multiworld.regions.append(menu)
        regions = {}
        for mode in self.active_modes():
            label = 'Bunny' if mode == 0 else 'Chelsea'
            region = Region(f'{label} Campaign', self.player, self.multiworld)
            self.multiworld.regions.append(region)
            menu.connect(region, f'Begin {label} Campaign')
            regions[mode] = region
        for rec in self.active_locations():
            region = regions[rec['gamemode']]
            region.locations.append(BunnyMustDieLocation(
                self.player, rec['location_name'], rec['location_id'], region))
        # Logical events model final-boss access. The actual network client
        # must report CLIENT_GOAL only after the required boss(es) die.
        for mode in self.active_modes():
            region = regions[mode]
            _, goal = GOALS[mode]
            event = BunnyMustDieLocation(self.player, f'{goal} (event)', None, region)
            event.place_locked_item(BunnyMustDieItem(goal, ItemClassification.progression, None, self.player))
            region.locations.append(event)

    def create_items(self):
        records = [r for r in ITEMS if r['gamemode'] in self.active_modes() and r['category']=='item']
        pool = [self.create_item(r['location_name']) for r in records]
        if self.effective_weapon_mode()==1:
            pool.extend(self.create_item(r['location_name']) for r in ITEMS if r['category']=='weapon')
        surplus = len(self.active_locations()) - len(pool)
        pool.extend(self.create_item(self.get_filler_item_name()) for _ in range(surplus))
        self.multiworld.itempool.extend(pool)

    def set_rules(self):
        easy = self.options.logic_difficulty.value == 0
        for rec in self.active_locations():
            self.multiworld.get_location(rec['location_name'], self.player).access_rule = rule_for_record(rec, self.player, easy)
        for mode in self.active_modes():
            boss_name, goal_name = GOALS[mode]
            record = next(r for r in LOCATIONS if r['location_name'] == boss_name)
            self.multiworld.get_location(f'{goal_name} (event)', self.player).access_rule = rule_for_record(record, self.player, easy)
        goals = tuple(GOALS[mode][1] for mode in self.active_modes())
        self.multiworld.completion_condition[self.player] = lambda state: all(state.has(g, self.player) for g in goals)

    def create_item(self, name):
        if name in SYNTHETIC_ITEMS:
            classification = ItemClassification.useful if name==RANDOM_WEAPON else ItemClassification.filler
            return BunnyMustDieItem(name, classification, SYNTHETIC_ITEMS[name], self.player)
        if name not in ITEM_RECORDS:
            raise ValueError(f'Unknown Bunny Must Die item: {name}')
        rec = ITEM_RECORDS[name]
        iid, mode = rec['item_index'], rec['gamemode']
        required = (iid in (0,1,2,4,5,6,7,8) or 22 <= iid <= 31) if mode == 0 else (
            iid in (0,1,2,4,6,64,65,66,67) or 22 <= iid <= 31)
        classification = ItemClassification.progression if required else (
            ItemClassification.useful if rec['progression_hint'] != 'filler' or rec['category']=='weapon'
            else ItemClassification.filler)
        return BunnyMustDieItem(name, classification, rec['ap_item_id'], self.player)

    def get_filler_item_name(self):
        return RANDOM_WEAPON if self.effective_weapon_mode()==2 else NOTHING

    def fill_slot_data(self):
        weapon_mode = self.effective_weapon_mode()
        definitions = {}
        for r in ITEMS:
            if r['gamemode'] not in self.active_modes():
                continue
            if r['category']=='weapon' and weapon_mode!=1:
                continue
            definitions[str(r['ap_item_id'])] = {
                'kind': 'weapon' if r['category']=='weapon' else 'item',
                'gamemode': r['gamemode'], 'item_id': r['item_index'],
            }
        definitions[str(SYNTHETIC_ITEMS[NOTHING])] = {'kind':'nothing'}
        if weapon_mode==2:
            definitions[str(SYNTHETIC_ITEMS[RANDOM_WEAPON])] = {'kind':'random_weapon','gamemode':0}
        return {
            'bunny_chelsea_mode': self.options.bunny_chelsea_mode.value,
            'logic_difficulty': self.options.logic_difficulty.value,
            'easy_logic': self.options.logic_difficulty.value == 0,
            'weapon_mode': weapon_mode,
            'boss_checks': bool(self.options.boss_checks),
            'room_checks': False,
            'death_link': bool(self.options.death_link),
            'elixir_deathlink': bool(self.options.elixir_deathlink),
            'logic_version': '0.8.0',
            'weapon_checks': weapon_mode != 0,
            'weapon_keep_vanilla_grants': weapon_mode != 2,
            'weapon_duplicate_drops': weapon_mode != 0,
            'weapon_switching': weapon_mode == 1,
            'random_weapon_seed': self.random_weapon_seed,
            'random_weapon_policy': 'no_immediate_repeat_v2',
            'goal_location_ids': [self.location_name_to_id[GOALS[mode][0]] for mode in self.active_modes()],
            'item_id_to_game_item': definitions,
            'location_id_to_check': {
                str(r['location_id']): {
                    'kind':r['category'], 'gamemode':r['gamemode'],
                    'item_id': int(r['item_index']) if r['item_index'] is not None else None,
                    'boss_name': r['location_name'].split(') ',1)[1] if r['category']=='boss' else None,
                    'legacy_location_id':r['legacy_location_id'],
                } for r in self.active_locations()
            },
        }

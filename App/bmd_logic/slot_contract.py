"""Offline simulator's slot contract, validated against real APWorld output."""
from .data import ITEMS,LOCATIONS


def build(mode=2, difficulty=0, weapons=0, bosses=True, death=True, elixir=True, random_seed='0'):
    modes = {0,1} if mode==2 else {mode}
    weapons = 0 if mode==1 else weapons
    rows = [r for r in LOCATIONS if r['gamemode'] in modes
            and (r['category']!='weapon' or weapons!=0)
            and (r['category']!='boss' or bosses)]
    items = {str(r['ap_item_id']):{'kind':'weapon' if r['category']=='weapon' else 'item',
             'gamemode':r['gamemode'],'item_id':r['item_index']} for r in ITEMS
             if r['gamemode'] in modes and (r['category']!='weapon' or weapons==1)}
    items['1091'] = {'kind':'nothing'}
    if weapons==2:items['1090'] = {'kind':'random_weapon','gamemode':0}
    return {'bunny_chelsea_mode':mode,'logic_difficulty':difficulty,'easy_logic':difficulty==0,
            'weapon_mode':weapons,'boss_checks':bool(bosses),'room_checks':False,
            'death_link':bool(death),'elixir_deathlink':bool(elixir),'logic_version':'0.8.0',
            'weapon_checks':weapons!=0,'weapon_keep_vanilla_grants':weapons!=2,
            'weapon_duplicate_drops':weapons!=0,'weapon_switching':weapons==1,
            'random_weapon_seed':str(random_seed),'random_weapon_policy':'no_immediate_repeat_v2',
            'goal_location_ids':[1210] if mode==0 else [1224] if mode==1 else [1210,1224],
            'item_id_to_game_item':items,'location_id_to_check':{
                str(r['location_id']):{'kind':r['category'],'gamemode':r['gamemode'],
                'item_id':r['item_index'] if r['category']!='boss' else None,
                'boss_name':r['location_name'].split(') ',1)[1] if r['category']=='boss' else None,
                'legacy_location_id':r['legacy_location_id']} for r in rows}}

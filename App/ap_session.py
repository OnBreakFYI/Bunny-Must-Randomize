"""Seed/slot isolation and receipt-index recovery for the BMD 0.8.0 contract."""
import hashlib
import json
import os
import time
from pathlib import Path
from bmd_logic.data import ITEMS, LOCATIONS
from bmd_logic.client_rewards import RewardJournal, REGULAR_WEAPONS, WEAPON_NAMES


class StateRecoveryError(ValueError):
    def __init__(self, message, path):
        super().__init__(message)
        self.session_directory = Path(path).parent


def atomic_json(path, data, backup=False):
    path = Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    text = json.dumps(data,indent=2,ensure_ascii=False)
    # Keep a second complete copy of the new state before committing the primary.
    # It is only consulted when the primary is unreadable/invalid.
    for target in ([path.with_name(path.name+'.bak'),path] if backup else [path]):
        tmp = target.with_name(target.name+'.tmp')
        try:
            with tmp.open('w',encoding='utf-8') as f:
                f.write(text); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,target)
        finally:
            tmp.unlink(missing_ok=True)


def read_json_state(path, validate):
    path = Path(path)
    errors = []
    for candidate in (path,path.with_name(path.name+'.bak')):
        try:
            data = json.loads(candidate.read_text(encoding='utf-8'))
            if not isinstance(data,dict):raise ValueError('State is not an object.')
            validate(data)
            return data, candidate != path
        except (OSError, ValueError, KeyError, TypeError) as exc:errors.append(exc)
    raise StateRecoveryError(f'Cannot recover {path.name} from either saved copy. Keep this session folder and '
                     f'its .bak file; do not delete them or start a replacement run. '
                     f'Use Help > Export diagnostics for troubleshooting. Folder: {path.parent}\n{errors[0]}',path)


def validate_slot(data):
    if data.get('logic_version')!='0.8.0':
        raise ValueError('This seed uses an unsupported Bunny Must Die format. Install the matching client '
                         'for this seed, or generate a new seed with the bundled APWorld. '
                         'Updating the installed APWorld cannot change an existing seed.')
    for key, valid in [('bunny_chelsea_mode',range(3)),('weapon_mode',range(3)),('logic_difficulty',range(2))]:
        if data.get(key) not in valid: raise ValueError(f'Unsupported {key}.')
    mode,wm = data['bunny_chelsea_mode'],data['weapon_mode']
    modes = {0,1} if mode==2 else {mode}
    if mode==1 and wm: raise ValueError('Chelsea-only slots cannot enable Bunny weapons.')
    expected = {str(r['location_id']):r for r in LOCATIONS if r['gamemode'] in modes
                and (r['category']!='weapon' or wm!=0)
                and (r['category']!='boss' or data.get('boss_checks'))}
    definitions = data.get('location_id_to_check',{})
    if set(definitions)!=set(expected): raise ValueError('This seed has different Bunny Must Die checks. '
        'Use the client supplied with its APWorld, or generate a new seed with the bundled world. Keep existing saves.')
    for lid,r in expected.items():
        d = definitions[lid]
        if (d.get('kind'),d.get('gamemode'),d.get('item_id'),d.get('legacy_location_id')) != (
            r['category'],r['gamemode'],r['item_index'] if r['category']!='boss' else None,r['legacy_location_id']):
            raise ValueError(f'Wrong native identity for location {lid}.')
    items = {str(r['ap_item_id']):{'kind':'weapon' if r['category']=='weapon' else 'item',
             'gamemode':r['gamemode'],'item_id':r['item_index']} for r in ITEMS
             if r['gamemode'] in modes and (r['category']!='weapon' or wm==1)}
    if wm==2: items['1090']={'kind':'random_weapon','gamemode':0}
    items['1091']={'kind':'nothing'}
    # Nothing is defined even when the generated pool has no filler copies.
    if data.get('item_id_to_game_item') != items:
        raise ValueError('This seed has different Bunny Must Die item IDs. Use the client supplied with its APWorld, '
                         'or generate a new seed with the bundled world. Keep existing saves.')
    goals = ([1210] if mode==0 else [1224] if mode==1 else [1210,1224])
    if data.get('goal_location_ids')!=goals: raise ValueError('Unsupported completion goal.')
    if wm==2 and data.get('random_weapon_policy') not in ('first_five_unique_then_repeat_v1','no_immediate_repeat_v2'):
        raise ValueError('Unsupported random weapon policy.')
    # Old seed policy labels remain accepted; already journaled plans never change.
    return expected


def session_directory(root, identity):
    digest = hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()[:24]
    return Path(root)/digest


class NetworkSession:
    def __init__(self, root, packet):
        self.slot_data = packet['slot_data']; self.rows = validate_slot(self.slot_data)
        self.identity = {'seed':packet['seed_name'],'team':packet['team'],'slot':packet['slot']}
        self.directory = session_directory(root,self.identity); self.directory.mkdir(parents=True,exist_ok=True)
        path = self.directory/'ap_state.json'
        self.recovered_from_backup = False
        if path.exists() or path.with_name(path.name+'.bak').exists():
            # Corrupt state must not silently reset consumable/receipt history.
            def valid(state):
                if state.get('identity')!=self.identity: raise ValueError('Wrong saved seed/slot identity.')
                if state.get('slot_data')!=self.slot_data: raise ValueError('Seed/slot data changed; session refused.')
                for key in ('checked_locations','received_items','announced_receives','completed_bosses','encountered_bosses'):
                    if not isinstance(state[key],list):raise ValueError('Invalid session '+key)
                if 'physical_item_locations' in state:
                    locations=state['physical_item_locations']
                    if (not isinstance(locations,list) or any(type(i) is not int or str(i) not in self.rows
                            or self.rows[str(i)]['category']!='item' for i in locations)
                            or len(locations)!=len(set(locations))):
                        raise ValueError('Invalid physical item collection history.')
                journal = RewardJournal(self.slot_data.get('random_weapon_seed','0'),
                    f"{packet['seed_name']}:{packet['team']}:{packet['slot']}",state.get('reward_journal'))
                for rec in journal.receipts.values():
                    definition=self.slot_data['item_id_to_game_item'].get(str(rec['item_code']))
                    if definition is None:raise ValueError('Saved receipt has an unknown item.')
                    if definition['kind']=='random_weapon':
                        if not rec['random_weapon'] or rec['action']['kind']!='weapon':raise ValueError('Invalid saved random plan.')
                    elif rec['random_weapon'] or rec['action']!=definition:raise ValueError('Saved native item plan changed.')
                sources=set()
                for rec in state['received_items']:
                    if isinstance(rec,dict) and rec.get('manual') and 'kind' not in rec:
                        rec['kind'] = 'weapon' if rec.get('gamemode')==0 and 32<=rec.get('item_id',-1)<=36 else 'item'
                    if not isinstance(rec,dict) or not {'source_key','gamemode','item_id','item_name','kind'} <= rec.keys():raise ValueError('Invalid saved receipt.')
                    if not isinstance(rec['source_key'],str) or rec['source_key'] in sources:raise ValueError('Duplicate or invalid receipt source.')
                    sources.add(rec['source_key'])
                    if 'receive_index' in rec:
                        index=rec['receive_index'];planned=journal.receipts.get(str(index))
                        if type(index) is not int or planned is None:raise ValueError('Receipt journal is incomplete.')
                        action=planned['action']
                        expected=(action['kind'],action.get('gamemode',-1),action.get('item_id',-1))
                        if (rec['kind'],rec['gamemode'],rec['item_id'])!=expected or rec['source_key']!=f'network:{index}' or rec.get('item_code',planned['item_code'])!=planned['item_code']:
                            raise ValueError('Saved receipt differs from its reward plan.')
                        if type(rec.get('applied_once')) is not bool or rec['applied_once']!=planned['applied']:
                            raise ValueError('Saved receipt commit history differs from its journal.')
            self.state,self.recovered_from_backup = read_json_state(path,valid)
        else:
            self.state = {'identity':self.identity,'slot_data':self.slot_data,'checked_locations':[],
                          'received_items':[],'announced_receives':[], 'completed_bosses':[],
                          'encountered_bosses':[], 'physical_item_locations':[],
                          'collection_history_origin':'physical_pickups'}
        self.imported_collection_history='physical_item_locations' not in self.state
        if self.imported_collection_history:
            # Old journals have no reliable touch/release distinction. Import
            # their saved baseline once; future server check updates never add.
            self.state['physical_item_locations']=sorted(i for i in self.state['checked_locations']
                if str(i) in self.rows and self.rows[str(i)]['category']=='item')
            self.state['collection_history_origin']='legacy_checks'
        self.journal = RewardJournal(self.slot_data.get('random_weapon_seed','0'),
            f"{packet['seed_name']}:{packet['team']}:{packet['slot']}",self.state.get('reward_journal'))
        self.weapon_pool = REGULAR_WEAPONS
        self.merge_checks(packet.get('checked_locations',[]))
    def save(self):
        self.needs_save = True
        self.state['reward_journal'] = self.journal.export()
        atomic_json(self.directory/'ap_state.json',self.state,backup=True)
        self.needs_save = False
    def map_collected_locations(self):
        """Map completion follows durable checks and independent offline touches."""
        ids=set(self.state.get('checked_locations',[]))|set(self.state.get('physical_item_locations',[]))
        return {int(i) for i in ids if str(i) in self.rows and self.rows[str(i)]['category']=='item'}
    def merge_checks(self, ids):
        self.state['checked_locations'] = sorted(set(self.state.get('checked_locations',[])) |
            {int(i) for i in ids if str(i) in self.rows})
        self.save()
    def receive(self, packet):
        start = int(packet['index']); records = self.journal.receipts
        if start > len(records): return False  # Request Sync for missing prefix.
        for index,item in enumerate(packet['items'],start):
            code = int(item['item']); new_receipt = str(index) not in self.journal.receipts
            action = self.journal.prepare(index,code,self.slot_data['item_id_to_game_item'],self.weapon_pool)
            # Save the random plan BEFORE recording/applying it to game memory.
            if new_receipt:self.save()
            source = f'network:{index}'
            if not any(r['source_key']==source for r in self.state['received_items']):
                gm,iid = action.get('gamemode',-1),action.get('item_id',-1)
                name = 'You got nothing!' if action['kind']=='nothing' else WEAPON_NAMES[iid] if action['kind']=='weapon' else next(
                    r['location_name'] for r in ITEMS if r['gamemode']==gm and r['item_index']==iid)
                self.state['received_items'].append({'source_key':source,'receive_index':index,
                    'kind':action['kind'],'gamemode':gm,'item_id':iid,'item_name':name,'applied_once':False,
                    'sender':int(item.get('player',0)), 'location':int(item.get('location',-1)),
                    'item_code':code, 'received_at':float(packet.get('_received_at',time.time()))})
                self.save()
        return True

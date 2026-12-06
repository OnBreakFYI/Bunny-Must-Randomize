"""Seeded, local Boss Rush. A dedicated runtime holds the mode’s native slots."""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import queue
import random
import shutil
import struct
import tkinter as tk
from tkinter import ttk, messagebox
from launcher_widgets import seed_row, option_row, status_line
from uuid import uuid4

from ap_session import atomic_json
from native_saves import SAVE, PREVIOUS_MODE_FILES, migrate_shared_file, copy_save
from entrance_catalog import build_catalog, landing
from entrance_world import route_landing as bunny_landing
from chelsea_world import route_landing as chelsea_landing
from game_map_assets import crypt_room
from game_notifications import encode_notice
import native_ap
import native_entrances
from rush_code import CODE, SYMBOLS

STATE=native_entrances.STATE
ROW=struct.Struct('<6I8B3Bx')
catalog=lru_cache(maxsize=1)(build_catalog)


def destination(gm,room,side):
    rooms,ports=catalog()
    doors=[p for p in ports if (p['gamemode'],p['room'],p['direction'])==(gm,room,side)]
    door=next((p for p in doors if not p['arrival_only']),doors[0])
    dest=(chelsea_landing if gm else bunny_landing)(door)
    return [room,dest['code'],dest['world_x'],dest['world_y']]


def make_schedule(core,seed,easy,shuffle):
    games=[]
    for gm in (0,1):
        rooms=sorted(core.BOSS_ROOMS[gm]-{82})
        if shuffle:
            random.Random(f'rush-order-v1/{gm}/{seed}').shuffle(rooms)
        if gm:rooms.append(82)
        rounds=[]
        for index,room in enumerate(rooms):
            rng=random.Random(f'rush-reward-v1/{gm}/{index}/{seed}')
            pool=list(range(8)) if gm else [0,1,2,3]+([] if easy else [8])
            rng.shuffle(pool)
            if gm:
                # Filter after shuffling to preserve the seed's other reward rolls.
                pool=[item for item in pool if item in (0,1,4,6)]
            side='Right' if room in (5,65,69) or (gm and room in (29,30)) else 'Left'
            name=core.BOSS_NAMES[gm,room]
            if (gm,room)==(1,79):
                name,actor='Bunny Honeywhite',core.BUNNY_HONEYWHITE_TYPE
            else:
                actor=core.BOSS_META[gm,room][1]
            mask=next((1<<i for i,n in core.BOSS_FLAG_NAMES[gm].items() if n==name),0)
            if not mask and (gm,room)!=(1,82):raise ValueError(f'Missing defeat flag for {name}')
            weapon_count=5 if gm else 4
            rounds.append(dict(arena=destination(gm,room,side),name=name,actor=actor,mask=mask,
                               ordinary=pool,consumable=bool(rng.getrandbits(1)),weapon=rng.randrange(weapon_count)))
            primary=rounds[-1]['weapon']
            rounds[-1]['backup_weapon']=rng.choice([w for w in range(weapon_count) if w!=primary])
        games.append(rounds)
    return dict(seed=seed,easy=easy,shuffle=shuffle,home=[destination(g,0,'Left') for g in (0,1)],campaigns=games)


def pack_schedule(plan,attempt):
    signature=int.from_bytes(hashlib.sha256(attempt.encode()).digest()[:4],'little') or 1
    data=bytearray(struct.pack('<4I',signature,2 if plan['easy'] else 1,*map(len,plan['campaigns'])))
    for home in plan['home']:data.extend(struct.pack('<4i',*home))
    for rounds in plan['campaigns']:
        if len(rounds)>15:raise ValueError('Native save ledger holds at most 15 rounds.')
        for row in rounds:
            pool=row['ordinary']+[255]*(8-len(row['ordinary']))
            data.extend(ROW.pack(*row['arena'],row['mask'],row['actor'],*pool,row['consumable'],row['weapon'],row['backup_weapon']))
        data.extend(bytes(ROW.size*(16-len(rounds))))
    goal=landing(catalog()[0][0,82],dict(gamemode=0,room=82,direction='Left',arrival=[80,384]))
    data.extend(struct.pack('<4i',82,goal['code'],goal['world_x'],goal['world_y']))
    return bytes(data)


def edit_room(data,number,easy):
    raw=bytearray(crypt_room(data,number))
    w,h=struct.unpack_from('<2I',raw,4)
    start=128+w*h*4
    objects=list(struct.iter_unpack('<4I',raw[start:start+120*16]))
    if number in (0,88):
        (anchor,)=[(x,y) for kind,x,y,v in objects if kind==3]
        if number==88:
            anchor=(anchor[0]+4*32,anchor[1]+32)
            # These two floor switches are tiles, separate from the object list.
            # Use the switch-free terrain from the same cells in Bunny's hub.
            for column,terrain in ((3,0x1c6d8),(7,0x184d7)):
                pos=128+4*(10*w+column)
                if struct.unpack_from('<I',raw,pos)[0]&511!=39:
                    raise ValueError('Unexpected Chelsea starting room switch tile')
                struct.pack_into('<I',raw,pos,terrain)
        kept=[obj for obj in objects if easy and obj[0]==11]
        kept.extend((3,anchor[0]-(3-i)*64,anchor[1],100+i) for i in range(4))
        objects=kept+[(0,0,0,0)]*(120-len(kept))
        ceiling=raw[128:132]
        for pos in range(128,start,4):
            if struct.unpack_from('<I',raw,pos)[0]&511==8:raw[pos:pos+4]=ceiling
    else:
        for i,(kind,x,y,value) in enumerate(objects):
            if kind in (3,11):objects[i]=(0,0,0,0)
            elif kind==10 and value:objects[i]=(10,x,y,0)
    for i,obj in enumerate(objects):struct.pack_into('<4I',raw,start+16*i,*obj)
    return crypt_room(raw,number)


def configure(exe,plan,attempt,lost,profiles=None):
    native_ap.configure(exe,0)
    native_entrances.configure(exe,rush=True)
    data=bytearray(exe.read_bytes())
    pe=struct.unpack_from('<I',data,60)[0]
    table=pe+24+struct.unpack_from('<H',data,pe+20)[0]
    sections=[struct.unpack_from('<IIII',data,table+i*40+8) for i in range(struct.unpack_from('<H',data,pe+6)[0])]
    def put(address,value,expected=None):
        for _,rva,n,file_offset in sections:
            rel=address-0x400000-rva
            if 0<=rel and rel+len(value)<=n:
                off=file_offset+rel
                if expected is not None and data[off:off+len(expected)]!=expected:
                    raise ValueError(f'Unexpected Boss Rush instruction at {address:#x}')
                data[off:off+len(value)]=value
                return
        raise ValueError(f'Unknown Boss Rush section at {address:#x}')
    def hook(address,symbol,expected,call=False):
        original=bytes.fromhex(expected) if isinstance(expected,str) else expected
        value=bytes([0xe8 if call else 0xe9])+struct.pack('<i',SYMBOLS[symbol]-address-5)
        put(address,value+bytes([0x90])*(len(original)-5),original)
    # Boss Rush keeps its own maps, but all local modes use Data/Runtime for
    # saves and display preferences. Steam continues to use the bare shared key.
    save_path=STATE+15360
    ini_path=save_path+128
    put(save_path,('../../Runtime/'+SAVE+'\0').encode('utf-16le'))
    put(ini_path,'../../Runtime/bunny.ini\0'.encode('utf-16le'))
    for operand in (0x44f8e0,0x44f8f3,0x44fc29):
        put(operand,struct.pack('<I',save_path),struct.pack('<I',0x64368c))
    original=b'\x68'+struct.pack('<I',0x642a64)
    text=data[0x400:0x1ca200]
    if text.count(original)!=124:raise ValueError('Unexpected Bunny INI references')
    data[0x400:0x1ca200]=text.replace(original,b'\x68'+struct.pack('<I',ini_path))
    if len(CODE)>8192:raise ValueError('Boss Rush code exceeds its section')
    put(STATE+16384,CODE)
    put(native_ap.MAP_MODE_ADDR,bytes(4))
    put(STATE+4096,pack_schedule(plan,attempt))
    for key,words in (profiles or {}).items():
        index=int(key)
        if not 0<=index<16 or len(words)!=11:
            raise ValueError('Invalid Boss Rush progress record')
        put(STATE+2048+44*index,struct.pack('<11I',*words))
    put(STATE+512,struct.pack('<I',lost))
    choices='two rewards' if plan['easy'] else 'one reward'
    put(STATE+8192,encode_notice(f'Choose {choices}. Go right to fight.'))
    put(STATE+8960,encode_notice('Boss Rush complete! You defeated every boss.'))
    # Chelsea's Selene and Baron otherwise remove themselves until a story pickup is owned.
    for addr,skip in [(0x41d7fc,0x1a),(0x419606,0x2d)]:put(addr,bytes([0xeb,skip]),bytes([0x74,skip]))
    put(STATE+6144,encode_notice('Hitless victory! You can pick an extra item.'))
    hook(0x429578,'save_actor','e8e3a4ffff',True)
    hook(0x440b86,'simulation_tick','e855c2ffff',True)
    hook(0x42a204,'frame','e837690100',True)
    hook(0x42a11b,'before_menu','e8609b0000',True)
    hook(0x42a140,'load_start','89148de8caf600')
    hook(native_entrances.COMMIT_SITE,'commit',native_ap._jump(native_entrances.COMMIT_SITE,native_entrances.CODE_ADDR,7))
    hook(0x424510,'shutter',native_ap._jump(0x424510,native_entrances.CODE_ADDR+2048,7))
    hook(0x4249d0,'offer','8b04bd880cf700')
    hook(0x424c87,'take',native_ap._jump(0x424c87,0x3179000+512))
    hook(0x426aaf,'draw_offer','83f83f7e08')
    hook(0x424acc,'stationary','7e0583fd12')
    hook(0x44bcfe,'attack','8b34b5486af700')
    exe.write_bytes(data)


def prepare(core,game,folder,plan,attempt,lost,profiles=None):
    valid,reason=core.validate_game_folder(game)
    if not valid:raise ValueError(reason)
    maps=folder/'bmddat'
    maps.mkdir(parents=True,exist_ok=True)
    for name in core.REQUIRED_GAME_FILES+core.OPTIONAL_GAME_FILES:
        src,dst=game/name,folder/name
        if not src.exists() or name=='bunnymustdie.exe' or dst.exists():continue
        if name.endswith('.dat'):
            try:
                os.link(src,dst)
                continue
            except OSError:pass
        shutil.copy2(src,dst)
    for path in core.MAP_TEMPLATE_DIR.glob('map*.dat'):
        (maps/path.name).write_bytes(edit_room(path.read_bytes(),int(path.stem[3:]),plan['easy']))
    stage=folder/'bunnymustdie_rush.tmp'
    exe=folder/'bunnymustdie_rush.exe'
    shutil.copy2(game/'bunnymustdie.exe',stage)
    core.patch_runtime_exe(stage,'Boss Rush')
    core.set_native_session_hooks(True,stage)
    configure(stage,plan,attempt,lost,profiles)
    stage.replace(exe)
    atomic_json(folder/'schedule.json',plan)
    return exe


class BossRushMixin:
    def _build_rush_ui(self,book):
        page=ttk.Frame(book)
        book.add(page,text='Boss Rush')
        self.rush_root=self.core.BASE_DIR/'Boss_Rush'
        config=self.rush_root/'settings.json'
        settings=json.loads(config.read_text()) if config.exists() else {}
        self.rush_seed=tk.StringVar(value=settings.get('seed',self.seed.get()))
        self.rush_easy=tk.StringVar(value=settings.get('difficulty','Easy'))
        self.rush_shuffle=tk.BooleanVar(value=settings.get('shuffle',False))
        self.rush_status=tk.StringVar(value='Choose a seed and select Start / Resume.')
        self.rush_pending=None
        opts=ttk.LabelFrame(page,text='Boss Rush')
        opts.pack(fill='x',padx=12,pady=(8,4))
        seed_row(opts,self.rush_seed,self._random_rush_seed)
        options=ttk.Frame(opts)
        options.pack(fill='x',padx=12,pady=4)
        difficulty=ttk.Combobox(options,textvariable=self.rush_easy,values=('Easy','Hard'),state='readonly',width=18)
        difficulty_help=tk.StringVar(master=page)
        def describe_difficulty(*args):
            difficulty_help.set('Choose two rewards per round. The hub has a save point. Bunny starts with Gears to the Past. Chelsea starts with Ladder.'
                                if self.rush_easy.get()=='Easy' else
                                'Choose one reward per round. The hub has no save point.')
        self.rush_easy.trace_add('write',describe_difficulty)
        describe_difficulty()
        option_row(options,0,'Difficulty',difficulty,variable=difficulty_help)
        shuffle=ttk.Checkbutton(options,text='Randomize',variable=self.rush_shuffle)
        option_row(options,1,'Boss order',shuffle,'Shuffle the encounters. DeChronus stays last for Chelsea.')
        bar=ttk.Frame(opts)
        bar.pack(anchor='w',padx=12,pady=(4,8))
        ttk.Button(bar,text='Start / Resume',command=self._launch_rush).pack(side='left')
        ttk.Button(bar,text='Queue New Game',command=self._queue_rush).pack(side='left',padx=(8,0))
        ttk.Label(opts,text='Rewards from left to right: item, health, time or mana, and weapon (attack for Chelsea). Walk right to fight.\n'
                            'A hitless victory adds one pick to the next shop. Queue New Game starts at the next doorway or when you select a file.',
                  wraplength=860,justify='left').pack(fill='x',padx=12,pady=(0,8))
        weapons=ttk.LabelFrame(page,text='Bunny Weapon Unlocks')
        weapons.pack(fill='x',padx=12,pady=(8,4))
        self.rush_weapon_view=tk.IntVar(value=0)
        self.rush_weapon_commands=queue.SimpleQueue()
        buttons=[]
        for wid in range(5):
            button=ttk.Button(weapons,text=self.core.BUNNY_WEAPON_MODES[wid],
                              command=lambda w=wid:self.rush_weapon_commands.put(self.rush_weapon_view.get()|(w<<4)))
            button.pack(side='left',padx=(8,0),pady=8)
            button.state(['disabled'])
            buttons.append(button)
        def update_weapons(*_):
            mask=self.rush_weapon_view.get()&15
            for wid,button in enumerate(buttons):
                button.state(['!disabled'] if mask&(1<<wid) else ['disabled'])
        self.rush_weapon_view.trace_add('write',update_weapons)
        status_line(page,self.rush_status)

    def _random_rush_seed(self):
        self.rush_seed.set(str(random.randint(1,2_147_483_647)))

    def _rush_settings(self):
        seed=self.rush_seed.get().strip()
        if not seed:raise ValueError('Enter a Boss Rush seed.')
        return dict(seed=seed,difficulty=self.rush_easy.get(),shuffle=self.rush_shuffle.get())

    def _queue_rush(self):
        try:
            if self.session_kind!='rush' or not self.session_process or self.session_process.poll() is not None:
                raise ValueError('Launch Boss Rush before queuing a seed.')
            if self.rush_pending is not None:raise ValueError('A new run is already queued.')
            settings=self._rush_settings()
            attempt=uuid4().hex
            plan=make_schedule(self.core,settings['seed'],settings['difficulty']=='Easy',settings['shuffle'])
            self.rush_status.set('Preparing the queued run…')
            self.rush_pending=(settings,attempt,plan)
        except Exception as exc:messagebox.showerror('Boss Rush',str(exc))

    def _rush_pointer(self,settings):
        key=hashlib.sha256(json.dumps(settings,sort_keys=True).encode()).hexdigest()[:24]
        return self.rush_root/key/'current.json'

    def _launch_rush(self):
        try:
            self._assert_no_game_running()
            if self.session_thread and self.session_thread.is_alive():raise ValueError('The previous game is closing.')
            settings=self._rush_settings()
            pointer=self._rush_pointer(settings)
            config=self.rush_root/'settings.json'
            resume=config.exists() and json.loads(config.read_text())==settings and pointer.exists()
            attempt=json.loads(pointer.read_text())['attempt'] if resume else uuid4().hex
            if len(attempt)!=32 or any(c not in '0123456789abcdef' for c in attempt):raise ValueError('Invalid attempt ID')
            folder=pointer.parent/attempt
            record=json.loads((folder/'attempt.json').read_text()) if (folder/'attempt.json').exists() else dict(lost=0,won=0)
            if settings['difficulty']=='Hard' and record['lost']:
                attempt=uuid4().hex
                folder=pointer.parent/attempt
                record=dict(lost=0,won=0)
            if settings['difficulty']=='Easy':record['lost']=0
            journal=folder/'attempt.json'
            game=self.game_path()
            from game_map_assets import prepare_room_files
            prepare_room_files(game,self.core.MAP_TEMPLATE_DIR)
            plan=make_schedule(self.core,settings['seed'],settings['difficulty']=='Easy',settings['shuffle'])
            runtime=self.rush_root/'Runtime'
            exe=prepare(self.core,game,runtime,plan,attempt,record['lost'],record.get('profiles'))
            shared=self.core.RUNTIME_DIR
            shared.mkdir(parents=True,exist_ok=True)
            migrate_shared_file(shared,runtime/PREVIOUS_MODE_FILES['Boss Rush'],runtime/SAVE,folder/SAVE)
            if not (shared/'bunny.ini').exists() and (runtime/'bunny.ini').is_file():
                copy_save(runtime/'bunny.ini',shared/'bunny.ini')
            folder.mkdir(parents=True,exist_ok=True)
            atomic_json(journal,record)
            proc=native_ap.launch_protected_game(exe,'Boss Rush')
            try:
                atomic_json(pointer,dict(attempt=attempt))
                atomic_json(self.rush_root/'settings.json',settings)
                self.rush_record,self.rush_journal,self.rush_plan=record,journal,plan
                self.rush_pending=None
                self.rush_last_label=''
                self.rush_last_view=-1
                self.rush_revision=0
                self.rush_weapon_commands=queue.SimpleQueue()
                self.rush_status.set('Select a Bunny or Chelsea file in the game.')
                self._start_session_monitor(proc,'rush')
            except Exception:
                proc.terminate()
                raise

        except Exception as exc:messagebox.showerror('Boss Rush',str(exc))

    def _rush_poll(self,mem,proc):
        if mem.read_u32(STATE)!=native_entrances.SIGNATURE:raise ValueError('Missing Boss Rush runtime signature')
        if self.rush_pending is not None:
            settings,attempt,plan=self.rush_pending
            signal=mem.read_u32(STATE+536)
            if signal==0:
                if plan['easy']!=self.rush_plan['easy']:
                    for n in (0,88):
                        filename=f'map{n:03}.dat'
                        path=self.rush_root/'Runtime'/'bmddat'/filename
                        stage=path.with_suffix('.tmp')
                        stage.write_bytes(edit_room((self.core.MAP_TEMPLATE_DIR/filename).read_bytes(),n,plan['easy']))
                        stage.replace(path)
                choices='two rewards' if plan['easy'] else 'one reward'
                mem.write_bytes(STATE+8192,encode_notice(f'Choose {choices}. Go right to fight.'))
                mem.write_bytes(STATE+12288,pack_schedule(plan,attempt))
                mem.write_u32(STATE+536,1)
                self._set_ui_var(self.rush_status,'New game queued. Cross a doorway or select a file from the game menu.')
            elif signal==2:
                pointer=self._rush_pointer(settings)
                self.rush_journal=pointer.parent/attempt/'attempt.json'
                self.rush_record=dict(lost=0,won=0)
                atomic_json(self.rush_journal,self.rush_record)
                atomic_json(pointer,dict(attempt=attempt))
                atomic_json(self.rush_root/'settings.json',settings)
                atomic_json(self.rush_root/'Runtime'/'schedule.json',plan)
                self.rush_plan=plan
                self.rush_last_label=''
                mem.write_u32(STATE+536,0)
                self.rush_pending=None
        self._sync_rush_rewards(mem)
        active=mem.read_u32(STATE+540)
        lost,won=mem.read_u32(STATE+512),mem.read_u32(STATE+516)
        record=dict(self.rush_record,lost=lost|self.rush_record['lost'],won=won|self.rush_record['won'])
        if record!=self.rush_record:
            atomic_json(self.rush_journal,record)
            self.rush_record=record
        if active not in (1,2):return
        gm=active-1
        name=('Bunny','Chelsea')[gm]
        if lost&(1<<gm):
            self._set_ui_var(self.rush_status,f'{name} died. Use Start / Resume to retry.')
            proc.terminate()
            return
        rounds=self.rush_plan['campaigns'][gm]
        r=mem.read_u32(STATE+548)
        if r==len(rounds):label=f'{name} cleared Boss Rush!'
        elif r<len(rounds):label=f"{name} · Round {r+1} of {len(rounds)} · {rounds[r]['name']}"
        else:return
        if self.rush_pending is None and label!=self.rush_last_label:
            self._set_ui_var(self.rush_status,label)
            self.rush_last_label=label

    def _sync_rush_rewards(self,mem):
        view=mem.read_u32(STATE+616)
        if self.rush_pending is not None:view=0
        if view!=self.rush_last_view:
            self._set_ui_var(self.rush_weapon_view,view)
            self.rush_last_view=view
        try:command=self.rush_weapon_commands.get_nowait()
        except queue.Empty:command=0
        if view and (command&~0x70)==view:
            mem.write_u32(STATE+620,command)
        if self.rush_pending is not None or not self.rush_plan['easy']:return
        revision=mem.read_u32(STATE+628)
        if revision==self.rush_revision or revision&1:return
        profiles={}
        signature=mem.read_u32(STATE+4096)
        for index in range(16):
            addr=STATE+2048+44*index
            if mem.read_u32(addr)==signature:
                profiles[str(index)]=[mem.read_u32(addr+4*i) for i in range(11)]
        if mem.read_u32(STATE+628)!=revision:return
        record=dict(self.rush_record,profiles=profiles)
        atomic_json(self.rush_journal,record)
        self.rush_record=record
        self.rush_revision=revision

    def _initialize_native_map(self,mem,kind):
        if kind!='rush':super()._initialize_native_map(mem,kind)

    def _is_network_game(self):
        return getattr(self,'session_kind',None)!='rush' and super()._is_network_game()

    def _session_ended(self):
        if self.session_kind=='rush':self._set_ui_var(self.rush_weapon_view,0)
        else:super()._session_ended()

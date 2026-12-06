"""Real server/session integration layered over the working native game monitor."""
import json
import collections
import queue
import sys
import threading
import time
import uuid
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from ap_transport import APConnection
from ap_session import NetworkSession
from native_ap import configure, WEAPON_MODE_ADDR, WEAPON_UNLOCK_MASK_ADDR
import native_ap
import yaml_config
from ap_names import Names, display_item, GAME
import game_notifications
from player_ui import PlayerUIMixin
from bmd_logic.data import LOCATIONS
from bmd_logic.client_rewards import REGULAR_WEAPONS, ALL_WEAPONS
from tracking_health import TrackingFailure
from ap_hints import hint_locations


class NetworkMixin(PlayerUIMixin):
    def _build_ui(self):
        self.core = sys.modules[type(self).__module__]
        cfg = self.core.load_config()
        self.network = None; self.network_session = None; self.network_verified = False
        self.ap_lock = threading.RLock(); self.pending_death = None
        self._ensure_protocol_state()
        self.console_input = tk.StringVar(value="")
        self.client_uuid = cfg.get('client_uuid',str(uuid.uuid4()))
        self.server_address = tk.StringVar(value=cfg.get('server_address',''))
        self.slot_name = tk.StringVar(value=cfg.get('slot_name',''))
        self.slot_password = tk.StringVar(value='')
        self.ap_attempted = False
        self.network_status = tk.StringVar(value='Disconnected.')
        self.session_overview = tk.StringVar(value='Connect to load session settings.')
        self.progress_overview = tk.StringVar(value='No pending rewards.')
        self.enable_cheats = tk.BooleanVar(value=bool(cfg.get('enable_cheats',False)))
        self.admin_weapons = tk.BooleanVar(value=bool(cfg.get('admin_weapons',False)))
        self.admin_weapon_rolls = False
        self.death_link = tk.BooleanVar(value=True)
        self.outgoing_death_times = set()
        self.session_player_name = self.slot_name.get()
        self._init_yaml_controls(cfg)
        super()._build_ui()
        self.after(100,self._poll_network)

    def _build_network_ui(self, notebook):
        page = ttk.Frame(notebook); notebook.add(page,text='Archipelago')
        left = ttk.Frame(page,width=420); left.pack(side='left',fill='y',padx=(12,6),pady=8)
        left.pack_propagate(False)
        right = ttk.LabelFrame(page,text='Archipelago console');right.pack(side='left',fill='both',expand=True,padx=(6,12),pady=8)
        box = ttk.LabelFrame(left,text='Connect to Archipelago'); box.pack(fill='x',pady=(0,8))
        for label,var,secret in [('Server (host:port)',self.server_address,False),('Slot name',self.slot_name,False),('Password',self.slot_password,True)]:
            row = ttk.Frame(box); row.pack(fill='x',padx=10,pady=2)
            ttk.Label(row,text=label,width=17).pack(side='left')
            ttk.Entry(row,textvariable=var,width=24,show='*' if secret else '').pack(side='left',fill='x',expand=True)
        row = ttk.Frame(box); row.pack(fill='x',padx=10,pady=4)
        ttk.Button(row,text='Connect',command=self.connect_ap).pack(side='left')
        ttk.Button(row,text='Disconnect',command=self.disconnect_ap).pack(side='left',padx=8)
        ttk.Button(row,text='Launch Archipelago Game',command=self.play_network).pack(side='left')
        info = ttk.LabelFrame(left,text='Current session'); info.pack(fill='x',pady=(0,4))
        ttk.Label(info,textvariable=self.session_overview,wraplength=385,justify='left').pack(fill='x',padx=10,pady=3)
        ttk.Label(info,textvariable=self.progress_overview,wraplength=385,justify='left').pack(fill='x',padx=10,pady=(0,4))
        toggles = ttk.LabelFrame(left,text='DeathLink'); toggles.pack(fill='x',pady=(0,8))
        row=ttk.Frame(toggles);row.pack(fill='x',padx=10,pady=3)
        ttk.Checkbutton(row,text='Enable DeathLink',variable=self.death_link,command=self.update_deathlink).pack(side='left')
        ttk.Checkbutton(row,text='Chelsea Elixir revivals',variable=self.elixir_deathlink,command=self.update_deathlink).pack(side='left',padx=8)
        ttk.Checkbutton(left,text='Enable Cheats',variable=self.enable_cheats,command=self.update_cheats).pack(anchor='w',pady=(0,5))
        self.cheat_box = ttk.LabelFrame(left,text='Cheats')
        self.admin_weapon_control = ttk.Checkbutton(self.cheat_box,text='Admin weapons (all ten modes)',variable=self.admin_weapons,command=self.update_cheats)
        self.admin_weapon_control.pack(anchor='w',padx=10,pady=5)
        ttk.Label(self.cheat_box,text='Unused weapon modes may malfunction or cause softlocks.',wraplength=385,justify='left').pack(fill='x',padx=10,pady=(0,8))
        self._build_console_ui(right)
        self.update_cheats(save=False)

    def update_cheats(self, save=True):
        if self.enable_cheats.get():self.cheat_box.pack(fill='x',pady=(0,8))
        else:self.cheat_box.pack_forget()
        randomized = self.network_session is not None and self.network_session.slot_data['weapon_mode']==2
        self.admin_weapon_control.configure(state='normal' if randomized else 'disabled')
        self.admin_weapon_rolls = bool(randomized and self.enable_cheats.get() and self.admin_weapons.get())
        if self.network_session:self.network_session.weapon_pool = ALL_WEAPONS if self.admin_weapon_rolls else REGULAR_WEAPONS
        if save:self.remember()

    def _refresh_session_info(self):
        # Called by workers too: publish plain data without reading Tk variables.
        if not self.network_session:return
        session = self.network_session; d = session.slot_data
        overview = (f"Seed: {session.identity['seed']}\nSlot: {self.session_player_name} · "
                    f"{['Bunny','Chelsea','Both'][d['bunny_chelsea_mode']]} / {['Easy','Hard'][d['logic_difficulty']]}\n"
                    f"Weapons: {['Normal','Normal with Checks','Randomized'][d['weapon_mode']]} · "
                    f"Boss checks: {'On' if d['boss_checks'] else 'Off'}")
        waiting = [r for r in session.state['received_items'] if not r.get('applied_once')]
        progress = 'Pending: '+ ' · '.join(f"{label} {sum(r['gamemode']==gm for r in waiting)}" for gm,label in ((0,'Bunny'),(1,'Chelsea'),(-1,'Either')))
        if session.state.get('goal_complete'):progress += '\nGoal completed.'
        for attr,value in [('session_overview',overview),('progress_overview',progress)]:
            var = self.__dict__.get(attr)
            if var is not None:self._set_ui_var(var,value)

    def _ensure_protocol_state(self):
        if 'ap_names' not in self.__dict__:
            self.ap_names = Names()
            self.check_notices = collections.deque()
            self.check_timings = {}
            self.console_log_path = self.core.BASE_DIR / 'Logs' / 'ap_console.log'

    def _console(self, text):
        self._ensure_protocol_state()
        if 'ui_bridge' in self.__dict__:
            self._append_log(self.console_log_path, 'console_text', text)
        else: self._log(text)

    def _build_console_ui(self, page):
        ttk.Button(page,text='Export diagnostics…',command=self.export_diagnostics).pack(anchor='e',padx=12,pady=(6,0))
        ttk.Label(page, text='Send chat and !commands to the room. Type /help for launcher commands.', wraplength=460).pack(fill='x', padx=12, pady=8)
        row = ttk.Frame(page); row.pack(side='bottom', fill='x', padx=12, pady=10)
        entry = ttk.Entry(row, textvariable=self.console_input)
        entry.pack(side='left', fill='x', expand=True)
        entry.bind('<Return>', lambda event: self.send_console())
        ttk.Button(row, text='Send', command=self.send_console).pack(side='left', padx=8)
        self.console_text = tk.Text(page, height=16, wrap='word', state='disabled')
        self.console_text.pack(fill='both', expand=True, padx=12, pady=8)

    def export_diagnostics(self):
        target=filedialog.asksaveasfilename(title='Export diagnostics',defaultextension='.zip',
            filetypes=[('Diagnostic ZIP','*.zip')],initialfile=f'BMD_{self.core.VERSION}_diagnostics.zip')
        if not target:return
        try:
            import zipfile
            root=self.core.BASE_DIR
            files=[root/'launcher_config.json',root/'Logs'/'launcher_errors.log']
            files.extend((root/'Entrance_Test'/name) for name in ('notes.json','notes.json.bak'))
            for name in ('bmd_debug.log','checks_sent.log','ap_console.log'):
                files.extend(root/'Logs'/(name+suffix) for suffix in ('','.1','.2'))
            if self.network_session:
                files.extend(self.network_session.directory/name for name in ('ap_state.json','ap_state.json.bak'))
            refused = self.__dict__.get('refused_session_directory')
            if refused and Path(refused).is_relative_to(root/'AP_Sessions'):
                files.extend(Path(refused)/name for name in ('ap_state.json','ap_state.json.bak'))
            with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
                archive.writestr('version.txt',f'Client {self.core.VERSION}\nBundled APWorld {self.core.APWORLD_VERSION}\n'
                                  f'Tested Archipelago {self.core.TESTED_AP_VERSION}\n')
                for path in dict.fromkeys(files):
                    if path.is_file():archive.write(path,str(path.relative_to(root)))
            self._console('Diagnostics exported: '+str(target))
        except Exception as exc:messagebox.showerror(self.core.APP_NAME,str(exc))

    def send_console(self):
        text = self.console_input.get().strip()
        if not text: return
        if text == '/help':
            self._console('Local: /help, /connect [host:port], /disconnect, /status. Server: !help, !missing, !checked, !hint <item>. Other text is room chat.')
        elif text.startswith('/connect'):
            args = text.split(maxsplit=1)
            if len(args)>1: self.server_address.set(args[1])
            self.connect_ap()
        elif text == '/disconnect': self.disconnect_ap()
        elif text == '/status': self._console(self.network_status.get())
        elif text.startswith('/'):
            self._console('Unknown local command. Use /help. Host commands belong in the room administration console.')
        elif not self.network or not self.network_verified or not self.network.send({'cmd':'Say','text':text}):
            self._console('Message not sent: connect to the room first.')
        else: self._console('YOU: '+text)
        self.console_input.set('')

    def remember(self):
        super().remember()
        cfg = self.core.load_config()
        cfg.update(server_address=self.server_address.get(),slot_name=self.slot_name.get(),client_uuid=self.client_uuid,
                   yaml_options=self._yaml_values(),
                   enable_cheats=self.enable_cheats.get(),admin_weapons=self.admin_weapons.get())
        self.core.save_config(cfg)  # Password is deliberately session-only.

    def connect_ap(self):
        self.ap_attempted = True
        try:
            if self.session_process is not None and self.session_process.poll() is None and not self._is_network_game():
                raise ValueError("Close the local game before connecting.")
            self.network_verified = False
            self.network_status.set('Connecting…')
            self.__dict__.pop('_deferred_packet', None)
            if self.network: self.network.close()
            self.network = APConnection(self.server_address.get(),self.slot_name.get(),self.slot_password.get(),self.client_uuid)
            self.remember(); self.network.start()
        except ImportError:
            self.network_status.set('Connection error: missing dependencies.')
            messagebox.showerror(self.core.APP_NAME,'Networking dependencies are missing. Extract the complete standalone download again.')
        except Exception as exc:
            self.network_status.set('Connection error: '+str(exc))
            messagebox.showerror(self.core.APP_NAME,str(exc))

    def disconnect_ap(self):
        if self.network: self.network.close()
        self.network = None  # Ignore any queued packets from the explicitly closed connection.
        self.__dict__.pop('_deferred_packet', None)
        self.pending_death = None; self.network_verified = False
        self.network_status.set('Disconnected.')
        self._console(self.network_status.get())

    def _is_network_game(self):
        return self.network_session is not None and self.ap_state is self.network_session.state

    def _poll_network(self):
        try:
            if self.network:
                for _ in range(100):
                    try:
                        packet = self.__dict__.pop('_deferred_packet', None)
                        if packet is None: packet = self.network.events.get_nowait()
                    except queue.Empty: break
                    try:
                        # A busy monitor must never freeze Tk's event loop.
                        if not self.ap_lock.acquire(blocking=False):
                            self._deferred_packet = packet
                            break
                        try: self._network_packet(packet)
                        finally: self.ap_lock.release()
                    except Exception as exc:
                        self.refused_session_directory = getattr(exc,'session_directory',None)
                        self.network_verified = False
                        self.network.close(); self.network = None
                        self.network_status.set(f'Session refused: {exc}')
                        self._log(f'AP SESSION ERROR: {exc}')
                        self._console(f'AP SESSION ERROR: {exc}')
                        break
        finally:
            self.after(100,self._poll_network)

    def _network_packet(self, packet):
        self._ensure_protocol_state()
        cmd = packet.get('cmd')
        if cmd=='ClientTrace':
            self._console(packet['text']); return
        if cmd=='RoomInfo':
            self._console('ROOM: '+str(packet.get('seed_name',''))); return
        if cmd=='DataPackage':
            self.ap_names.package(packet)
            self._console('Item and location names loaded.'); return
        if cmd=='ClientStatus':
            self.network_verified = False
            self.network_status.set(packet['text'])
            self._console(packet['text']); return
        if cmd=='ConnectionRefused':
            self.network_verified = False
            self.network_status.set('Connection refused: '+', '.join(packet.get('errors',[])))
            self._console(self.network_status.get()); return
        if cmd=='Connected':
            self.ap_names.connected(packet)
            candidate = NetworkSession(getattr(self.network,'session_root',self.core.BASE_DIR/'AP_Sessions'),packet)
            running = self.session_process is not None and self.session_process.poll() is None
            if running and (not self._is_network_game() or candidate.identity!=self.network_session.identity):
                raise ValueError('Close the running game before connecting a different seed/slot.')
            if not running:
                self.check_notices.clear(); self.check_timings.clear()
                self.network_session = candidate; self.ap_state = candidate.state
                self.ap_session_dir = candidate.directory
                self.ap_checked = set(candidate.state['checked_locations'])
                self.encountered_bosses = set(candidate.state['encountered_bosses'])
                self.completed_bosses = set(candidate.state['completed_bosses'])
                self.ap_entries_by_id = {int(lid):dict(r,room_id=int(r['room_id']) if r['category']!='weapon' else None)
                                         for lid,r in candidate.rows.items()}
                self.death_link.set(bool(candidate.state.get('client_death_link',candidate.slot_data['death_link'])))
                self.elixir_deathlink.set(bool(candidate.state.get('client_elixir_deathlink',candidate.slot_data['elixir_deathlink'])))
            self.session_player_name = getattr(self.network,'name',self.slot_name.get())
            self.network_verified = True
            if candidate.recovered_from_backup:
                self._log('SESSION RECOVERED: validated backup restored; receipt plans retained.')
                self._console('Session recovered from a validated backup. Saved checks and reward plans were retained. '
                              'If this repeats, use Help > Export diagnostics before changing session files.')
            if candidate.imported_collection_history and candidate.state['physical_item_locations']:
                self._console('Collection history imported from earlier saved checks. Old released checks cannot be distinguished; new pickups are tracked separately from server releases.')
            self._merge_server_checks(packet.get('checked_locations',[]))
            self._console(f'MAP SYNC: {len(self.network_session.map_collected_locations())} completed item locations restored from saved checks and server confirmation.')
            self.update_deathlink()
            self.network.send({'cmd':'GetDataPackage','games':sorted(set(self.ap_names.games.values()))})
            hint_key=f"_read_hints_{candidate.identity['team']}_{candidate.identity['slot']}"
            self.network.send({'cmd':'SetNotify','keys':[hint_key]})
            self.network.send({'cmd':'Get','keys':[hint_key]})
            self.network.send({'cmd':'LocationScouts','locations':sorted(map(int,candidate.rows)), 'create_as_hint':0})
            self.network.send({'cmd':'Sync'})
            self.network.send({'cmd':'LocationChecks','locations':sorted(self.ap_checked)})
            self._send_goal()
            d = self.network_session.slot_data
            campaign = ['Bunny','Chelsea','Both'][d['bunny_chelsea_mode']]
            weapons = ['Normal','Normal with Checks','Randomized'][d['weapon_mode']]
            self.network_status.set(f"Connected: {self.session_player_name}")
            if 'enable_cheats' in self.__dict__:self.update_cheats(save=False)
            self._refresh_session_info()
            self._log(self.network_status.get()); self._console(self.network_status.get()); return
        if not self.network_session or not self.network_verified: return
        if cmd=='Retrieved':
            key=f"_read_hints_{self.network_session.identity['team']}_{self.network_session.identity['slot']}"
            values=packet.get('keys',{})
            if isinstance(values,dict) and key in values:self._receive_map_hints(values[key])
        elif cmd=='SetReply':
            key=f"_read_hints_{self.network_session.identity['team']}_{self.network_session.identity['slot']}"
            if packet.get('key')==key:self._receive_map_hints(packet.get('value'))
        elif cmd=='LocationInfo':
            self.ap_state.setdefault('location_info', {}).update({str(r['location']):dict(r) for r in packet.get('locations',[])})
            self._save_ap_state()
            self._console(f"Pickup names ready for {len(packet.get('locations',[]))} locations.")
        elif cmd=='ReceivedItems':
            known = len(self.network_session.journal.receipts)
            if not self.network_session.receive(packet):
                self.network.send({'cmd':'Sync'})
                self._console('Receipt history has a gap; requested Sync before granting.'); return
            self.ap_reconcile_pending = True
            self._refresh_session_info()
            new_count = 0
            for index,item in enumerate(packet.get('items',[]),packet['index']):
                if index<known:continue
                new_count += 1
                sender = self.ap_names.player(item.get('player',0))
                name = self.ap_names.lookup('items', item['item'], self.network_session.identity['slot'])
                delay = max(0,time.time()-packet.get('_received_at',time.time()))
                self._console(f'RECEIVED: {sender} sent {name}; packet processed after {delay:.3f}s in the client queue.')
            replayed = len(packet.get('items',[]))-new_count
            self._console(f"RECEIPTS: {new_count} new, {replayed} replayed without regrant. Items wait for their character and existing textboxes.")
        elif cmd=='RoomUpdate':
            self.ap_names.connected(dict(packet, **{'slot':self.network_session.identity['slot'],'team':self.network_session.identity['team']}))
            self._merge_server_checks(packet.get('checked_locations',[]))
        elif cmd=='Bounced' and 'DeathLink' in packet.get('tags',[]):
            death = packet.get('data',{})
            if not self.death_link.get() or death.get('time') in self.outgoing_death_times: return
            token = [death.get('source'),death.get('time')]
            if token==self.ap_state.get('last_incoming_death'): return
            self.ap_state['last_incoming_death'] = token; self._save_ap_state()
            self.pending_death = death
            self._log(f"INCOMING DEATHLINK: {death.get('source','another player')}: {death.get('cause','died')}")
            self._console(f"INCOMING DEATHLINK: {death.get('source','another player')}: {death.get('cause','died')}")
        elif cmd=='PrintJSON':
            if packet.get('type')=='Hint' and packet.get('team',self.network_session.identity['team'])==self.network_session.identity['team']:
                item=packet.get('item',{})
                if isinstance(item,dict):
                    locations=hint_locations([{'finding_player':item.get('player'),'location':item.get('location')}],
                                             self.network_session.identity['slot'],self.ap_entries_by_id)
                    if locations:
                        self.ap_state['hinted_locations']=sorted(set(self.ap_state.get('hinted_locations',[]))|locations)
                        self._save_ap_state()
                        self._native_hints_dirty=True
            text = self.ap_names.render(packet.get('data',[]))
            self._log('SERVER: '+text); self._console('SERVER: '+text)
        elif cmd=='Print':
            self._console('SERVER: '+str(packet.get('text','')))
        elif cmd=='InvalidPacket':
            text = 'SERVER ERROR: '+str(packet.get('text','Invalid packet'))
            self._log(text); self._console(text)

    def _receive_map_hints(self, hints):
        if not isinstance(hints,(list,tuple)):return
        locations=hint_locations(hints,self.network_session.identity['slot'],self.ap_entries_by_id)
        if locations!=set(self.ap_state.get('hinted_locations',[])):
            self.ap_state['hinted_locations']=sorted(locations)
            self._save_ap_state()
            self._native_hints_dirty=True

    def _merge_server_checks(self, ids):
        if not self._is_network_game(): return
        confirmed = {int(i) for i in ids if int(i) in self.ap_entries_by_id}
        self.ap_state['server_checked_locations'] = sorted(set(self.ap_state.get('server_checked_locations',[])) | confirmed)
        for lid in ids:
            stamp = self.check_timings.pop(int(lid), None)
            if stamp is not None: self._console(f'CHECK ACK {lid}: {time.monotonic()-stamp:.3f}s after queueing.')
        new = {int(i) for i in ids if int(i) in self.ap_entries_by_id}-self.ap_checked
        if not new:
            if confirmed:
                self._save_ap_state();self._refresh_session_info()
                self._native_map_checks_dirty=True
            return
        self.ap_checked.update(new)
        for lid in new:
            entry = self.ap_entries_by_id[lid]
            if self.session_kind=='ap' and entry.get('category')=='item' and 'map_number' in entry:
                try: self.core.remove_checked_pickup_from_runtime(entry)
                except Exception as exc: self._log(f'CHECK removal warning: {exc}')
        self._save_ap_state()
        self._native_map_checks_dirty=True
        self._refresh_session_info()

    def _save_ap_state(self):
        with self.ap_lock:
            if self._is_network_game():
                self.ap_state.update(checked_locations=sorted(self.ap_checked),
                    encountered_bosses=sorted(self.encountered_bosses),completed_bosses=sorted(self.completed_bosses))
                self.network_session.save()
            else: super()._save_ap_state()

    def _send_ap_check(self, location_id, name):
        with self.ap_lock:
            if not self._is_network_game(): return super()._send_ap_check(location_id,name)
            if self.session_kind!='ap' or location_id not in self.ap_entries_by_id or location_id in self.ap_checked: return False
            self._ensure_protocol_state()
            self.ap_checked.add(location_id)
            try:self._save_ap_state()  # Durable before transport.
            except Exception:
                self.ap_checked.discard(location_id)
                self.ap_state['checked_locations'] = sorted(self.ap_checked)
                raise  # Native event remains pending and retries after storage recovers.
            entry = self.ap_entries_by_id[location_id]
            if entry['category']=='item':
                try: self.core.remove_checked_pickup_from_runtime(entry)
                except Exception as exc: self._log(f'CHECK removal warning: {exc}')
            self.check_timings[location_id] = time.monotonic()
            self.check_notices.append({'location':location_id,'time':time.monotonic()})
            self.ap_reconcile_pending = True
            sent = self.network and self.network_verified and self.network.send({'cmd':'LocationChecks','locations':[location_id]})
            text = f"{'SENT' if sent else 'SAVED OFFLINE'} CHECK: {name} [AP {location_id}]"
            self._check_log(text); self._set_ui_var(self.ap_event,text); self._log(text); self._console(text)
            self._refresh_session_info()
            return True

    def _handle_item_marker_check(self, gm, room, px, py):
        if not self._is_network_game():return super()._handle_item_marker_check(gm,room,px,py)
        with self.ap_lock:
            candidates = [r for r in self.ap_entries_by_id.values() if r['category']=='item'
                          and r['gamemode']==gm and r['room_id']==room and 'x' in r]
            if not candidates:return
            # Include checked locations: a co-op update may remove the on-disk
            # marker while the old room entity is still loaded in game memory.
            entry = next((r for r in candidates if r['x']==px and r['y']==py),None)
            if entry is None:
                # Preserve the established nearest-origin behavior if the native
                # collectible has moved or bobs relative to its map coordinates.
                entry = min(candidates,key=lambda r:(r['x']-px)**2+(r['y']-py)**2)
                self._log(f'AP PICKUP POSITION: mode {gm}, room {room}, collision {px},{py}; origin {entry["x"]},{entry["y"]}.')
            self._record_physical_item(entry)
            if entry['location_id'] in self.ap_checked:return
            self._send_ap_check(entry['location_id'],entry['location_name'])

    def _record_physical_item(self, entry):
        """Only a native item-touch event enters this durable ledger."""
        locations=self.ap_state.setdefault('physical_item_locations',[])
        lid=entry['location_id']
        if lid not in locations:
            before=list(locations)
            self.ap_state['physical_item_locations']=sorted(locations+[lid])
            try:self._save_ap_state()
            except Exception:
                self.ap_state['physical_item_locations']=before
                raise
        if self.__dict__.get('_native_collection_ready'):
            self._publish_native_collection(self.session_mem)
            self._publish_native_map_checks(self.session_mem)

    def _publish_native_collection(self, mem):
        words=native_ap.collection_words(self.network_session.rows.values(),set(self.ap_state.get('physical_item_locations',[])))
        for index,word in enumerate(words):mem.write_u32(native_ap.COLLECTED_ADDR+index*4,word)

    def _publish_native_hints(self, mem):
        words=native_ap.collection_words(self.network_session.rows.values(),set(self.ap_state.get('hinted_locations',[])))
        for index,word in enumerate(words):mem.write_u32(native_ap.HINTED_ADDR+index*4,word)
        self._native_hints_dirty=False

    def _publish_native_map_checks(self, mem):
        words=native_ap.collection_words(self.network_session.rows.values(),self.network_session.map_collected_locations())
        for index,word in enumerate(words):mem.write_u32(native_ap.MAP_CHECKED_ADDR+index*4,word)
        self._native_map_checks_dirty=False

    def _initialize_native_map(self, mem, kind):
        # Publish complete flags before enabling the native display hooks. Never
        # write these flags to the game's real ownership/save storage.
        self._native_collection_ready=False
        if kind=='ap':
            with self.ap_lock:
                self._publish_native_collection(mem)
                self._publish_native_map_checks(mem)
                self._publish_native_hints(mem)
                mem.write_u32(native_ap.CAMPAIGN_ADDR,self.network_session.slot_data['bunny_chelsea_mode'])
                mem.write_u32(native_ap.MAP_MODE_ADDR,2)
                self._native_collection_ready=True
        else:mem.write_u32(native_ap.MAP_MODE_ADDR,1)

    def _mark_boss_completed(self, gm, room, name, detail):
        if not self._is_network_game(): return super()._mark_boss_completed(gm,room,name,detail)
        with self.ap_lock:
            key = self.core.boss_key(gm,room,name)
            new = key not in self.completed_bosses
            self.completed_bosses.add(key)
            try:self._save_ap_state()
            except Exception:
                if new:self.completed_bosses.discard(key)
                self.ap_state['completed_bosses'] = sorted(self.completed_bosses)
                raise
            if new:
                self._log(f'BOSS DEFEAT CONFIRMED: {name} room {room} ({detail}).')
                self._set_ui_var(self.boss_state,f'Boss defeated: {name}.')
            for lid,r in self.ap_entries_by_id.items():
                if r['category']=='boss' and r['gamemode']==gm and r['room_id']==room and r['location_name'].split(') ',1)[1]==name:
                    self._send_ap_check(lid,r['location_name'])
            self._send_goal(); return new

    def _send_goal(self):
        if not self._is_network_game(): return
        data = self.network_session.slot_data
        goal_rows = [r for r in LOCATIONS if r['location_id'] in data['goal_location_ids']]
        completed = all(self.core.boss_key(r['gamemode'],int(r['room_id']),r['location_name'].split(') ',1)[1]) in self.completed_bosses for r in goal_rows)
        if completed:
            self.ap_state['goal_complete'] = True; self._save_ap_state()
            self._refresh_session_info()
            if self.network and self.network_verified: self.network.send({'cmd':'StatusUpdate','status':30})

    def update_deathlink(self):
        self.session_elixir_deathlink = bool(self.elixir_deathlink.get())
        self.network_deathlink_enabled = bool(self.death_link.get())
        if not self.network_deathlink_enabled: self.pending_death = None
        if self.network: self.network.send({'cmd':'ConnectUpdate','tags':['DeathLink'] if self.network_deathlink_enabled else []})
        if self._is_network_game():
            self.ap_state['client_death_link'] = self.network_deathlink_enabled
            self.ap_state['client_elixir_deathlink'] = self.session_elixir_deathlink
            self._save_ap_state()

    def _bounce_death(self, cause):
        if self.session_kind!='ap' or not self._is_network_game() or not getattr(self,'network_deathlink_enabled',False): return
        if time.monotonic()<self.incoming_deathlink_latch_until: return
        timestamp = time.time(); self.outgoing_death_times.add(timestamp)
        if len(self.outgoing_death_times)>100: self.outgoing_death_times = {timestamp}
        if self.network and self.network_verified:self.network.send({'cmd':'Bounce','tags':['DeathLink'],
            'data':{'time':timestamp,'source':self.session_player_name,'cause':cause}})

    def _emit_outgoing_death(self, label, previous_hp, room):
        super()._emit_outgoing_death(label,previous_hp,room)
        self._bounce_death(f'{self.session_player_name}: {label} in room {room}.')

    def _resolve_elixir_revival(self, room, source):
        scripted = room==82 and self.dechronus_scripted_death_latch
        super()._resolve_elixir_revival(room,source)
        if self.session_elixir_deathlink and not scripted:self._bounce_death(f'{self.session_player_name} used an Elixir in room {room}.')

    def _network_live_tick(self, mem, gm, room, pidx, hp, deinfo):
        if self.session_kind!='ap' or not self._is_network_game(): return
        with self.ap_lock:
            if self.pending_death and hp>0 and not self.dechronus_scripted_death_latch and not (
                gm==1 and room==82 and deinfo and deinfo['state'] in (self.core.DECHRONUS_SCRIPTED_DEATH_STATE,self.core.DECHRONUS_RESCUE_STATE)):
                self.incoming_deathlink_latch_until = time.monotonic()+3.0
                self.pending_death = None
                mem.write_u32(self.core.IMAGE_BASE+self.core.OFF_HP_CUR+pidx*4,0)

    def _sync_weapon_location_bits(self, mem, initialize=False):
        if self._is_network_game():
            with self.ap_lock:
                recovering = getattr(self.network_session,'needs_save',False)
                if recovering:self._save_ap_state()
                # Recover a crash/write failure between saving a boss defeat and
                # saving its check, including transition-only encounters.
                for lid,r in self.ap_entries_by_id.items():
                    if r['category']=='boss' and lid not in self.ap_checked:
                        key=self.core.boss_key(r['gamemode'],int(r['room_id']),r['location_name'].split(') ',1)[1])
                        if key in self.completed_bosses:
                            self._send_ap_check(lid,r['location_name']);recovering=True
                if recovering:self._send_goal()
                mode = self.network_session.slot_data['weapon_mode']
                mask = 0
                if mode==1:
                    for r in self.ap_state['received_items']:
                        if r['gamemode']==0 and 32<=r['item_id']<=36:
                            mask |= 1 << (r['item_id']-32)
                mem.write_u32(WEAPON_UNLOCK_MASK_ADDR,mask)
                mem.write_u32(WEAPON_MODE_ADDR,mode)
                mem.write_u32(native_ap.CAMPAIGN_ADDR,self.network_session.slot_data['bunny_chelsea_mode'])
            return
        return super()._sync_weapon_location_bits(mem,initialize)

    def _poll_native_ap_checks(self, mem):
        with self.ap_lock:
            if self.__dict__.get('_native_map_checks_dirty'):
                self._publish_native_map_checks(mem)
            if self.__dict__.get('_native_hints_dirty'):
                self._publish_native_hints(mem)
            # The native producer publishes complete records into dedicated RW
            # storage. An item and weapon collected in one frame remain distinct.
            serial = mem.read_u32(native_ap.EVENT_SERIAL_ADDR)
            pending = (serial-self.ap_last_pickup_event)&0xFFFFFFFF
            if pending>native_ap.EVENT_CAPACITY:
                raise TrackingFailure('Pickup tracking buffer overflowed. Restart and reload your last in-game save; earlier pickup events cannot be safely reconstructed.')
            while self.ap_last_pickup_event!=serial:
                expected = (self.ap_last_pickup_event+1)&0xFFFFFFFF
                address = native_ap.EVENT_RING_ADDR+(expected%native_ap.EVENT_CAPACITY)*native_ap.EVENT_RECORD_SIZE
                if mem.read_u32(address+20)!=expected:return
                kind,gm,room = (mem.read_u32(address+off) for off in (0,4,8))
                x,y = mem.read_i32(address+12),mem.read_i32(address+16)
                if mem.read_u32(address+20)!=expected:return
                if kind==1:
                    if gm==0:self._handle_weapon_check(x)
                elif kind==2:self._handle_item_marker_check(gm,room,x,y)
                self.ap_last_pickup_event=expected
            # Preserve all five weapon types even if repeated torch collisions
            # filled the event buffer while the monitor was temporarily busy.
            mask = mem.read_u32(native_ap.WEAPON_TOUCH_MASK_ADDR)
            for wid in range(5):
                if mask & (1<<wid):
                    entry = self._weapon_location_entry(wid)
                    if entry and entry['location_id'] not in self.ap_checked:
                        self._send_ap_check(entry['location_id'],entry['location_name'])

    def kill_player(self):
        if not self._is_network_game():return super().kill_player()
        if not self.death_link.get():
            messagebox.showinfo(self.core.APP_NAME,'Enable DeathLink to run the incoming-death test.')
            return
        with self.ap_lock:
            self._network_packet({'cmd':'Bounced','tags':['DeathLink'],
                                  'data':{'time':time.time(),'source':'Incoming test','cause':'Client test'}})

    def _reconcile_ap_inventory(self, force=False):
        with self.ap_lock:
            if not self._is_network_game(): return super()._reconcile_ap_inventory(force)
            if self.session_kind!='ap' or not getattr(self,'ap_reconcile_ready',False) or not self.session_mem:return
            self._ensure_protocol_state()
            if force:self.weapon_restore_ticks = max(self.__dict__.get('weapon_restore_ticks',0),3)
            if not force and not getattr(self,'ap_reconcile_pending',False) and not self.check_notices and not self.__dict__.get('weapon_restore_ticks',0):return
            c = self.core; mem = self.session_mem
            slot = mem.read_u32(c.IMAGE_BASE+c.OFF_PLAYER_SLOT)
            gm = c.read_game_mode(mem, slot)
            pidx = mem.read_u32(c.IMAGE_BASE+c.OFF_PLAYER_ENTITY)
            if gm not in (0,1) or slot>255 or pidx>255:return
            hp = mem.read_i32(c.IMAGE_BASE+c.OFF_HP_CUR+pidx*4)
            maximum = mem.read_i32(c.IMAGE_BASE+c.OFF_HP_MAX+pidx*4)
            if not 0<hp<=maximum<=10000:return
            if gm==0 and self.network_session.slot_data['weapon_mode']==2 and self.__dict__.get('weapon_restore_ticks',0):
                latest = self.network_session.journal.last_weapon_item_id()
                mode = int(self.ap_state.get('last_weapon_mode',latest-32 if latest is not None else 0))
                addr = c.IMAGE_BASE+c.OFF_WEAPON_CURRENT+pidx*4
                if mem.read_u32(addr)!=mode:mem.write_u32(addr,mode)
                self.weapon_restore_ticks -= 1
            records = self.ap_state['received_items']
            old = [r for r in records if r['gamemode']==gm and r.get('applied_once') and r.get('kind') not in ('nothing','weapon')]
            self._apply_restore_wave(mem,gm,old)
            # Rollback restoration stays one wave; new receives each retain a textbox.
            # Do not overwrite a native/check/previous-item textbox that is still open.
            pending = [r for r in records if not r.get('applied_once') and r['gamemode'] in (gm,-1)]
            available = mem.read_u32(c.IMAGE_BASE+c.OFF_MESSAGE_ACTIVE+slot*4)!=0x1000
            if available and self.check_notices:
                notice = self.check_notices[0]; lid = notice['location']
                assignment = self.ap_state.get('location_info',{}).get(str(lid))
                if assignment:
                    owner = int(assignment['player'])
                    item = self.ap_names.item_display(assignment['item'], owner)
                    who = self.ap_names.player(owner)
                    game = self.ap_names.game(owner)
                    if owner==self.network_session.identity['slot']:text = f'You got {item}'
                    else:
                        text = f'You got {item} for {who}' + (f' ({game})' if game else '')
                    text += '!' if assignment['item']==1091 and game in (None,GAME) else '.'
                elif time.monotonic()-notice['time']>=2 or not self.network_verified:
                    text = 'Check recorded: '+self.ap_entries_by_id[lid]['location_name']+'. Waiting for server item details.'
                else: text = None
                if text:
                    game_notifications.show(mem,c,slot,text)
                    self._console('CHECK POPUP: '+text)
                    self.check_notices.popleft(); available = False
            if pending and available:
                r = pending[0]
                if r.get('kind')=='nothing':
                    self._log('AP RECEIVE: You got nothing!')
                else:
                    iid = r['item_id']
                    weapon = r.get('kind')=='weapon'
                    if weapon and self.network_session.slot_data['weapon_mode']==1:
                        self._log(f"AP WEAPON PICKUPS UNLOCKED: {r['item_name']}.")
                    elif weapon and iid>36:
                        mem.write_u32(c.IMAGE_BASE+c.OFF_WEAPON_CURRENT+pidx*4,iid-32)
                        self.ap_state['last_weapon_mode'] = iid-32
                        self._log(f"AP ADMIN WEAPON EQUIPPED: {r['item_name']}.")
                    else:
                        self._grant_memory(mem,gm,iid,r['item_name'],popup=False,log_event=True,ap_weapon_receive=weapon)
                        if weapon:self.ap_state['last_weapon_mode'] = iid-32
                sender_id = r.get('sender',0)
                sender = self.ap_names.player(sender_id) if 'sender' in r else 'Archipelago'
                item = display_item(r['item_name'],True,r['gamemode'])
                text = f'You got {item}'
                if sender_id!=self.network_session.identity['slot']:text += f' from {sender}'
                # The shared Nothing name is a sentence in AP; format it explicitly.
                if r.get('kind')=='nothing':text = 'You got nothing' + (f' from {sender}' if sender_id!=self.network_session.identity['slot'] else '') + '!'
                else:text += '.'
                if r.get('kind')!='nothing' and weapon:
                    if self.network_session.slot_data['weapon_mode']==1: text += ' Pick it up in-game to equip it.'
                game_notifications.show(mem,c,slot,text,received=True)
                delay = max(0,time.time()-r.get('received_at',time.time()))
                self._console(f'RECEIVE POPUP after {delay:.3f}s waiting for gameplay/textboxes: '+text)
                r['applied_once'] = True
                if 'receive_index' in r:self.network_session.journal.commit(r['receive_index'])
                self.ap_state['announced_receives'] = [x['source_key'] for x in records if x.get('applied_once')]
                self._save_ap_state()
                self._refresh_session_info()
                pending = pending[1:]
            self.ap_reconcile_pending = bool(pending)

    def _migrate_mode_save(self,mode,previous):
        from native_saves import migrate_shared_file, PREVIOUS_MODE_FILES, SAVE
        canonical=self.core.BASE_DIR/'Mode_Saves'/mode/SAVE
        migrate_shared_file(self.core.RUNTIME_DIR,self.core.RUNTIME_DIR/PREVIOUS_MODE_FILES[mode],
                            canonical,previous)

    def _launch_ap_game(self):
        self.ensure_runtime('Archipelago')
        with self.ap_lock:
            c = self.core; data = self.network_session.slot_data
            self._migrate_mode_save('Archipelago',self.network_session.directory/'bmd_rand.cfg')
            c.clear_overrides(); c.set_fake_ap_pickup_patch(True)
            configure(c.RUNTIME_DIR/'bunnymustdie_rando.exe',data['weapon_mode'],data['bunny_chelsea_mode'],
                      collected=native_ap.collection_words(self.network_session.rows.values(),set(self.ap_state.get('physical_item_locations',[]))),
                      map_checked=native_ap.collection_words(self.network_session.rows.values(),self.network_session.map_collected_locations()),
                      hinted=native_ap.collection_words(self.network_session.rows.values(),set(self.ap_state.get('hinted_locations',[]))))
            # No dialogue override: achievements and story use the original archive.
            by_native = {(r['gamemode'],r['item_index']):r for r in self.ap_entries_by_id.values() if r['category']=='item'}
            groups = {}
            for r in by_native.values(): groups.setdefault(c.map_number(r['gamemode'],r['room_id']),[]).append(r)
            for mn,rows in sorted(groups.items()):
                dec = bytearray(c.crypt_map((c.MAP_TEMPLATE_DIR/f'map{mn:03d}.dat').read_bytes(),mn))
                located = [(r,*c.find_pickup_offset(bytes(dec),r['item_index'])) for r in rows]
                for r,off,x,y in located:
                    r.update(map_number=mn,x=x,y=y,marker_item_id=c.AP_MAP_ITEM_ID)
                    if r['location_id'] in self.ap_checked:dec[off:off+16] = b'\0'*16
                    else:
                        import struct
                        struct.pack_into('<I',dec,off+12,c.AP_MAP_ITEM_ID)
                (c.OVERRIDE_DIR/f'map{mn:03d}.dat').write_bytes(c.crypt_map(bytes(dec),mn))
            self._save_ap_state()
        proc = c.launch_runtime('Archipelago'); self._start_session_monitor(proc,'ap')
        self._log('AP GAME LAUNCHED: '+str(self.network_session.identity))

    def play_network(self):
        try:
            self._assert_no_game_running()
            if not self.network or not self.network.authenticated or not self.network_verified or not self._is_network_game():
                raise ValueError('Connect to the AP server and load its slot data first.')
            self._launch_ap_game()
        except Exception as exc:messagebox.showerror(self.core.APP_NAME,str(exc))

    def _leave_network(self):
        if self.network:self.network.close()
        self.network = None; self.network_verified = False
        self.network_session = None; self.ap_state = None
        self.pending_death = None
        self.network_status.set('Disconnected.')
        self.session_overview.set('Connect to load session settings.')
        self.progress_overview.set('No pending rewards.')
        self.update_cheats(save=False)

    def play_randomized(self):
        try:
            self._assert_no_game_running()
            self._leave_network()
            seed = self._parse_seed(self.seed)
            self.seed.set(str(seed))
            difficulty = 'easy' if self.local_difficulty.get() == 'Easy' else 'hard'
            if self.local_map_mode.get() in ('Off','Vanilla'):
                profile = f'v14_{seed}_easy' if difficulty=='easy' else f'{seed}_hard'
                # Preserve pre-weapon-mode save paths. New weapon profiles distinguish
                # original pickups from shuffled pickups explicitly.
                if self.local_items.get()=='Vanilla' or (self.local_items.get()=='Off' and self.local_weapons.get()!='Vanilla'):
                    profile+='_vanilla_items'
                owner = self.core.BASE_DIR/'Local_Seeds'/profile/'bmd_rand.cfg'
            else:
                from entrance_world import VERSION as map_version
                objective=self.local_map_mode.get().lower().replace(' ','_')
                items=self.local_items.get().lower()
                profile=f'both_c9_v{map_version}_{seed}_{objective}_{difficulty}_{items}'
                if items == 'vanilla':
                    profile += '_v1710'
                owner=self.core.BASE_DIR/'Local_Maps'/profile/'bmd_rand.cfg'
            if self.local_weapons.get()!='Vanilla':
                weapon_suffix=self.local_weapons.get().lower().replace(' ','_')
                owner=owner.parent.with_name(owner.parent.name+'_'+weapon_suffix)/owner.name
            self.local_tracker_directory=owner.parent
            with self.ap_lock:self._migrate_mode_save('Local',owner)
            super().play_randomized()
        except Exception as exc:messagebox.showerror(self.core.APP_NAME,str(exc))





    def _session_ended(self):
        pass  # Native saves are written directly to their mode-specific filenames.

    def on_close(self):
        if self.generating_seed is not None:
            self.bell()
            return
        if self.session_process is not None and self.session_process.poll() is None:
            messagebox.showinfo(self.core.APP_NAME,'Close the game before closing the client so checks and its save finish recording.')
            return
        if self.network:self.network.close()
        super().on_close()

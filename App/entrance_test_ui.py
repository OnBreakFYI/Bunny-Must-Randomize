"""Manual traversal research, isolated from generated local/AP sessions."""
import json
import shutil
import time
from tkinter import ttk, filedialog, messagebox
import tkinter as tk
from entrance_catalog import build_catalog, landing, Notes, STATUSES
import native_entrances
from entrance_pairs import packet, vertical_pairs


def production_offsets(entry):
    from entrance_world import destinations, route_landing as bunny_landing
    from chelsea_world import ALIASES, ARRIVALS, catalog, route_landing as chelsea_landing
    room,n=entry['room'],entry['number']
    if entry['gamemode']==0:
        dest=destinations().get(entry['key'])
        if room==82 and entry['arrival_only']:
            return 80-entry['arrival'][0],384-entry['arrival'][1]
        if dest is None:return 0,0
        if (room,n)==(76,1):
            dest=next(p for p in destinations().values() if (p['room'],p['number'])==(76,2))
        point=bunny_landing(dest)
    else:
        if entry['arrival_only'] and room not in ARRIVALS:return 0,0
        number=ARRIVALS[room] if entry['arrival_only'] else ALIASES.get((room,n),n)
        dest=catalog()[1].get((room,number))
        if dest is None:return 0,0
        point=chelsea_landing(dest)
    return point['x']-entry['arrival'][0],point['y']-entry['arrival'][1]


class EntranceTestMixin:
    def _build_entrance_test_ui(self, notebook):
        self.entrance_rooms,self.entrance_entries=build_catalog()
        self.entrance_by_key={p['key']:p for p in self.entrance_entries}
        self.entrance_current=None;self.entrance_requests={};self.entrance_last_token=0
        self.entrance_loading=False;self.entrance_dirty=False
        self.entrance_notes=None
        self.entrance_campaign=tk.StringVar(value='Bunny')
        self.entrance_selection=tk.StringVar(value='')
        self.entrance_dx=tk.StringVar(value='0');self.entrance_dy=tk.StringVar(value='0')
        self.entrance_label=tk.StringVar(value='Untested');self.entrance_requirements=tk.StringVar(value='')
        self.entrance_status=tk.StringVar(value='Launch the test game, load a save, choose an entrance, then arm a doorway crossing.')
        self.entrance_live=tk.StringVar(value='Entrance Test is idle.')
        self.entrance_details=tk.StringVar(value='')
        try:self.entrance_notes=Notes(self.core.BASE_DIR/'Entrance_Test'/'notes.json')
        except Exception as exc:self.entrance_status.set('Notes could not be loaded: '+str(exc))
        if self.entrance_notes:
            last=self.entrance_by_key.get(self.entrance_notes.data.get('selected'))
            if last:self.entrance_campaign.set('Bunny' if last['gamemode']==0 else 'Chelsea')
        page=ttk.Frame(notebook);notebook.add(page,text='Entrance Test')
        self.entrance_page=page
        row=ttk.Frame(page);row.pack(fill='x',padx=12,pady=(8,4))
        ttk.Button(row,text='Launch test game',command=self.launch_entrance_test).pack(side='left')
        ttk.Button(row,text='Arm next exit',command=self.arm_entrance_test).pack(side='left',padx=6)
        ttk.Button(row,text='Disarm',command=self.disarm_entrance_test).pack(side='left')
        ttk.Button(row,text='Export catalog and notes…',command=self.export_entrance_notes).pack(side='right')
        ttk.Label(page,textvariable=self.entrance_live,wraplength=930).pack(fill='x',padx=12,pady=4)
        ttk.Label(page,textvariable=self.entrance_status,wraplength=930,justify='left').pack(fill='x',padx=12,pady=(0,4))
        self._build_vertical_pair_controls(page)
        body=self.entrance_body=ttk.Frame(page);body.pack(fill='both',expand=True,padx=12,pady=4)
        left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True,padx=(0,8))
        right=ttk.LabelFrame(body,text='Traversal notes (saved automatically)');right.pack(side='left',fill='both',expand=True)
        row=ttk.Frame(left);row.pack(fill='x',pady=3)
        ttk.Label(row,text='Campaign:').pack(side='left')
        combo=ttk.Combobox(row,textvariable=self.entrance_campaign,values=('Bunny','Chelsea'),width=10,state='readonly')
        combo.pack(side='left',padx=6);combo.bind('<<ComboboxSelected>>',self._entrance_change_campaign)
        ttk.Button(row,text='Previous',command=lambda:self._entrance_step(-1)).pack(side='left',padx=3)
        ttk.Button(row,text='Next',command=lambda:self._entrance_step(1)).pack(side='left')
        self.entrance_combo=ttk.Combobox(left,textvariable=self.entrance_selection,state='readonly',width=47,height=20)
        self.entrance_combo.pack(fill='x',pady=3)
        self.entrance_combo.bind('<<ComboboxSelected>>',self._entrance_select)
        ttk.Label(left,textvariable=self.entrance_details,wraplength=430,justify='left').pack(fill='x',pady=3)
        row=ttk.Frame(left);row.pack(fill='x',pady=4)
        for label,var in (('Offset X',self.entrance_dx),('Y',self.entrance_dy)):
            ttk.Label(row,text=label).pack(side='left')
            ttk.Spinbox(row,textvariable=var,from_=-4096,to=4096,increment=16,width=7).pack(side='left',padx=5)
        ttk.Button(row,text='Use map offsets',command=self._entrance_reset_offsets).pack(side='left',padx=4)
        self.entrance_canvas=tk.Canvas(left,height=180,background='#f5f5f5',highlightthickness=1,highlightbackground='#cccccc')
        self.entrance_canvas.pack(fill='both',expand=True,pady=4)
        self.entrance_canvas.bind('<Configure>',lambda e:self._entrance_draw())
        ttk.Label(left,text='Doorway outline only. Orange = selected entrance / landing.\nRoom IDs start at 0; 32 coordinate units = one tile.',
                  wraplength=430,justify='left').pack(fill='x',pady=3)
        row=ttk.Frame(right);row.pack(fill='x',padx=8,pady=5)
        ttk.Label(row,text='Status:').pack(side='left')
        ttk.Combobox(row,textvariable=self.entrance_label,values=STATUSES,state='readonly',width=16).pack(side='left',padx=6)
        ttk.Button(row,text='Save notes',command=self.save_entrance_notes).pack(side='right')
        ttk.Button(row,text='Mark room Open',command=self.mark_entrance_room_open).pack(side='right',padx=5)
        ttk.Label(right,text='Entry / escape requirements:').pack(anchor='w',padx=8)
        ttk.Entry(right,textvariable=self.entrance_requirements).pack(fill='x',padx=8,pady=4)
        ttk.Label(right,text='Routes from this entrance (e.g. Exit 2: Ladder):').pack(anchor='w',padx=8)
        self.entrance_routes=tk.Text(right,height=5,wrap='word',undo=True)
        self.entrance_routes.pack(fill='both',expand=True,padx=8,pady=4)
        ttk.Label(right,text='Notes (gates, hazards, boss state, offsets tested):').pack(anchor='w',padx=8)
        self.entrance_note_text=tk.Text(right,height=4,wrap='word',undo=True)
        self.entrance_note_text.pack(fill='both',expand=True,padx=8,pady=4)
        ttk.Label(right,text='A label describes this entrance, not every route in the room.\nArrival-only entries have no normal return doorway.',
                  wraplength=430,justify='left').pack(fill='x',padx=8,pady=5)
        for var in (self.entrance_label,self.entrance_requirements,self.entrance_dx,self.entrance_dy):
            var.trace_add('write',self._entrance_edited)
        for widget in (self.entrance_routes,self.entrance_note_text):
            widget.bind('<<Modified>>',self._entrance_text_edited)
        self._entrance_change_campaign()
        self.after(150,self._poll_entrance_test)
        self.after(750,self._entrance_autosave)

    def _build_vertical_pair_controls(self, page):
        self.vertical_pairs = vertical_pairs(self.entrance_entries)
        self.pair_current = None
        self.pair_pending = False
        self.pair_generation = None
        self.pair_loading = False
        frame = self.pair_frame = ttk.LabelFrame(page, text='Chelsea vertical doorway pairs')
        frame.pack(fill='x', padx=12)
        row = ttk.Frame(frame)
        row.pack(fill='x')
        self.pair_combo = ttk.Combobox(row, state='readonly', width=37,
                                       values=[p[0] for p in self.vertical_pairs], height=18)
        self.pair_combo.pack(side='left')
        self.pair_combo.bind('<<ComboboxSelected>>', self._select_vertical_pair)
        for label, step in (('Previous pair', -1), ('Next pair', 1)):
            ttk.Button(row, text=label, command=lambda d=step: self._step_pair(d)).pack(side='left')
        ttk.Button(row, text='Apply offsets / stage again', command=self._queue_pair).pack(side='left')
        row = ttk.Frame(frame)
        row.pack(fill='x')
        self.pair_fields = {}
        for name, label in (('up_x', '↑ landing X'), ('up_y', 'Y'),
                            ('down_x', '↓ landing X'), ('down_y', 'Y'),
                            ('result', 'Test notes')):
            ttk.Label(row, text=label).pack(side='left', padx=(5,2))
            var = tk.StringVar()
            self.pair_fields[name] = var
            ttk.Entry(row, textvariable=var, width=6 if name!='result' else 32).pack(
                side='left', fill='x', expand=name=='result')
            var.trace_add('write', self._save_pair_fields)

    def _save_pair_fields(self, *args):
        if self.pair_loading or not self.pair_current or not self.entrance_notes:
            return
        label, up, _, down = self.pair_current
        values = {k:v.get() for k,v in self.pair_fields.items()}
        values.update(absolute_offsets=True,pair=label, up=up['key'], down=down['key'])
        self.entrance_notes.data.setdefault('vertical_pairs', {})[up['key']+'|'+down['key']] = values
        try:
            self.entrance_notes.save()
        except OSError as exc:
            self.entrance_status.set('Pair notes could not be saved: '+str(exc))

    def _step_pair(self, delta):
        i = max(0, min(len(self.vertical_pairs)-1, self.pair_combo.current()+delta))
        self.pair_combo.current(i)
        self._select_vertical_pair()

    def _select_vertical_pair(self, *args):
        self.pair_current = self.vertical_pairs[self.pair_combo.current()]
        label, up, _, down = self.pair_current
        key = up['key']+'|'+down['key']
        saved = self.entrance_notes.data.get('vertical_pairs', {}).get(key, {}) if self.entrance_notes else {}
        ux,uy=production_offsets(up)
        dx,dy=production_offsets(down)
        defaults=dict(up_x=ux,up_y=uy,down_x=dx,down_y=dy,result='')
        self.pair_loading = True
        try:
            for k,var in self.pair_fields.items():
                value=saved.get(k,defaults[k])
                # Older pair records stored adjustments relative to built-in offsets.
                if k!='result' and k in saved and not saved.get('absolute_offsets'):
                    try:value=int(value)+defaults[k]
                    except ValueError:pass
                var.set(value)
        finally:
            self.pair_loading = False
        self._queue_pair()

    def _reset_pair_offsets(self):
        if not self.pair_current:return
        _,up,_,down=self.pair_current
        values=production_offsets(up)+production_offsets(down)
        self.pair_loading=True
        try:
            for key,value in zip(('up_x','up_y','down_x','down_y'),values):
                self.pair_fields[key].set(value)
        finally:
            self.pair_loading=False
        self._save_pair_fields()
        self._queue_pair()

    def _queue_pair(self):
        if not self.pair_current:
            return
        try:
            offsets = [int(self.pair_fields[k].get()) for k in ('up_x','up_y','down_x','down_y')]
            self.pair_rows = packet(self.entrance_rooms, self.pair_current, offsets)
        except ValueError as exc:
            self.disarm_entrance_test()
            self.entrance_status.set('Pair offsets could not be applied: '+str(exc))
            return
        self.pair_pending = True
        self.pair_generation = None
        self.entrance_status.set(self.pair_current[0]+' selected. Load Chelsea in Entrance Test to stage.')
        if self.session_kind=='entrance' and self.session_mem:
            self._install_pending_pair(self.session_mem)

    def _install_pending_pair(self, mem):
        if self.pair_pending and self._detected_mode()==1:
            self.pair_generation = native_entrances.select_test_pair(mem, self.pair_rows)
            self.pair_pending = False
            self.entrance_status.set(self.pair_current[0]+' · Next doorway stages at the lower room. Both exits stay paired.')

    def _entrance_edited(self,*args):
        if not self.entrance_loading:self.entrance_dirty=True;self._entrance_draw()

    def _entrance_text_edited(self,event):
        if event.widget.edit_modified():
            if not self.entrance_loading:self.entrance_dirty=True
            event.widget.edit_modified(False)

    def _entrance_change_campaign(self,*args):
        if not self._save_entrance_notes():return
        gm=0 if self.entrance_campaign.get()=='Bunny' else 1
        if gm:
            self.pair_frame.pack(fill='x', padx=12, before=self.entrance_body)
        else:
            self.pair_frame.pack_forget()
            if self.pair_current:
                self.disarm_entrance_test()
        self.entrance_choices=[p for p in self.entrance_entries if p['gamemode']==gm]
        self.entrance_combo.configure(values=[p['label'] for p in self.entrance_choices])
        saved=self.entrance_notes.data.get('selected') if self.entrance_notes else None
        initial=next((p for p in self.entrance_choices if p['key']==saved),self.entrance_choices[0])
        self.entrance_selection.set(initial['label']);self._entrance_select()

    def _entrance_select(self,*args):
        previous=self.entrance_current
        if not self._save_entrance_notes():
            if previous:self.entrance_selection.set(previous['label'])
            return
        entry=next((p for p in self.entrance_choices if p['label']==self.entrance_selection.get()),None)
        if not entry:return
        self.entrance_current=entry;self.entrance_loading=True
        note=self.entrance_notes.entry(entry['key']) if self.entrance_notes else {}
        self.entrance_label.set(note.get('status','Untested'))
        self.entrance_requirements.set(note.get('requirements',''))
        dx,dy=production_offsets(entry)
        self.entrance_dx.set(str(note.get('dx',dx)));self.entrance_dy.set(str(note.get('dy',dy)))
        for widget,key in ((self.entrance_routes,'routes'),(self.entrance_note_text,'notes')):
            widget.delete('1.0','end');widget.insert('1.0',note.get(key,''));widget.edit_modified(False)
        info='Arrival only: no matching native return door.' if entry['arrival_only'] else (
            f'Native exit tag {entry["tag"]}; originally leads to room {entry["destination"]}.'+
            (' Shares its destination slot with another opening.' if entry['shared_slot'] else ''))
        self.entrance_details.set(info)
        self.entrance_loading=False;self.entrance_dirty=False;self._entrance_draw()
        if self.entrance_notes and self.entrance_notes.data.get('selected')!=entry['key']:
            self.entrance_notes.data['selected']=entry['key']
            try:self.entrance_notes.save()
            except OSError as exc:self.entrance_status.set('Selection could not be saved: '+str(exc))

    def _entrance_step(self,delta):
        if not self.entrance_current:return
        i=self.entrance_choices.index(self.entrance_current)
        i=max(0,min(len(self.entrance_choices)-1,i+delta))
        self.entrance_selection.set(self.entrance_choices[i]['label']);self._entrance_select()

    def _entrance_reset_offsets(self):
        dx,dy=production_offsets(self.entrance_current)
        self.entrance_dx.set(str(dx));self.entrance_dy.set(str(dy))

    def _entrance_draw(self):
        if not self.entrance_current:return
        p=self.entrance_current;r=self.entrance_rooms[(p['gamemode'],p['room'])]
        c=self.entrance_canvas;c.delete('all')
        width=max(200,c.winfo_width());height=max(130,c.winfo_height())
        scale=min((width-62)/(r['width']*32),(height-45)/(r['height']*32))
        ox=(width-r['width']*32*scale)/2;oy=(height-r['height']*32*scale)/2
        def xy(x,y):return ox+x*scale,oy+y*scale
        c.create_rectangle(*xy(0,0),*xy(r['width']*32,r['height']*32),outline='#555555')
        for e in r['exits']:
            x=sum(t[0] for t in e['tiles'])/len(e['tiles'])*32
            y=sum(t[1] for t in e['tiles'])/len(e['tiles'])*32
            a,b=xy(x,y);color='#d56b00' if e['key']==p['key'] else '#2364aa'
            c.create_oval(a-4,b-4,a+4,b+4,fill=color,outline=color)
            tx,ty={'Left':(-14,0),'Right':(14,0),'Up':(0,-12),'Down':(0,12)}[e['direction']]
            c.create_text(a+tx,b+ty,text=str(e['number']),fill=color)
        try:
            target=landing(r,p,int(self.entrance_dx.get()),int(self.entrance_dy.get()))
            a,b=xy(target['x'],target['y']);c.create_line(a-5,b,a+5,b,fill='#d56b00',width=2)
            c.create_line(a,b-5,a,b+5,fill='#d56b00',width=2)
            c.create_text(6,6,anchor='nw',text=f'Landing: {target["x"]}, {target["y"]}',fill='#333333')
        except ValueError:c.create_text(6,6,anchor='nw',text='Enter valid offsets inside the room.',fill='#aa2020')

    def _save_entrance_notes(self):
        if not self.entrance_current or not self.entrance_dirty:return True
        try:
            if self.entrance_notes is None:raise ValueError('Notes file is unavailable; no existing notes were overwritten.')
            # Preserve partially typed offsets in the note; arming validates them.
            self.entrance_notes.set(self.entrance_current['key'],status=self.entrance_label.get(),
                requirements=self.entrance_requirements.get(),dx=self.entrance_dx.get(),dy=self.entrance_dy.get(),
                routes=self.entrance_routes.get('1.0','end-1c'),notes=self.entrance_note_text.get('1.0','end-1c'))
            self.entrance_dirty=False;return True
        except Exception as exc:self.entrance_status.set('Notes were not saved: '+str(exc));return False

    def save_entrance_notes(self):
        if self.entrance_notes is not None and self._save_entrance_notes():self.entrance_status.set('Notes saved.')

    def mark_entrance_room_open(self):
        try:
            if not self._save_entrance_notes() or self.entrance_notes is None:return
            current=self.entrance_current
            for p in self.entrance_entries:
                if (p['gamemode'],p['room'])!=(current['gamemode'],current['room']):continue
                old=dict(self.entrance_notes.entry(p['key']))
                old.update(status='Open',requirements='None (whole room marked Open)')
                self.entrance_notes.data['entries'][p['key']]=old
            self.entrance_notes.save();self._entrance_select()
            self.entrance_status.set(f'Room {current["room"]}: all entrances marked Open. Existing route notes and offsets were kept.')
        except Exception as exc:messagebox.showerror(self.core.APP_NAME,str(exc))

    def _entrance_autosave(self):
        self._save_entrance_notes();self.after(750,self._entrance_autosave)

    def export_entrance_notes(self):
        try:
            if not self._save_entrance_notes() or self.entrance_notes is None:return
            path=filedialog.asksaveasfilename(title='Export entrance catalog and test notes',defaultextension='.json',
                initialfile='BMD_entrance_tests.json',filetypes=[('JSON','*.json')])
            if path:self.entrance_notes.export(path,self.entrance_entries);self.entrance_status.set('Catalog and notes exported.')
        except Exception as exc:messagebox.showerror(self.core.APP_NAME,str(exc))

    def launch_entrance_test(self):
        try:
            self._assert_no_game_running()
            if not self._save_entrance_notes():return
            self._leave_network();self.ensure_runtime('Entrance Test')
            c=self.core
            self._migrate_mode_save('Entrance Test',c.BASE_DIR/'Entrance_Test'/'bmd_rand.cfg')
            c.clear_overrides()
            import native_ap
            identity={'entries':[dict(gamemode=r['gamemode'],original_item_index=r['item_index'],
                                      placed_item_index=r['item_index']) for r in c.load_mapping()]}
            native_ap.configure(c.RUNTIME_DIR/'bunnymustdie_rando.exe',0,session_kind='local',placements=identity)
            native_entrances.configure(c.RUNTIME_DIR/'bunnymustdie_rando.exe')
            self.entrance_requests={};self.entrance_last_token=0
            if self.pair_generation:
                self.pair_pending=True;self.pair_generation=None
            proc=c.launch_runtime('Entrance Test');self._start_session_monitor(proc,'entrance')
            self.entrance_status.set('Entrance Test uses vanilla items and the shared randomizer slots. Load a slot, then arm a doorway.')
            self.status.set('Running Entrance Test');self._log('ENTRANCE TEST LAUNCHED.')
        except Exception as exc:messagebox.showerror(self.core.APP_NAME,str(exc))

    def arm_entrance_test(self):
        try:
            if self.session_kind!='entrance':raise ValueError('Use Launch test game in this tab first.')
            if not self._save_entrance_notes():return
            self._read_entrance_event()
            mem=self._live_mem();p=self.entrance_current
            if self._detected_mode()!=p['gamemode']:
                raise ValueError('Switch to the selected campaign in-game before arming this entrance.')
            r=self.entrance_rooms[(p['gamemode'],p['room'])]
            target=landing(r,p,int(self.entrance_dx.get()),int(self.entrance_dy.get()))
            self.disarm_entrance_test()
            token=native_entrances.arm(mem,target)
            self.entrance_requests[token]=dict(target=target,key=p['key'],label=p['label'],
                dx=int(self.entrance_dx.get()),dy=int(self.entrance_dy.get()),
                transitions_before=mem.read_u32(native_entrances.STATE+68))
            self.entrance_status.set(f'Armed: the next normal doorway leads to {p["label"]}. Landing {target["x"]}, {target["y"]}.')
            self._log('ENTRANCE ARMED: '+json.dumps(self.entrance_requests[token],ensure_ascii=False))
        except Exception as exc:messagebox.showerror(self.core.APP_NAME,str(exc))

    def disarm_entrance_test(self):
        try:
            self.pair_pending = False
            self.pair_generation = None
            if self.session_kind=='entrance' and self.session_mem:native_entrances.disarm(self._live_mem())
            self.entrance_status.set('Disarmed. Doorways use their original destinations.')
        except Exception as exc:messagebox.showerror(self.core.APP_NAME,str(exc))

    def _read_entrance_event(self):
        if self.session_kind!='entrance' or not self.session_mem:return
        event=native_entrances.event(self.session_mem)
        if not event or event['token']==self.entrance_last_token:return
        request=self.entrance_requests.get(event['token'])
        if not request:return
        direction={9:'Right',10:'Down',11:'Left',12:'Up'}.get(event['source_direction'])
        room=self.entrance_rooms.get((event['gamemode'],event['source_room']))
        candidates=[p for p in room['exits'] if p['direction']==direction] if room else []
        axis=1 if direction in ('Right','Left') else 0
        coord=event['source_y'] if axis else event['source_x']
        source=min(candidates,key=lambda p:min(abs(coord-t[axis]*32) for t in p['tiles'])) if candidates else None
        record=dict(event,request=request,source_key=source['key'] if source else None,
                    time=time.strftime('%Y-%m-%dT%H:%M:%S%z'))
        if self.entrance_notes:self.entrance_notes.record(record)
        self.entrance_last_token=event['token']
        source_label=source['label'] if source else f'Room {event["source_room"]}'
        self.entrance_status.set(f'Tested {source_label} → {request["label"]}. Route consumed; reload your save to repeat.')
        self._log('ENTRANCE TEST: '+json.dumps(record,ensure_ascii=False))
        self.entrance_requests.pop(event['token'],None)

    def _poll_entrance_test(self):
        try:
            if self.session_kind=='entrance' and self.session_mem:
                self._read_entrance_event()
                m=self.session_mem;c=self.core;s=c.gameplay_snapshot(m)
                pidx=s['player_entity']
                x=m.read_i32(c.IMAGE_BASE+c.OFF_X+pidx*4) if 0<=pidx<200 else 0
                y=m.read_i32(c.IMAGE_BASE+c.OFF_Y+pidx*4) if 0<=pidx<200 else 0
                armed=m.read_u32(native_entrances.STATE+4)
                transitions=m.read_u32(native_entrances.STATE+68)
                mode='Bunny' if s['gamemode']==0 else 'Chelsea'
                text=f'{mode} · Current room {s["room"]} · Position {x}, {y} · '+('ARMED' if armed else 'Disarmed')
                if not s['active']:text='Menu / loading · '+('ARMED' if armed else 'Disarmed')
                if self.pair_pending:
                    self._install_pending_pair(m)
                if self.pair_generation and s['gamemode']==1:
                    staged = m.read_u32(native_entrances.STATE+132)==self.pair_generation
                    text = f'{mode} · Room {s["room"]} · {self.pair_current[0]} · '+('Paired' if staged else 'Staging armed')
                self.entrance_live.set(text+f' · Transitions detected: {transitions}')
            else:self.entrance_live.set('Entrance Test is idle.')
        except Exception as exc:self.entrance_live.set('Test status unavailable: '+str(exc))
        self.after(150,self._poll_entrance_test)

    def on_close(self):
        if self.entrance_page is not None and not self._save_entrance_notes():
            messagebox.showerror(self.core.APP_NAME,self.entrance_status.get());return
        super().on_close()

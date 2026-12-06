"""Local launcher history, independent of game saves and their slots."""
from pathlib import Path
import json
import tkinter as tk
from tkinter import ttk
from ap_session import atomic_json, read_json_state


class RecentSeeds:
    def __init__(self, root):
        self.path = Path(root) / 'recent_seeds.json'
        if self.path.exists() or self.path.with_suffix('.json.bak').exists():
            def validate(data):
                if not isinstance(data.get('runs'), list):
                    raise ValueError('Invalid recent seeds list')
            self.rows = read_json_state(self.path, validate)[0]['runs']
            return
        self.rows = []
        from entrance_world import VERSION
        manifests = sorted((self.path.parent/'Generated').glob('*/seed_manifest.json'),
                           key=lambda p: p.stat().st_mtime)
        for path in manifests:
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
                mode = data['bunny_map_mode']
                if mode != 'Off' and data.get('bunny_entrances', {}).get('version') != VERSION:
                    continue
                key = [str(data['seed']), data['item_mode'], 'Vanilla' if mode=='Off' else mode,
                       data['weapon_mode'], data['logic_difficulty']]
                if key[1] not in ('Randomized','Vanilla') or key[2] not in ('Full Completion','Truly Random','Vanilla'):
                    continue
                self._remember(key)
            except (KeyError, ValueError, OSError, AttributeError):
                continue
        self.save()

    def save(self):
        atomic_json(self.path, {'runs': self.rows}, backup=True)

    def _remember(self, key):
        row = next((r for r in self.rows if r['key']==key), None)
        if row is None:
            row = dict(key=key, counts=[0,0])
        else:
            self.rows.remove(row)
        self.rows.insert(0, row)

    def remember(self, key):
        if self.rows and self.rows[0]['key']==key:return
        self._remember(key)
        self.save()

    def progress(self, key, gm, count):
        row = next((r for r in self.rows if r['key']==key), None)
        if row and row['counts'][gm]<count:
            row['counts'][gm]=count
            self.save()

    def delete(self, key):
        self.rows = [row for row in self.rows if row['key']!=key]
        self.save()


def show_history(app):
    dialog=tk.Toplevel(app)
    dialog.title('Recent Seeds')
    dialog.transient(app)
    frame=ttk.Frame(dialog,padding=10)
    frame.pack(fill='both',expand=True)
    columns=('Seed','Bunny','Chelsea','Items','Map','Weapons','Difficulty','action')
    table=ttk.Treeview(frame,columns=columns,show='headings',selectmode='browse',height=10)
    scroll=ttk.Scrollbar(frame,orient='vertical',command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y')
    table.pack(fill='both',expand=True)
    for col,width in zip(columns,(104,60,60,92,112,142,72,64)):
        table.heading(col,text='' if col=='action' else col)
        table.column(col,width=width,anchor='center')
    keys={}
    for row in app.seed_history.rows:
        seed,*settings=row['key']
        counts=[f'{n}/50' for n in row['counts']]
        node=table.insert('','end',values=(seed,*counts,*settings,'Delete'))
        keys[node]=row['key']
    def activate(node,delete=False):
        if node not in keys:return
        key=keys[node]
        if delete:
            app.seed_history.delete(key)
            table.delete(node)
            return
        current=app._history_key()
        if current!=key:app.seed_history.remember(current)
        for var,value in zip(app._history_fields(),key):var.set(value)
        app.seed_history.remember(key)
        app.remember()
        dialog.destroy()
    def clicked(event):
        if table.identify_region(event.x,event.y)=='cell':
            activate(table.identify_row(event.y),table.identify_column(event.x)=='#8')
    table.bind('<ButtonRelease-1>',clicked)
    table.bind('<Return>',lambda e:activate(table.focus()))
    table.bind('<Delete>',lambda e:activate(table.focus(),True))
    dialog.bind('<Escape>',lambda e:dialog.destroy())
    dialog.grab_set()
    table.focus_set()

"""YAML creator and offline-test controls for the launcher."""
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import yaml_config


class PlayerUIMixin:
    def _init_yaml_controls(self,cfg):
        old = cfg.get('yaml_options',{})
        if not isinstance(old,dict):old={}
        self.yaml_name = tk.StringVar(value=old.get('name',self.slot_name.get() or 'Player'))
        self.yaml_campaign = tk.StringVar(value=old.get('campaign','Both'))
        self.yaml_difficulty = tk.StringVar(value=old.get('difficulty','Easy'))
        self.yaml_weapons = tk.StringVar(value=old.get('weapons','Normal'))
        self.yaml_accessibility = tk.StringVar(value=old.get('accessibility','Full'))
        self.yaml_placement = tk.StringVar(value=old.get('placement','Anywhere'))
        for var,valid,default in [(self.yaml_campaign,yaml_config.CAMPAIGNS,'Both'),
                (self.yaml_difficulty,yaml_config.DIFFICULTIES,'Easy'),
                (self.yaml_weapons,yaml_config.WEAPONS,'Normal'),
                (self.yaml_accessibility,yaml_config.ACCESSIBILITY,'Full'),
                (self.yaml_placement,yaml_config.PLACEMENT,'Anywhere')]:
            if var.get() not in valid:var.set(default)
        self.yaml_bosses = tk.BooleanVar(value=old.get('bosses',True))
        self.yaml_death = tk.BooleanVar(value=old.get('death_link',True))
        self.yaml_elixir = tk.BooleanVar(value=old.get('elixir_deathlink',True))
        self.yaml_status = tk.StringVar(value='Choose your player settings, then select Save YAML.')

    def _yaml_values(self):
        return dict(name=self.yaml_name.get(),campaign=self.yaml_campaign.get(),
                    difficulty=self.yaml_difficulty.get(),weapons=self.yaml_weapons.get(),
                    bosses=self.yaml_bosses.get(),death_link=self.yaml_death.get(),
                    elixir_deathlink=self.yaml_elixir.get(),accessibility=self.yaml_accessibility.get(),
                    placement=self.yaml_placement.get())

    def _build_yaml_ui(self,notebook):
        page = ttk.Frame(notebook);notebook.add(page,text='Create YAML')
        # Reserve the export controls before the expanding preview at small sizes.
        ttk.Label(page,textvariable=self.yaml_status,wraplength=900,justify='left').pack(side='bottom',fill='x',padx=12,pady=(0,8))
        buttons=ttk.Frame(page);buttons.pack(side='bottom',fill='x',padx=12,pady=4)
        ttk.Button(buttons,text='Save YAML…',command=self.save_player_yaml).pack(side='left')
        ttk.Button(buttons,text='Open Players Folder',command=lambda:self.open_folder(self.core.BASE_DIR/'Players')).pack(side='left',padx=8)
        form = ttk.LabelFrame(page,text='Archipelago player settings');form.pack(fill='x',padx=12,pady=8)
        row=ttk.Frame(form);row.pack(fill='x',padx=10,pady=4)
        ttk.Label(row,text='Slot name',width=20).pack(side='left')
        ttk.Entry(row,textvariable=self.yaml_name,width=24).pack(side='left')
        ttk.Label(row,text='1–16 characters; use this name when connecting.').pack(side='left',padx=10)
        self.yaml_help = {}
        self.yaml_help_labels = {}
        choices_rows = [('campaign','Campaign',self.yaml_campaign,yaml_config.CAMPAIGNS),
                        ('difficulty','Difficulty',self.yaml_difficulty,yaml_config.DIFFICULTIES),
                        ('weapons','Weapons',self.yaml_weapons,yaml_config.WEAPONS),
                        ('accessibility','Accessibility',self.yaml_accessibility,yaml_config.ACCESSIBILITY),
                        ('placement','Item placement',self.yaml_placement,yaml_config.PLACEMENT)]
        for key,label,var,choices in choices_rows:
            row=ttk.Frame(form);row.pack(fill='x',padx=10,pady=4)
            ttk.Label(row,text=label,width=20).pack(side='left')
            widget=ttk.Combobox(row,textvariable=var,values=list(choices),state='readonly',width=24);widget.pack(side='left')
            if key=='weapons':self.yaml_weapon_combo=widget
            self._add_yaml_help(row,key)
        for key,label,var in [('bosses','Boss checks',self.yaml_bosses),
                              ('death_link','DeathLink',self.yaml_death),
                              ('elixir_deathlink','Elixir DeathLink',self.yaml_elixir)]:
            row=ttk.Frame(form);row.pack(fill='x',padx=10,pady=4)
            ttk.Label(row,text=label,width=20).pack(side='left')
            ttk.Checkbutton(row,text='Enable',variable=var,width=24).pack(side='left')
            self._add_yaml_help(row,key)
        ttk.Label(page,text='Both characters are always playable. Campaign chooses the randomized checks, rewards and completion goal.',wraplength=900,justify='left').pack(fill='x',padx=12,pady=4)
        self.yaml_preview=tk.Text(page,height=8,wrap='none');self.yaml_preview.pack(fill='both',expand=True,padx=12,pady=4)
        for var in (self.yaml_name,self.yaml_campaign,self.yaml_difficulty,self.yaml_weapons,self.yaml_accessibility,
                    self.yaml_placement,self.yaml_bosses,self.yaml_death,self.yaml_elixir):
            var.trace_add('write',self._refresh_yaml_preview)
        self._refresh_yaml_preview()

    def _add_yaml_help(self,row,key):
        help_var=tk.StringVar(value='')
        self.yaml_help[key]=help_var
        label=ttk.Label(row,textvariable=help_var,wraplength=520,justify='left')
        label.pack(side='left',fill='x',expand=True,padx=(12,0))
        label.bind('<Configure>',lambda event,widget=label:widget.configure(wraplength=max(180,event.width)))
        self.yaml_help_labels[key]=label

    def _refresh_yaml_preview(self,*args):
        if self.yaml_campaign.get()=='Chelsea only':
            if self.yaml_weapons.get()!='Normal':self.yaml_weapons.set('Normal')
            self.yaml_weapon_combo.configure(state='disabled')
        else:self.yaml_weapon_combo.configure(state='readonly')
        values=self._yaml_values()
        for key,help_var in self.yaml_help.items():
            help_var.set(yaml_config.explanation(key,values[key],values['campaign'],values['death_link']))
        try:text=yaml_config.render(**values)
        except ValueError as exc:text=f'# {exc}\n'
        self.yaml_preview.configure(state='normal');self.yaml_preview.delete('1.0','end')
        self.yaml_preview.insert('end',text);self.yaml_preview.configure(state='disabled')

    def save_player_yaml(self):
        try:
            content=yaml_config.render(**self._yaml_values())
            folder=self.core.BASE_DIR/'Players';folder.mkdir(parents=True,exist_ok=True)
            filename=(re.sub(r'[^A-Za-z0-9_-]','_',self.yaml_name.get().strip()) or 'Player')+'.yaml'
            chosen=filedialog.asksaveasfilename(title='Save Archipelago player YAML',initialdir=str(folder),
                initialfile=filename,defaultextension='.yaml',filetypes=[('YAML files','*.yaml')])
            if not chosen:return
            Path(chosen).write_text(content,encoding='utf-8')
            if not self.network or not self.network.authenticated:self.slot_name.set(self.yaml_name.get().strip())
            self.remember()
            self.yaml_status.set(f'Saved {Path(chosen).name}. Give this YAML to your host or use it in Archipelago generation.')
        except Exception as exc:messagebox.showerror(self.core.APP_NAME,str(exc))


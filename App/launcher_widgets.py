"""Shared layout for the two seeded game tabs."""
from tkinter import ttk


def seed_row(parent, variable, randomize):
    row = ttk.Frame(parent)
    row.pack(fill='x', padx=12, pady=(8, 4))
    ttk.Label(row, text='Seed', width=15).pack(side='left')
    entry = ttk.Entry(row, textvariable=variable, width=20)
    entry.pack(side='left', padx=(0, 8))
    ttk.Button(row, text='Randomize', command=randomize).pack(side='left')
    return row, entry


def option_row(parent, row, label, control, description=None, variable=None):
    ttk.Label(parent, text=label, width=15).grid(row=row, column=0, sticky='w')
    control.grid(row=row, column=1, sticky='w', padx=(0, 12), pady=4)
    ttk.Label(parent, text=description or '', textvariable=variable,
              wraplength=470, justify='left').grid(row=row, column=2, sticky='w', pady=4)
    parent.columnconfigure(2, weight=1)


def status_line(parent, variable):
    ttk.Separator(parent).pack(fill='x', padx=12, pady=(8, 4))
    ttk.Label(parent, textvariable=variable, anchor='w', justify='left',
              wraplength=860).pack(fill='x', padx=12, pady=(0, 4))

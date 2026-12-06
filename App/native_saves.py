"""Switch the native save and its owner together, including interrupted switches."""
import json
import os
from pathlib import Path
import shutil

from ap_session import atomic_json

SAVE = 'bmd_rand.cfg'
PREVIOUS_MODE_FILES = {'Local':'bmd_locl.cfg', 'Archipelago':'bmd_arch.cfg',
              'Boss Rush':'bmd_rush.cfg', 'Entrance Test':'bmd_test.cfg'}

def migrate_shared_file(directory, *sources):
    """Preserve the original shared save if present; copy at most one predecessor."""
    target=Path(directory)/SAVE
    if target.exists():return
    for source in sources:
        if source.is_file():
            copy_save(source,target)
            return

ROOTS = {'Mode_Saves','Local_Save', 'Local_Maps', 'Local_Seeds', 'AP_TestSave',
         'AP_Sessions', 'AP_TestSessions', 'Entrance_Test'}


def copy_save(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    temp = dst.with_suffix('.switch-tmp')
    try:
        with src.open('rb') as source, temp.open('wb') as output:
            shutil.copyfileobj(source, output)
            output.flush()
            os.fsync(output.fileno())
        temp.replace(dst)
    finally:
        temp.unlink(missing_ok=True)


class NativeSaves:
    def __init__(self, root, runtime):
        self.root = Path(root).resolve()
        self.runtime = Path(runtime) / SAVE
        self.record = self.runtime.with_name('active_save_owner.json')
        self.owner = None
        if self.record.exists():
            state = json.loads(self.record.read_text(encoding='utf-8'))
            target = self.resolve(self.root / state['path'])
            if state.get('pending'):
                self.activate(target)
            else:
                self.owner = target

    def resolve(self, target):
        target = Path(target).resolve()
        relative = target.relative_to(self.root)
        if target.name != SAVE or relative.parts[0] not in ROOTS:
            raise ValueError('Invalid native save owner.')
        return target

    def stash(self):
        if self.record.exists():
            state = json.loads(self.record.read_text(encoding='utf-8'))
            if state.get('pending'):
                self.activate(self.resolve(self.root / state['path']))
        if self.owner and self.runtime.exists():
            copy_save(self.runtime, self.owner)

    def activate(self, target):
        if target.is_file():
            copy_save(target, self.runtime)
        else:
            self.runtime.unlink(missing_ok=True)
        atomic_json(self.record, {'path': str(target.relative_to(self.root))})
        self.owner = target

    def switch_mode(self, mode, previous):
        if mode not in ('Local','Archipelago'):
            raise ValueError('Unknown save mode')
        target=self.root/'Mode_Saves'/mode/SAVE
        previous=self.resolve(previous)
        self.stash()
        if not target.exists():
            if previous.is_file():
                copy_save(previous,target)
            elif mode=='Local' and self.owner is None and self.runtime.is_file():
                copy_save(self.runtime,target)
        self.switch(target)

    def switch(self, target):
        target = self.resolve(target)
        self.stash()
        if self.owner == target:
            return
        legacy = self.root / 'Local_Save' / SAVE
        if self.owner is None and self.runtime.exists() and not legacy.exists():
            copy_save(self.runtime, legacy)
        atomic_json(self.record, {'path': str(target.relative_to(self.root)), 'pending': True})
        self.activate(target)

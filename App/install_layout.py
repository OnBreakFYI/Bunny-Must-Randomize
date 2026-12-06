"""Portable package paths and conservative migration from the old flat layout."""
from pathlib import Path
import shutil
import hashlib
import os
import tempfile

LEGACY_APP = ('BMD_Randomizer.py','ap_client.py','ap_names.py','ap_offline.py','ap_session.py',
              'ap_transport.py','game_notifications.py','native_ap.py','native_code.py',
              'player_ui.py','ui_bridge.py','watchdog.py','yaml_config.py','instance_lock.py',
              'tracking_health.py','start_launcher.pyw','RUN_ME.bat','INSTALL_DEPENDENCIES.bat',
              'entrance_catalog.py','entrance_test_ui.py','entrance_code.py','native_entrances.py',
              'requirements.txt','CHANGELOG.txt','DEV_NOTES.txt','TEST_CHECKLIST.txt','VALIDATION.txt',
              'assets','bmd_logic','native_source','tests','__pycache__','watchdog_heartbeat.json')


def layout(source):
    app = Path(source).resolve()
    portable = app.name == 'App' and any((app.parent/name).is_file() for name in
                                         ('Bunny Must Randomize v1.0.exe', 'BMD_Randomizer.exe'))
    install = app.parent if portable else app
    user_root = Path(os.environ.get('LOCALAPPDATA') or Path.home() / '.local' / 'share')
    key = hashlib.sha256(os.fsencode(os.path.normcase(str(install)))).hexdigest()[:20]
    return install, user_root / 'Bunny Must Randomize' / key / 'Data'


def import_portable_data(install, data):
    """Initialize the external working directory exactly once, preserving old saves."""
    if data.exists():
        return
    data.parent.mkdir(parents=True, exist_ok=True)
    previous = install / 'Data'
    with tempfile.TemporaryDirectory(dir=data.parent) as temp:
        staged = Path(temp) / 'Data'
        if previous.is_dir():
            shutil.copytree(previous, staged)
        else:
            staged.mkdir()
        try:
            staged.rename(data)
        except OSError:
            if not data.is_dir():
                raise


def migrate_legacy(install, data):
    """Called with the installation lock held; never merge competing sessions."""
    install,data = Path(install),Path(data)
    if install == data:return
    data.mkdir(parents=True,exist_ok=True)
    names = ('AP_Sessions','Local_Save','Runtime','Generated','AP_TestSessions','AP_TestSave',
             'launcher_config.json','launcher_config.json.bak','Players','Entrance_Test')
    moves = [(install/name,data/name) for name in names if (install/name).exists()]
    conflicts = [src.name for src,dst in moves if dst.exists()]
    if conflicts:
        raise ValueError('Two copies of existing progress were found for '+', '.join(conflicts)+
                         f'.\nOld folder: {install}\nNew folder: {data}\n'
                         'Close all launchers and back up both folders. Keep the progress you want in Data '
                         'and move the other copy outside the install folder, then launch again. '
                         'Nothing has been merged or overwritten.')
    for src,dst in moves:src.replace(dst)
    logs = data/'Logs';logs.mkdir(exist_ok=True)
    for name in ('launcher_errors.log','bmd_debug.log','checks_sent.log','ap_console.log'):
        for suffix in ('','.1','.2'):
            src=install/(name+suffix);dst=logs/src.name
            if src.is_file():
                if dst.exists():
                    with src.open('rb') as old,dst.open('ab') as current:shutil.copyfileobj(old,current)
                    src.unlink()
                else:src.replace(dst)
    if (install/'BMD_Randomizer.py').is_file():
        archive=data/'Legacy_Install';archive.mkdir(exist_ok=True)
        for name in LEGACY_APP:
            src=install/name;dst=archive/name
            if src.exists() and not dst.exists():src.replace(dst)

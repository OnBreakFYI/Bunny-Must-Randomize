"""Windowless entry point; startup/thread failures remain available on disk."""
import os
import sys
import threading
import traceback
import faulthandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0,str(ROOT))
try:
    from install_layout import layout, import_portable_data
    install, DATA = layout(ROOT)
    import_portable_data(install, DATA)
    for name,folder in (('TCL_LIBRARY','tcl8.6'),('TK_LIBRARY','tk8.6')):
        path=ROOT/'Python'/'tcl'/folder
        if path.is_dir():os.environ[name]=str(path)
    logs = DATA/'Logs';logs.mkdir(parents=True,exist_ok=True)
    stream = (logs / 'launcher_errors.log').open('a', encoding='utf-8', buffering=1)
except Exception as exc:
    import ctypes
    ctypes.windll.user32.MessageBoxW(None,str(exc)+'\nExtract the complete ZIP into a writable folder, '
                                   'with App beside Bunny Must Randomize v1.0.exe. Keep your existing Data folder.',
                                   'Bunny Must Die Randomizer',0x10)
    raise SystemExit(1)
sys.stdout = sys.stderr = stream
faulthandler.enable(file=stream, all_threads=True)


def error(kind, value, tb):
    traceback.print_exception(kind, value, tb, file=stream)
    stream.flush()


sys.excepthook = error
threading.excepthook = lambda args: error(args.exc_type, args.exc_value, args.exc_traceback)
try:
    import BMD_Randomizer as app
    if not all(path.exists() for path in (app.MAPPING_PATH,app.ASSET_DIR/'map-sha256.txt')):
        raise FileNotFoundError('Required game-mapping assets are missing. Extract the complete client ZIP again, '
                                'keeping App beside Bunny Must Randomize v1.0.exe and preserving your Data folder.')
    app.Launcher().mainloop()
except Exception:
    error(*sys.exc_info())
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, str(sys.exc_info()[1])+f'\nError log: {logs / "launcher_errors.log"}',
                                   'Bunny Must Die Randomizer', 0x10)

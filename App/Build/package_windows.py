"""Build the clean portable ZIP from a compiled launcher and prepared runtime.

python native_source/package_windows.py --exe "Bunny Must Randomize v1.0.1.exe" \
    --python-runtime private-runtime-folder --output Bunny_Must_Randomize_v1.0.1.zip
"""
import argparse
import ast
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe',type=Path,required=True)
    parser.add_argument('--python-runtime',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();source=Path(__file__).resolve().parents[1]
    version=next(n.value.value for n in ast.parse((source/'BMD_Randomizer.py').read_text()).body
                 if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='VERSION' for t in n.targets))
    assert args.exe.read_bytes()[:2]==b'MZ'
    for name in ('python.exe','pythonw.exe','python313.dll','python313.zip','python313._pth','DLLs/_tkinter.pyd',
                 'DLLs/tk86t.dll','DLLs/tcl86t.dll','tcl/tcl8.6/init.tcl','tcl/tk8.6/tk.tcl',
                 'Lib/site-packages/websockets/sync/client.py','Lib/site-packages/certifi/cacert.pem'):
        assert (args.python_runtime/name).is_file(),name
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)/f'Bunny Must Randomize v{version}';app=root/'App';app.mkdir(parents=True)
        shutil.copy2(args.exe,root/f'Bunny Must Randomize v{version}.exe');shutil.copy2(source/'README.txt' if (source/'README.txt').is_file() else source.parent/'README.txt',root/'README.txt')
        shutil.copy2(source.parent/'LICENSE',root/'LICENSE')
        for path in source.glob('*.py'):shutil.copy2(path,app/path.name)
        shutil.copy2(source/'start_launcher.pyw',app/'start_launcher.pyw')
        for name in ('assets','bmd_logic','tests'):
            shutil.copytree(source/name,app/name,ignore=shutil.ignore_patterns('__pycache__','maps','RoomCache','*.dat'))
        shutil.copytree(args.python_runtime,app/'Python',ignore=shutil.ignore_patterns('__pycache__','demos','test','tests','*.lib','.python*.dll.*'))
        world=source/'APWorld' if (source/'APWorld').is_dir() else source.parent/'APWorld'
        (root/'APWorld').mkdir()
        for name in ('SETUP.txt','bunny_must_die.apworld'):
            shutil.copy2(world/name,root/'APWorld'/name)
        assert (root/'APWorld'/'SETUP.txt').is_file()
        with ZipFile(root/'APWorld'/'bunny_must_die.apworld') as bundled_world:
            assert bundled_world.read('bunny_must_die/LICENSE') == (root/'LICENSE').read_bytes()
            assert bundled_world.read('bunny_must_die/docs/setup_en.md') == (root/'APWorld'/'SETUP.txt').read_bytes()
        docs=app/'Docs';docs.mkdir()
        for name in ('CHANGELOG.txt','VALIDATION.txt'):
            path=source/name if (source/name).is_file() else source/'Docs'/name
            if path.is_file():shutil.copy2(path,docs/name)
        build=app/'Build';build.mkdir()
        for name in ('launcher.c','package_windows.py','hooks.S','build.py','entrances.S','build_entrances.py','boss_rush.c','boss_rush.S','build_rush.py','verify_rush.py','rush_probe.c'):
            shutil.copy2(Path(__file__).parent/name,build/name)
        files=sorted(p for p in root.rglob('*') if p.is_file())
        assert not list((app/'assets').rglob('*.dat'))
        assert len((app/'assets'/'map-sha256.txt').read_text().splitlines())==174
        assert not (app/'ap_offline.py').exists()
        assert not (app/'location_map.py').exists() and not (app/'location_map_model.py').exists()
        assert (app/'ap_hints.py').is_file()
        for p in files:
            if p.suffix in ('.py','.pyw'):ast.parse(p.read_text(encoding='utf-8-sig'),str(p))
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with ZipFile(args.output,'w',ZIP_DEFLATED,compresslevel=9) as archive:
            for p in files:archive.write(p,str(p.relative_to(root.parent)))
    with ZipFile(args.output) as archive:assert archive.testzip() is None
    print(json.dumps({'path':str(args.output.resolve()),'bytes':args.output.stat().st_size,
                      'sha256':hashlib.sha256(args.output.read_bytes()).hexdigest(),'files':len(files)}))


if __name__=='__main__':main()

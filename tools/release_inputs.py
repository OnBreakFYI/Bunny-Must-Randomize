"""Prepare v1.0 build inputs from the published archive or this checkout."""
import argparse
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def prepare_maps(archive):
    target = ROOT / 'App/assets/maps'
    lines = (ROOT / 'tools/map-sha256.txt').read_text().splitlines()
    with ZipFile(archive) as package, TemporaryDirectory(dir=target.parent) as tmp:
        for line in lines:
            digest, name = line.split('  ')
            data = package.read('Bunny Must Randomize v1.0/App/assets/maps/' + name)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f'Unexpected v1.0 room data for {name}')
            (Path(tmp) / name).write_bytes(data)
        target.mkdir(exist_ok=True)
        for room in Path(tmp).iterdir():
            os.replace(room, target / room.name)


def build_world():
    root = ROOT / 'APWorld'
    with TemporaryDirectory(dir=root) as tmp:
        archive = Path(tmp) / 'bunny_must_die.apworld'
        with ZipFile(archive, 'w', ZIP_DEFLATED) as package:
            package.write(ROOT / 'LICENSE', 'bunny_must_die/LICENSE')
            for path in sorted((root / 'bunny_must_die').rglob('*')):
                if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                    package.write(path, path.relative_to(root))
        os.replace(archive, root / archive.name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('maps').add_argument('archive', type=Path)
    commands.add_parser('apworld')
    args = parser.parse_args()
    if args.command == 'maps':
        prepare_maps(args.archive)
    else:
        build_world()

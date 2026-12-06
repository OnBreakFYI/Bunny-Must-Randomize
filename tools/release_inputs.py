"""Prepare v1.0 build inputs from the published archive or this checkout."""
import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def prepare_maps(game_folder):
    import sys
    sys.path.insert(0, str(ROOT / 'App'))
    from game_map_assets import ROOM_CACHE, prepare_room_files
    prepare_room_files(game_folder, ROOM_CACHE)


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
    commands.add_parser('maps').add_argument('game_folder', type=Path)
    commands.add_parser('apworld')
    args = parser.parse_args()
    if args.command == 'maps':
        prepare_maps(args.game_folder)
    else:
        build_world()

"""Read only the map artwork and room headers from the user's DX v4 archive.

No game artwork is shipped with the launcher. The cache is generated locally.
"""
import hashlib
import json
import struct
from pathlib import Path


from install_layout import layout

ROOM_CACHE = layout(Path(__file__).resolve().parent)[1] / "RoomCache"


class MapAssetError(ValueError):
    pass


def crypt_room(data, number):
    out = bytearray(data)
    seed = number
    for pos in range(0, len(out), 4):
        seed = (seed * 0x41C64E6D + 0x33BD) & 0xffffffff
        high = seed & 0xffff
        seed = (seed * 0x41C64E6D + 0x33BD) & 0xffffffff
        value = struct.unpack_from('<I', out, pos)[0] ^ ((high << 16) | (seed & 0xffff))
        struct.pack_into('<I', out, pos, value)
    return bytes(out)


class MapArchive:
    def __init__(self, path):
        self.data = Path(path).read_bytes()
        if not 28 <= len(self.data) <= 64 * 1024 * 1024:
            raise MapAssetError('Unsupported map archive size.')
        key = bytearray(self.data[:12])
        key[0] ^= ord('D'); key[1] ^= ord('X'); key[2] ^= 4; key[8] ^= 28
        index_offset = struct.unpack_from('<I', self.data, 12)[0] ^ int.from_bytes(key[:4], 'little')
        index_size = len(self.data) - index_offset
        if not 28 < index_offset < len(self.data) or not 16 <= index_size <= 1024 * 1024:
            raise MapAssetError('The game map archive is not the supported DX v4 format.')
        for i in range(4):key[4+i] ^= (index_size >> (8*i)) & 255
        self.key = bytes(key)
        signature, version, size, self.base, offset, self.files, self.dirs, _ = struct.unpack(
            '<HHIIIIII', self.decrypt(self.data[:28], 0))
        if (signature, version, size, offset) != (0x5844, 4, index_size, index_offset):
            raise MapAssetError('Cannot decode the game map archive.')
        self.index = self.decrypt(self.data[offset:], offset)
        self.entries = {}
        self._walk('', 0, set())

    def decrypt(self, data, offset):
        return bytes(value ^ self.key[(offset+i) % 12] for i, value in enumerate(data))

    def _name(self, offset):
        if not 0 <= offset < len(self.index)-4:raise MapAssetError('Invalid archive filename.')
        start = offset + struct.unpack_from('<H', self.index, offset)[0] * 4 + 4
        end = self.index.find(b'\0', start)
        if end < start:raise MapAssetError('Invalid archive filename.')
        return self.index[start:end].decode('cp932')

    def _walk(self, root, offset, visited):
        if offset in visited:raise MapAssetError('Invalid archive directory loop.')
        visited.add(offset)
        own, parent, count, table = struct.unpack_from('<iiII', self.index, self.dirs+offset)
        if count > 4096:raise MapAssetError('Invalid archive file count.')
        if own != -1 and parent != -1:
            root += '/' + self._name(struct.unpack_from('<I', self.index, self.files+own)[0])
        for i in range(count):
            pos = self.files + table + i*44
            name, attributes = struct.unpack_from('<II', self.index, pos)
            address, size, packed = struct.unpack_from('<IIi', self.index, pos+32)
            if attributes & 16:
                self._walk(root, address, visited)
            else:
                start = self.base + address
                length = size if packed == -1 else packed
                if length < 0 or start+length > len(self.data):raise MapAssetError('Invalid archive data range.')
                self.entries[(root+'/'+self._name(name)).strip('/').lower()] = (start, size, packed)

    def read(self, name, prefix=None):
        if name.lower() not in self.entries:raise MapAssetError('Missing map asset: '+name)
        start, size, packed = self.entries[name.lower()]
        # The supported game's PNG and room entries are stored uncompressed.
        if packed != -1:raise MapAssetError('Unsupported compressed map asset: '+name)
        length = size if prefix is None else min(prefix, size)
        return self.decrypt(self.data[start:start+length], start)


def extract_maps(folder, cache):
    archive_path = Path(folder)/'bmddat.dat'
    cache = Path(cache)
    archive = MapArchive(archive_path)
    art = archive.read('bmd02.png')
    if not art.startswith(b'\x89PNG\r\n\x1a\n'):raise MapAssetError('Invalid map texture.')
    rooms = {}
    for mode, count in ((0,86),(1,87)):
        mode_rooms = {}
        for room in range(count):
            number = room if mode == 0 else room+88
            header = struct.unpack('<16i', crypt_room(archive.read(f'map{number:03}.dat',64),number))
            x,y,w,h = header[8:12]
            if not (0 <= x <= 28 and 0 <= y <= 27 and 1 <= w <= 12 and 1 <= h <= 12
                    and x+w <= 29 and y+h <= 27 and header[1]>0 and header[2]>0):
                raise MapAssetError(f'Invalid room layout: mode {mode}, room {room}.')
            mode_rooms[str(room)] = dict(x=x,y=y,w=w,h=h,width=header[1]*16,height=header[2]*16)
        rooms[str(mode)] = mode_rooms
    cache.mkdir(parents=True,exist_ok=True)
    # Atomic writes, inside client data only; the original archive stays untouched.
    for name,data in [('map_texture.png',art),('rooms.json',json.dumps(rooms).encode())]:
        path=cache/name;tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_bytes(data);tmp.replace(path)
    return rooms, cache/'map_texture.png', hashlib.sha256(art).hexdigest()


def prepare_room_files(game_folder, destination):
    """Populate or repair the private cache from the supported Steam install."""
    from tempfile import TemporaryDirectory

    manifest = Path(__file__).with_name('assets') / 'map-sha256.txt'
    checks = [line.split() for line in manifest.read_text(encoding='ascii').splitlines()]
    destination = Path(destination)
    missing = []
    for digest, name in checks:
        path = destination / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            missing.append((digest, name))
    if not missing:
        return

    archive = MapArchive(Path(game_folder) / 'bmddat.dat')
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination) as staging:
        for digest, name in missing:
            room = archive.read(name)
            if hashlib.sha256(room).hexdigest() != digest:
                raise MapAssetError(f'{name} does not match the supported Steam edition. '
                                    'Verify the installed game files in Steam and select its folder again.')
            (Path(staging) / name).write_bytes(room)
        for _, name in missing:
            (Path(staging) / name).replace(destination / name)

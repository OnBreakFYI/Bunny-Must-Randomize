"""Seeded Bunny weapon assignments in native room object records."""
import random
import struct

MODES = ('Vanilla', 'Shuffle by Type', 'Randomize Each Spawn')
WEAPONS = (1, 2, 3, 4, 5)


class TorchShuffle:
    def __init__(self, seed, mode):
        if mode not in MODES:
            raise ValueError('Unknown local weapon mode')
        self.mode = mode
        self.rng = random.Random(f'BMD-local-weapons|{mode}|{seed}')
        self.by_type = {}
        if mode == 'Shuffle by Type':
            while True:
                order = self.rng.sample(WEAPONS, len(WEAPONS))
                if all(before != after for before, after in zip(WEAPONS, order)):
                    self.by_type = dict(zip(WEAPONS, order))
                    break

    def apply(self, room, data):
        width, height = struct.unpack_from('<II', data, 4)
        objects = 128 + width * height * 4
        assignments = []
        for slot in range(120):
            offset = objects + slot * 16
            kind, x, y, original = struct.unpack_from('<4I', data, offset)
            if kind != 10 or original not in WEAPONS:
                continue
            if self.mode == 'Shuffle by Type':
                assigned = self.by_type[original]
            elif self.mode == 'Randomize Each Spawn':
                assigned = self.rng.choice(WEAPONS)
            else:
                assigned = original
            struct.pack_into('<I', data, offset + 12, assigned)
            assignments.append(dict(room=room, slot=slot, x=x, y=y, original=original, assigned=assigned))
        return assignments

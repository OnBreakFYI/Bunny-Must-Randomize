"""A held OS file lock protects one installation's runtime across launchers."""
import os
from pathlib import Path


class InstanceLock:
    def __init__(self, root):
        directory = Path(root) / 'Client_State'
        directory.mkdir(parents=True, exist_ok=True)
        self.file = (directory / 'launcher.lock').open('a+b')
        if self.file.tell() == 0:
            self.file.write(b'\0'); self.file.flush()
        self.file.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.file.close()
            raise RuntimeError('This launcher folder is already in use. Close its other launcher window first. '
                               'If no window is visible, end its leftover pythonw.exe process in Task Manager, '
                               'then try again. Deleting launcher.lock will not stop the other process.') from exc

    def close(self):
        if not self.file.closed:
            if os.name == 'nt':
                import msvcrt
                self.file.seek(0); msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
            self.file.close()

"""Independent guardian for exactly the game process launched by this client."""
import argparse
import ctypes
import json
import os
import time
from pathlib import Path

TIMEOUT = 20.0


class Health:
    """Allow a fresh heartbeat after the computer or guardian resumes."""
    def __init__(self, now):
        self.previous = now
        self.resume_until = 0

    def check(self, state, now, parent_alive=True):
        if now - self.previous > 5:
            self.resume_until = now + TIMEOUT
        self.previous = now
        if not parent_alive: return failure(state, now, False)
        if now < self.resume_until: return None
        return failure(state, now)


def failure(state, now, parent_alive=True, timeout=TIMEOUT):
    if not parent_alive: return 'The launcher closed or crashed.'
    if now - float(state.get('ui', 0)) > timeout: return 'The launcher stopped responding.'
    if now - float(state.get('monitor', 0)) > timeout: return 'Game monitoring stopped responding.'
    return None


def guard(game_pid, parent_pid, heartbeat, log):
    # Retain Windows process handles: a recycled PID can never target another app.
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    from ctypes import wintypes
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    game = kernel.OpenProcess(0x100000 | 0x1, False, game_pid)
    parent = kernel.OpenProcess(0x100000, False, parent_pid)
    if not game:
        if game: kernel.CloseHandle(game)
        if parent: kernel.CloseHandle(parent)
        raise OSError(ctypes.get_last_error(), 'Cannot open watchdog process handles')
    last = {'ui': time.monotonic(), 'monitor': time.monotonic()}
    health = Health(time.monotonic())
    try:
        while kernel.WaitForSingleObject(game, 0) == 258:
            try:
                candidate = json.loads(Path(heartbeat).read_text(encoding='utf-8'))
                if candidate.get('game_pid') == game_pid: last = candidate
            except (OSError, ValueError): pass  # Atomic replace can briefly fail on Windows.
            why = health.check(last, time.monotonic(), bool(parent) and kernel.WaitForSingleObject(parent, 0) == 258)
            if why:
                # Shutdown closes no unrelated game/window and never writes a game save.
                if not kernel.TerminateProcess(game, 1):
                    raise OSError(ctypes.get_last_error(), 'Cannot stop unmonitored game')
                message = why + ' The randomizer game was closed to prevent untracked pickups. Restart the launcher and load your last in-game save.'
                with Path(log).open('a', encoding='utf-8') as stream:
                    stream.write(time.strftime('[%H:%M:%S] WATCHDOG: ') + message + '\n')
                ctypes.windll.user32.MessageBoxW(None, message, 'Bunny Must Die — monitoring stopped', 0x30)
                return
            time.sleep(0.5)
    finally:
        kernel.CloseHandle(game)
        if parent: kernel.CloseHandle(parent)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--game', type=int, required=True)
    p.add_argument('--parent', type=int, required=True)
    p.add_argument('--heartbeat', required=True)
    p.add_argument('--log', required=True)
    a = p.parse_args()
    try: guard(a.game, a.parent, a.heartbeat, a.log)
    except Exception as exc:
        with Path(a.log).open('a', encoding='utf-8') as stream:
            stream.write(time.strftime('[%H:%M:%S] WATCHDOG ERROR: ') + str(exc) + '\n')

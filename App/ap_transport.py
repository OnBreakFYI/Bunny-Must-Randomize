"""Archipelago JSON transport. No UI or game memory access in this thread."""
import json
import queue
import threading
from urllib.parse import urlparse, urlunparse
import ssl
import time


def server_uri(address):
    address = address.strip().replace('archipelago://', 'ws://', 1)
    if '://' not in address:
        host = address.split(':', 1)[0].lower()
        address = ('wss://' if host == 'archipelago.gg' or host.endswith('.archipelago.gg') else 'ws://') + address
    parsed = urlparse(address)
    if parsed.scheme not in ('ws','wss') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Use host:port or a ws:// / wss:// server address.')
    if parsed.path not in ('', '/') or parsed.query or parsed.fragment:
        raise ValueError('Use the room host:port, not its webpage address.')
    if parsed.port is None:
        parsed = parsed._replace(netloc=parsed.netloc + ':38281')
    return urlunparse(parsed)


def summary(packet):
    cmd = packet.get('cmd', '?')
    if cmd == 'Connect': return 'Connect (credentials hidden)'
    if cmd in ('LocationChecks', 'LocationScouts'):
        return f"{cmd}: {packet.get('locations', [])}"
    if cmd == 'ReceivedItems': return f"ReceivedItems: index {packet.get('index')}, {len(packet.get('items', []))} item(s)"
    if cmd in ('DataPackage', 'Connected', 'RoomInfo'):
        return cmd
    if cmd == 'Say': return 'Say: ' + packet.get('text', '')
    if cmd == 'Bounce': return 'Bounce: ' + str(packet.get('tags', []))
    return cmd


class APConnection:
    def __init__(self, address, name, password, uuid):
        from websockets.sync.client import connect
        self.connect = connect
        self.last_receive = None
        self.secure_context = None
        self.uri = server_uri(address)
        self.name, self.password, self.uuid = name.strip(), password, uuid
        if not self.name: raise ValueError('Enter your Archipelago slot name.')
        self.events = queue.Queue(); self.outgoing = queue.Queue()
        self.stop_event = threading.Event(); self.authenticated = False
        self.socket = None; self.seed_name = None
        self.thread = threading.Thread(target=self._run, daemon=True)
    def start(self): self.thread.start()
    def send(self, packet):
        if self.authenticated:
            self.outgoing.put(packet); return True
        return False
    def close(self):
        self.stop_event.set(); self.authenticated = False
        if self.socket:
            try: self.socket.close()
            except Exception: pass
    def _trace(self, direction, packet):
        self.events.put({'cmd':'ClientTrace','text': f'{direction} {summary(packet)}'})

    def _open(self):
        from websockets.exceptions import InvalidMessage
        import certifi
        kwargs = dict(open_timeout=10, close_timeout=2, max_size=16*1024*1024)
        if self.uri.startswith('wss://'):
            kwargs['ssl_context'] = self.secure_context or ssl.create_default_context(cafile=certifi.where())
        try:
            return self.connect(self.uri, **kwargs)
        except (EOFError, InvalidMessage):
            if not self.uri.startswith('ws://'): raise
            self.uri = 'wss://' + self.uri[5:]
            self.events.put({'cmd':'ClientStatus','text':'Retrying with a secure connection…'})
            kwargs['ssl_context'] = self.secure_context or ssl.create_default_context(cafile=certifi.where())
            return self.connect(self.uri, **kwargs)

    def _run(self):
        backoff = 1
        while not self.stop_event.is_set():
            try:
                self.events.put({'cmd':'ClientStatus','text':f'Connecting to {self.uri}…'})
                with self._open() as ws:
                    self.socket = ws
                    while not self.stop_event.is_set():
                        while True:
                            try: outgoing = self.outgoing.get_nowait()
                            except queue.Empty: break
                            self._trace("SEND", outgoing)
                            ws.send(json.dumps([outgoing]))
                        try: raw = ws.recv(timeout=0.2)
                        except TimeoutError: continue
                        self.last_receive = time.monotonic()
                        packets = json.loads(raw)
                        if not isinstance(packets,list): raise ValueError('Malformed server packet.')
                        for packet in packets:
                            packet = dict(packet, _received_at=time.time())
                            self._trace('RECV', packet)
                            cmd = packet.get('cmd')
                            if cmd=='RoomInfo':
                                self.seed_name = packet['seed_name']
                                self._trace('SEND', {'cmd':'Connect'})
                                ws.send(json.dumps([{'cmd':'Connect','password':self.password,
                                    'game':'Bunny Must Die! Chelsea and the 7 Devils','name':self.name,'uuid':self.uuid,
                                    'version':{'major':0,'minor':6,'build':7,'class':'Version'},
                                    'items_handling':7,'tags':[],'slot_data':True}]))
                            elif cmd=='Connected':
                                packet = dict(packet, seed_name=self.seed_name)
                                self.authenticated = True; backoff = 1
                            elif cmd=='ConnectionRefused':
                                self.events.put(packet); self.stop_event.set(); break
                            self.events.put(packet)
            except Exception as exc:
                if not self.stop_event.is_set():
                    self.events.put({'cmd':'ClientStatus','text':f'DISCONNECTED — {type(exc).__name__}: {exc}. Retrying in {backoff}s; checks are saved locally while monitoring is healthy.'})
            finally:
                self.authenticated = False; self.socket = None
                # Checks/Sync are rebuilt after authentication; never replay old DeathLinks.
                while True:
                    try: self.outgoing.get_nowait()
                    except queue.Empty: break
            if self.stop_event.wait(backoff): break
            backoff = min(backoff*2,30)

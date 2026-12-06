"""Workers publish data; only Tk's owner thread ever touches Tk."""
import collections
import threading


class UIBridge:
    def __init__(self):
        self.lock = threading.Lock()
        self.variables = {}
        self.lines = collections.deque(maxlen=2000)
        self.alerts = collections.deque(maxlen=10)

    def alert(self, message):
        with self.lock:self.alerts.append(message)

    def take_alerts(self):
        with self.lock:
            messages = list(self.alerts); self.alerts.clear()
        return messages

    def set(self, variable, value):
        with self.lock:
            self.variables[id(variable)] = (variable, value)

    def append(self, widget, line):
        with self.lock:
            self.lines.append((widget, line))

    def drain(self):
        with self.lock:
            variables = list(self.variables.values())
            self.variables.clear()
            lines = list(self.lines)
            self.lines.clear()
        return variables, lines

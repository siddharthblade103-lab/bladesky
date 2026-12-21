"""Win32 input for a single approved operation."""
import ctypes as c
import os
from ctypes import wintypes as w

from core import KEYS

try:
    api = c.windll.user32
    api.SetProcessDPIAware()
    api.GetForegroundWindow.restype = w.HWND
    api.WindowFromPoint.restype = w.HWND
    api.GetWindowThreadProcessId.argtypes = (w.HWND, c.POINTER(w.DWORD))
    send = api.SendInput
except (AttributeError, OSError):
    api = None


class Mouse(c.Structure):
    _fields_ = [("x", w.LONG), ("y", w.LONG), ("data", w.DWORD),
                ("flags", w.DWORD), ("time", w.DWORD), ("extra", c.c_void_p)]


class Keyboard(c.Structure):
    _fields_ = [("key", w.WORD), ("scan", w.WORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_void_p)]


class Payload(c.Union):
    _fields_ = [("mouse", Mouse), ("keyboard", Keyboard)]


class Input(c.Structure):
    _fields_ = [("kind", w.DWORD), ("payload", Payload)]


def execute(action):
    kind, value = action[:2]
    if any(api.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92)):
        raise RuntimeError("Release modifier keys.")
    if kind == "click":
        point = w.POINT(value, action[2])
        target = api.WindowFromPoint(point)
        events = [Input(0, Payload(mouse=Mouse(flags=f))) for f in (2, 4)]
    else:
        target = api.GetForegroundWindow()
        strokes = [(KEYS[value], 0, 0)] if kind == "key" else [
            (0, ord(char), 4) for char in value]
        events = [Input(1, Payload(keyboard=Keyboard(key, scan, flags | up)))
                  for key, scan, flags in strokes for up in (0, 2)]
    pid = w.DWORD()
    if not target or not api.GetWindowThreadProcessId(target, c.byref(pid)) or pid.value == os.getpid():
        raise RuntimeError("Choose another window.")
    if kind == "click" and not api.SetCursorPos(point.x, point.y):
        raise RuntimeError("Cannot move pointer.")
    batch = (Input * len(events))(*events)
    if send(len(events), batch, c.sizeof(Input)) != len(events):
        raise RuntimeError("Input blocked or incomplete.")

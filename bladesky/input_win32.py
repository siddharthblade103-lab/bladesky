import ctypes
import os
import threading
from ctypes import wintypes


class InputExecutionError(RuntimeError):
    pass


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


_KEY_CODES = {
    "alt": 0x12,
    "backspace": 0x08,
    "caps_lock": 0x14,
    "ctrl": 0x11,
    "delete": 0x2E,
    "down": 0x28,
    "end": 0x23,
    "enter": 0x0D,
    "esc": 0x1B,
    "home": 0x24,
    "insert": 0x2D,
    "left": 0x25,
    "pagedown": 0x22,
    "pageup": 0x21,
    "right": 0x27,
    "shift": 0x10,
    "space": 0x20,
    "tab": 0x09,
    "up": 0x26,
    "win": 0x5B,
}
_INPUT_MOUSE = 0
_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_UNICODE = 0x0004
_MOUSEEVENTF_MOVE = 0x0001
_MOUSEEVENTF_ABSOLUTE = 0x8000
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_WHEEL = 0x0800
_SM_CXSCREEN = 0
_SM_CYSCREEN = 1


def _virtual_key(key):
    key = key.lower()
    if key in _KEY_CODES:
        return _KEY_CODES[key]
    if len(key) == 1 and key.isascii() and key.isalnum():
        return ord(key.upper())
    if key.startswith("f") and key[1:].isdigit():
        number = int(key[1:])
        if 1 <= number <= 12:
            return 0x70 + number - 1
    raise InputExecutionError("Unsupported key: {}.".format(key))


class Win32InputExecutor:
    def __init__(self, screenshot_width, screenshot_height):
        if os.name != "nt":
            raise InputExecutionError("Input control is available only on Windows.")
        self.width = screenshot_width
        self.height = screenshot_height
        self.user32 = ctypes.windll.user32

    def _check_stopped(self, stop_event):
        if stop_event.is_set():
            raise InputExecutionError("Emergency stop requested.")

    def _send(self, inputs):
        array = (INPUT * len(inputs))(*inputs)
        sent = self.user32.SendInput(
            len(inputs), array, ctypes.sizeof(INPUT)
        )
        if sent != len(inputs):
            raise InputExecutionError(
                "Windows blocked or rejected input (SendInput accepted {} of {})."
                .format(sent, len(inputs))
            )

    def _key_input(self, key, key_up=False, unicode=False):
        flags = 0
        if key_up:
            flags |= _KEYEVENTF_KEYUP
        if unicode:
            flags |= _KEYEVENTF_UNICODE
            virtual_key = 0
            scan_code = key
        else:
            virtual_key = _virtual_key(key)
            scan_code = 0
        item = INPUT()
        item.type = _INPUT_KEYBOARD
        item.union.ki = KEYBDINPUT(
            virtual_key, scan_code, flags, 0, 0
        )
        return item

    def _mouse_input(self, x, y, flags, data=0):
        current_width = self.user32.GetSystemMetrics(_SM_CXSCREEN)
        current_height = self.user32.GetSystemMetrics(_SM_CYSCREEN)
        if (current_width, current_height) != (self.width, self.height):
            raise InputExecutionError(
                "Screen resolution changed after capture; request a new plan."
            )
        if not 0 <= x < self.width or not 0 <= y < self.height:
            raise InputExecutionError("Mouse coordinate is outside the screenshot.")
        absolute_x = int(x * 65535 / max(1, self.width - 1))
        absolute_y = int(y * 65535 / max(1, self.height - 1))
        item = INPUT()
        item.type = _INPUT_MOUSE
        item.union.mi = MOUSEINPUT(
            absolute_x,
            absolute_y,
            data,
            flags | _MOUSEEVENTF_MOVE | _MOUSEEVENTF_ABSOLUTE,
            0,
            0,
        )
        return item

    def execute(self, action, stop_event):
        self._check_stopped(stop_event)
        kind = action["action"]
        if kind in ("click", "double_click"):
            point = self._mouse_input(
                action["x"], action["y"], _MOUSEEVENTF_MOVE
            )
            count = 2 if kind == "double_click" else 1
            inputs = [point]
            for unused in range(count):
                inputs.append(self._mouse_input(
                    action["x"], action["y"], _MOUSEEVENTF_LEFTDOWN
                ))
                inputs.append(self._mouse_input(
                    action["x"], action["y"], _MOUSEEVENTF_LEFTUP
                ))
            self._send(inputs)
        elif kind == "type_text":
            for character in action["text"]:
                self._check_stopped(stop_event)
                encoded = character.encode("utf-16le")
                for index in range(0, len(encoded), 2):
                    code_unit = encoded[index] | (encoded[index + 1] << 8)
                    self._send(
                        [
                            self._key_input(code_unit, unicode=True),
                            self._key_input(code_unit, key_up=True, unicode=True),
                        ]
                    )
        elif kind == "key_press":
            self._send(
                [self._key_input(action["key"]), self._key_input(action["key"], True)]
            )
        elif kind == "hotkey":
            keys = action["keys"]
            inputs = [self._key_input(key) for key in keys]
            inputs.extend(self._key_input(key, True) for key in reversed(keys))
            self._send(inputs)
        elif kind == "scroll":
            self._send(
                [
                    self._mouse_input(
                        action["x"],
                        action["y"],
                        _MOUSEEVENTF_WHEEL,
                        action["amount"] & 0xFFFFFFFF,
                    )
                ]
            )
        elif kind == "wait":
            if stop_event.wait(action["seconds"]):
                raise InputExecutionError("Emergency stop requested.")
        elif kind == "done":
            return
        else:
            raise InputExecutionError("Unsupported action: {}.".format(kind))

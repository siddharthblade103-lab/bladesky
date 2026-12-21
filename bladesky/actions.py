import json
import math
import re


MAX_ACTIONS = 30
MAX_TEXT_LENGTH = 2000
MAX_WAIT_SECONDS = 10.0
MAX_SCROLL_AMOUNT = 1200

_ACTION_FIELDS = {
    "click": {"action", "x", "y"},
    "double_click": {"action", "x", "y"},
    "type_text": {"action", "text"},
    "key_press": {"action", "key"},
    "hotkey": {"action", "keys"},
    "scroll": {"action", "x", "y", "amount"},
    "wait": {"action", "seconds"},
    "done": {"action", "message"},
}
_NAMED_KEYS = {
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


class ActionPlanError(ValueError):
    pass


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ActionPlanError("JSON object contains duplicate keys.")
        result[key] = value
    return result


def _require_int(value, label, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ActionPlanError("{} must be an integer.".format(label))
    if not minimum <= value <= maximum:
        raise ActionPlanError(
            "{} must be between {} and {}.".format(label, minimum, maximum)
        )
    return value


def _validate_key(key):
    if not isinstance(key, str):
        raise ActionPlanError("Key names must be text.")
    normalized = key.lower()
    if normalized in _NAMED_KEYS:
        return normalized
    if re.fullmatch(r"[a-z0-9]", normalized):
        return normalized
    if re.fullmatch(r"f(?:[1-9]|1[0-2])", normalized):
        return normalized
    raise ActionPlanError("Unsupported key name: {!r}.".format(key))


def _validate_action(action, width, height):
    if not isinstance(action, dict):
        raise ActionPlanError("Each action must be a JSON object.")
    kind = action.get("action")
    if not isinstance(kind, str) or kind not in _ACTION_FIELDS:
        raise ActionPlanError("Action type is missing or unsupported.")
    if set(action) != _ACTION_FIELDS[kind]:
        raise ActionPlanError(
            "{} action has missing or unexpected fields.".format(kind)
        )

    result = dict(action)
    if kind in ("click", "double_click", "scroll"):
        result["x"] = _require_int(action["x"], "x", 0, width - 1)
        result["y"] = _require_int(action["y"], "y", 0, height - 1)
    if kind == "scroll":
        result["amount"] = _require_int(
            action["amount"], "amount", -MAX_SCROLL_AMOUNT, MAX_SCROLL_AMOUNT
        )
        if result["amount"] == 0:
            raise ActionPlanError("Scroll amount cannot be zero.")
    elif kind == "type_text":
        text = action["text"]
        if not isinstance(text, str) or not text or len(text) > MAX_TEXT_LENGTH:
            raise ActionPlanError(
                "Text must contain 1 to {} characters.".format(MAX_TEXT_LENGTH)
            )
        if "\x00" in text:
            raise ActionPlanError("Text cannot contain a NUL character.")
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            raise ActionPlanError("Text contains invalid Unicode.")
    elif kind == "key_press":
        result["key"] = _validate_key(action["key"])
    elif kind == "hotkey":
        keys = action["keys"]
        if not isinstance(keys, list) or not 2 <= len(keys) <= 4:
            raise ActionPlanError("A hotkey must contain 2 to 4 keys.")
        result["keys"] = [_validate_key(key) for key in keys]
    elif kind == "wait":
        seconds = action["seconds"]
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            raise ActionPlanError("Wait seconds must be a number.")
        if not math.isfinite(seconds) or not 0 <= seconds <= MAX_WAIT_SECONDS:
            raise ActionPlanError(
                "Wait seconds must be between 0 and {}.".format(MAX_WAIT_SECONDS)
            )
        result["seconds"] = float(seconds)
    elif kind == "done":
        message = action["message"]
        if not isinstance(message, str) or not message or len(message) > 500:
            raise ActionPlanError("Done message must contain 1 to 500 characters.")
        try:
            message.encode("utf-8")
        except UnicodeEncodeError:
            raise ActionPlanError("Done message contains invalid Unicode.")
    return result


def parse_action_plan(payload, width, height):
    if width < 1 or height < 1:
        raise ActionPlanError("Screenshot dimensions are invalid.")
    try:
        decoded = json.loads(payload, object_pairs_hook=_reject_duplicate_keys)
    except (TypeError, json.JSONDecodeError) as error:
        raise ActionPlanError("Model response is not valid JSON: {}".format(error))
    if not isinstance(decoded, dict) or set(decoded) != {"actions"}:
        raise ActionPlanError('Plan must be exactly {"actions": [...]} .')
    actions = decoded["actions"]
    if not isinstance(actions, list) or not actions or len(actions) > MAX_ACTIONS:
        raise ActionPlanError(
            "Plan must contain 1 to {} actions.".format(MAX_ACTIONS)
        )
    result = [_validate_action(action, width, height) for action in actions]
    done_indices = [
        index for index, action in enumerate(result) if action["action"] == "done"
    ]
    if done_indices and done_indices != [len(result) - 1]:
        raise ActionPlanError("A done action must be the final action.")
    return result


def execute_if_approved(action, approved, executor, stop_event):
    if not approved or stop_event.is_set():
        return False
    executor(action, stop_event)
    return True

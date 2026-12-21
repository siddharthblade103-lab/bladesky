import json
import os
import tempfile
from dataclasses import dataclass
from urllib.parse import urlparse


DEFAULT_BASE_URL = "https://api.openai.com/v1"
CONFIG_NAME = "config.json"


def config_directory():
    if os.name == "nt":
        root = os.environ.get("APPDATA")
        if not root:
            root = os.path.expanduser("~")
        return os.path.join(root, "BladeSky")
    root = os.environ.get("XDG_CONFIG_HOME")
    if not root:
        root = os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(root, "bladesky")


def config_path():
    return os.path.join(config_directory(), CONFIG_NAME)


@dataclass
class Config:
    base_url: str = DEFAULT_BASE_URL
    model: str = ""
    api_key: str = ""


def validate_config(config):
    base_url = config.base_url.strip()
    parsed = urlparse(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Base URL must be a complete http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError("Do not put credentials in the base URL.")
    if parsed.query or parsed.fragment:
        raise ValueError("Base URL cannot contain a query string or fragment.")
    if not config.model.strip():
        raise ValueError("Model name is required.")
    if not config.api_key.strip():
        raise ValueError("API key is required.")


def load_config(path=None):
    path = path or config_path()
    try:
        with open(path, "r", encoding="utf-8") as config_file:
            data = json.load(config_file)
    except FileNotFoundError:
        return Config()
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("Could not read settings at {}: {}".format(path, error))

    if not isinstance(data, dict):
        raise ValueError("Settings file must contain a JSON object.")
    allowed = {"base_url", "model", "api_key"}
    if set(data) - allowed:
        raise ValueError("Settings file contains unknown fields.")
    values = {}
    for field in allowed:
        value = data.get(field, getattr(Config(), field))
        if not isinstance(value, str):
            raise ValueError("Setting '{}' must be text.".format(field))
        values[field] = value
    return Config(**values)


def save_config(config, path=None):
    validate_config(config)
    path = path or config_path()
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    payload = {
        "base_url": config.base_url.strip().rstrip("/"),
        "model": config.model.strip(),
        "api_key": config.api_key.strip(),
    }
    descriptor, temporary_path = tempfile.mkstemp(
        prefix=".bladesky-", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as config_file:
            json.dump(payload, config_file, indent=2, sort_keys=True)
            config_file.write("\n")
        if os.name != "nt":
            os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, path)
        if os.name != "nt":
            os.chmod(path, 0o600)
    except Exception:
        try:
            os.unlink(temporary_path)
        except OSError:
            pass
        raise
    return path

"""Tiny persistent settings (settings.json next to the game). Failure to read or write is never an error."""
import json
import os

from . import config

PATH = os.environ.get("BINDAY_SETTINGS") or str(config.ROOT / "settings.json")
DEFAULTS = {"gyro_steer_mode": 0}        # 0 = off, 1 = on, 2 = on (reversed)


def load():
    data = dict(DEFAULTS)
    try:
        with open(PATH, encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            for k in DEFAULTS:
                if isinstance(saved.get(k), type(DEFAULTS[k])):
                    data[k] = saved[k]
    except (OSError, ValueError):
        pass
    return data


def save(data):
    try:
        with open(PATH, "w", encoding="utf-8") as f:
            json.dump({k: data[k] for k in DEFAULTS if k in data}, f, indent=2)
    except OSError:
        pass

"""Runtime settings stored in SQLite with validated ranges."""
from config import SETTING_SPEC
from database import db


def get_all():
    stored = {r["key"]: r["value"] for r in db.query_all("SELECT key, value FROM settings")}
    out = {}
    for key, (default, lo, hi) in SETTING_SPEC.items():
        try:
            out[key] = min(hi, max(lo, int(stored.get(key, default))))
        except (TypeError, ValueError):
            out[key] = default
    return out


def update(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid settings payload")
    clean = {}
    for key, value in data.items():
        if key not in SETTING_SPEC:
            raise ValueError(f"Unknown setting: {key}")
        _, lo, hi = SETTING_SPEC[key]
        try:
            n = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a whole number")
        if not lo <= n <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
        clean[key] = n
    with db.connection() as c:
        for k, v in clean.items():
            c.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                      "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))
    return get_all()

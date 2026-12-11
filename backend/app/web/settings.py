"""Local user settings (scan reader, Anthropic API key, model). Stored next to the workspaces
in DATA_DIR/settings.json (never in the repository) and applied to the process environment."""
from __future__ import annotations

import json
import os
from typing import Any

from .store import DATA_DIR

FILE = DATA_DIR / "settings.json"
KEYS = {"SCAN_READER": "tesseract", "SCAN_MODEL": "claude-opus-5-5", "ANTHROPIC_API_KEY": "",
        "SCAN_BASE_URL": "", "SCAN_API_KEY": "", "SCAN_DATA_LOCATION": "third_party"}


def load() -> dict[str, str]:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {k: str(data.get(k, os.environ.get(k, v))) for k, v in KEYS.items()}


def save(new: dict[str, Any]) -> None:
    cur = load()
    cur.update({k: str(v) for k, v in new.items() if k in KEYS})
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(FILE, 0o600)
    except OSError:
        pass
    apply(cur)


def apply(values: dict[str, str] | None = None) -> None:
    for k, v in (values or load()).items():
        if v:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)


def masked_key(name: str = "ANTHROPIC_API_KEY") -> str:
    k = load()[name]
    return ("••••••••" + k[-4:]) if len(k) > 8 else ("beállítva" if k else "")

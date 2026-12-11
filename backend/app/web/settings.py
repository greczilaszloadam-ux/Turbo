"""Local user settings: which AI engine reads scanned documents, and each engine's key, model
and endpoint. Stored next to the workspaces in DATA_DIR/settings.json (never in the
repository) and applied to the process environment as the SCAN_* variables that
app.extract.ocr reads. API keys are never sent back to the browser."""
from __future__ import annotations

import json
import os
import re
from typing import Any

from .store import DATA_DIR

FILE = DATA_DIR / "settings.json"

# Built-in engines. "claude" uses the Anthropic SDK; the others the OpenAI-compatible endpoint.
BUILTIN: dict[str, dict[str, str]] = {
    "openai": {"name": "OpenAI", "url": "https://api.openai.com/v1", "model": "gpt-6-luna"},
    "claude": {"name": "Claude", "url": "https://api.anthropic.com", "model": "claude-opus-5-5"},
    "gemini": {"name": "Gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gemini-4-carbon"},
}
# Offered in the model picker when the provider's own list cannot be fetched (no key, offline).
# Checked 2026-12-11; the live list from the provider replaces it once a key is set.
MODELS: dict[str, list[str]] = {
    "openai": ["gpt-6-luna", "gpt-6-sol", "gpt-6-astra"],
    "claude": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"],
    "gemini": ["gemini-4-carbon", "gemini-4-hydrogen", "gemini-4-neon", "gemini-3.8-flash", "gemini-3.5-flash-lite"],
}

# Flat keys kept for the scan reader (ocr.py, llm.py) and for older settings files.
KEYS = {"SCAN_READER": "tesseract", "SCAN_MODEL": "claude-opus-5-5", "ANTHROPIC_API_KEY": "",
        "SCAN_BASE_URL": "", "SCAN_API_KEY": "", "SCAN_DATA_LOCATION": "auto",
        "AI_ENABLED": "", "AI_ENGINE": "claude"}
NOT_ENV = {"ENGINES"}
LEGACY = "egyedi-korabbi"  # an OpenAI-compatible endpoint saved by the earlier settings page


def _read() -> dict[str, Any]:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load() -> dict[str, str]:
    data = _read()
    out = {k: str(data.get(k, os.environ.get(k, v))) for k, v in KEYS.items()}
    if "AI_ENABLED" not in data and out["SCAN_READER"] in ("claude", "openai_compatible"):
        # settings saved by the earlier page: keep the reader that was chosen there
        out["AI_ENABLED"] = "1"
        if out["SCAN_READER"] == "openai_compatible":
            url = out["SCAN_BASE_URL"].rstrip("/")
            out["AI_ENGINE"] = next((eid for eid, e in BUILTIN.items() if e["url"] == url), LEGACY)
    return out


def engines() -> dict[str, dict[str, str]]:
    """All engines (built-in first, then the user's own), each with name, url, model, key."""
    data = _read()
    stored = data.get("ENGINES") if isinstance(data.get("ENGINES"), dict) else {}
    flat = load()
    out: dict[str, dict[str, str]] = {}
    for eid, base in BUILTIN.items():
        cur = {**base, "key": "", **{k: str(v) for k, v in (stored.get(eid) or {}).items() if k in ("url", "model", "key")}}
        if eid == "claude" and not cur["key"]:
            cur["key"] = flat["ANTHROPIC_API_KEY"]  # migrate the earlier single Claude key
        cur["builtin"] = "1"
        out[eid] = cur
    if (LEGACY not in stored and flat["SCAN_READER"] == "openai_compatible" and flat["SCAN_BASE_URL"]
            and flat["SCAN_BASE_URL"].rstrip("/") not in {b["url"] for b in BUILTIN.values()}):
        from urllib.parse import urlparse
        stored = {**stored, LEGACY: {"name": urlparse(flat["SCAN_BASE_URL"]).hostname or "Saját végpont",
                                     "url": flat["SCAN_BASE_URL"], "model": flat["SCAN_MODEL"], "key": flat["SCAN_API_KEY"]}}
    for eid, e in stored.items():
        if eid not in BUILTIN and isinstance(e, dict) and e.get("name"):
            out[eid] = {"name": str(e["name"]), "url": str(e.get("url", "")), "model": str(e.get("model", "")),
                        "key": str(e.get("key", "")), "builtin": ""}
    return out


def public_engines() -> list[dict[str, str]]:
    """Engines for the page: no key, only whether one is set, plus where the data goes."""
    from ..llm import detect_location

    return [{"id": eid, "name": e["name"], "url": e["url"], "model": e["model"], "builtin": e["builtin"],
             "has_key": "1" if e["key"] else "", "location": detect_location(e["url"]),
             "models": list(dict.fromkeys(([e["model"]] if e["model"] else []) + MODELS.get(eid, [])))}
            for eid, e in engines().items()]


def _write(data: dict[str, Any]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(FILE, 0o600)
    except OSError:
        pass


def _derive(data: dict[str, Any]) -> None:
    """Translate the chosen engine into the SCAN_* values the scan reader uses."""
    all_e = engines() if FILE.exists() else {}
    eid = str(data.get("AI_ENGINE", "claude"))
    e = all_e.get(eid)
    if not data.get("AI_ENABLED") or not e:
        data["SCAN_READER"] = "tesseract"
        return
    data["SCAN_MODEL"] = e["model"]
    data["SCAN_DATA_LOCATION"] = "auto"
    if eid == "claude":
        data["SCAN_READER"] = "claude"
        data["ANTHROPIC_API_KEY"] = e["key"]
    else:
        data["SCAN_READER"] = "openai_compatible"
        data["SCAN_BASE_URL"] = e["url"]
        data["SCAN_API_KEY"] = e["key"]


def save(new: dict[str, Any]) -> None:
    """Save flat keys (AI_ENABLED, AI_ENGINE, or the older SCAN_* form)."""
    data = _read()
    data.update(load())
    data.update({k: str(v) for k, v in new.items() if k in KEYS})
    if "AI_ENABLED" in new or "AI_ENGINE" in new:
        _write(data)
        _derive(data)
    _write(data)
    apply({k: str(data.get(k, "")) for k in KEYS})


def save_engine(eid: str | None, *, name: str = "", url: str | None = None, model: str | None = None,
                key: str | None = None, clear_key: bool = False) -> str:
    """Create (eid=None) or update one engine. A blank key keeps the stored one. Returns the id."""
    data = _read()
    stored = data.get("ENGINES") if isinstance(data.get("ENGINES"), dict) else {}
    if eid is None:
        base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "motor"
        eid, i = "egyedi-" + base, 2
        while eid in stored or eid in BUILTIN:
            eid, i = f"egyedi-{base}-{i}", i + 1
        stored[eid] = {"name": name.strip()[:60]}
    if eid not in stored and eid in BUILTIN:
        stored[eid] = {}
    if eid not in stored and eid == LEGACY and LEGACY in engines():
        stored[eid] = {k: v for k, v in engines()[LEGACY].items() if k in ("name", "url", "model", "key")}
    if eid not in stored:
        raise KeyError(eid)
    e = stored[eid]
    if url is not None and eid != "claude":
        url = url.strip()
        if url and not re.match(r"^https?://[^\s]+$", url):
            raise ValueError("A végpont címe http:// vagy https:// kezdetű legyen.")
        e["url"] = url.rstrip("/")
    if model is not None and model.strip():
        e["model"] = model.strip()[:120]
    if clear_key:
        e["key"] = ""
        if eid == "claude":
            data["ANTHROPIC_API_KEY"] = ""
    elif key and key.strip():
        e["key"] = key.strip()
    data["ENGINES"] = stored
    _write(data)
    if load()["AI_ENGINE"] == eid:
        save({"AI_ENGINE": eid})  # re-derive SCAN_* for the active engine
    else:
        apply()
    return eid


def delete_engine(eid: str) -> None:
    if eid in BUILTIN:
        raise ValueError("Beépített motor nem törölhető.")
    data = _read()
    stored = data.get("ENGINES") if isinstance(data.get("ENGINES"), dict) else {}
    stored.pop(eid, None)
    data["ENGINES"] = stored
    _write(data)
    if load()["AI_ENGINE"] == eid:
        save({"AI_ENGINE": "claude", "AI_ENABLED": ""})


def apply(values: dict[str, str] | None = None) -> None:
    for k, v in (values or load()).items():
        if k in NOT_ENV:
            continue
        if v:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)


def masked_key(name: str = "ANTHROPIC_API_KEY") -> str:
    """Only whether a key is set; the key itself (even its end) never goes to the page."""
    return "beállítva" if load()[name] else ""


def fetch_models(eid: str, timeout: float = 8) -> list[str]:
    """The provider's own model list, with the stored key. Raises on any failure."""
    import urllib.request

    e = engines()[eid]
    if eid == "claude":
        req = urllib.request.Request("https://api.anthropic.com/v1/models?limit=100",
                                     headers={"x-api-key": e["key"], "anthropic-version": "2023-06-01"})
    else:
        headers = {"Authorization": f"Bearer {e['key']}", "api-key": e["key"]} if e["key"] else {}
        req = urllib.request.Request(e["url"].rstrip("/") + "/models", headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - URL from the user's own settings
        raw = json.loads(r.read())
    ids = [str(m.get("id", "")) for m in raw.get("data", raw.get("models", [])) if isinstance(m, dict)]
    ids = [i.removeprefix("models/") for i in ids if i]
    if eid == "openai":  # the list also holds audio, embedding and image models
        ids = [i for i in ids if re.match(r"^(gpt-|o\d)", i)
               and not any(x in i for x in ("audio", "realtime", "tts", "transcribe", "embedding", "image", "search", "moderation", "live"))]
    if eid == "gemini":
        ids = [i for i in ids if i.startswith("gemini") and "embedding" not in i]
    return sorted(set(ids), key=lambda i: (not i.startswith(("gpt-", "claude-", "gemini-")), [-ord(ch) for ch in i]))

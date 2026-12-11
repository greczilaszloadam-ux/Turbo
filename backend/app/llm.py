"""Configurable LLM provider (optional). Never used by the calculation engine.

LLM_PROVIDER = none (default) | ollama | openai_compatible | anthropic
The provider may only interpret documents the rule parsers could not read; its output
always lands as 'needs_review' and must be approved by a human.
"""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Any

PROVIDERS = {
    "none": {"label": "kikapcsolva – csak szabályalapú kinyerés és helyi OCR", "location": "local"},
    "ollama": {"label": "helyi nyílt modell (Ollama)", "location": "local"},
    "openai_compatible": {"label": "OpenAI-kompatibilis végpont", "location": os.environ.get("LLM_DATA_LOCATION", "third_party")},
    "anthropic": {"label": "Anthropic Claude API", "location": "third_party"},
}
LOCATION_HU = {"local": "Az adatok nem hagyják el ezt a gépet.", "eu": "Az adatok EU-s szolgáltatóhoz kerülnek feldolgozásra.",
               "third_party": "FIGYELEM: a nem felismert dokumentumok szövege harmadik fél szolgáltatóhoz kerül."}


def provider_name() -> str:
    p = os.environ.get("LLM_PROVIDER", "none").strip().lower()
    return p if p in PROVIDERS else "none"


EU_HOSTS = ("eu.api.openai.com", "api.mistral.ai", "api.scaleway.ai", "api.aleph-alpha.com", "api.deepl.com")
EU_MARKERS = ("westeurope", "northeurope", "francecentral", "germanywestcentral", "swedencentral", "italynorth",
              "polandcentral", "spaincentral", "europe-west", "europe-north", "europe-central", "europe-southwest",
              "eu-central", "eu-west", "eu-north", "eu-south", ".eu-", "-eu.", ".eu.", "ionos", "ovh", "openai.azure.eu")


def detect_location(base_url: str) -> str:
    """Where the data goes, from the endpoint address alone (a model cannot reliably tell
    where it is hosted): 'local', 'eu' or 'third_party' (outside the EU, or unknown, which
    gets the stricter warning)."""
    import ipaddress
    from urllib.parse import urlparse

    host = (urlparse(base_url).hostname or "").lower()
    if not host:
        return "third_party"
    if host in ("localhost", "host.docker.internal", "ollama") or host.endswith((".local", ".localhost", ".lan", ".internal")):
        return "local"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback or ip.is_private or ip.is_link_local:
            return "local"
    except ValueError:
        pass
    if host in EU_HOSTS or host.endswith(".eu") or any(m in host for m in EU_MARKERS):
        return "eu"
    return "third_party"


def provider_info() -> dict[str, str]:
    p = provider_name()
    loc = PROVIDERS[p]["location"]
    sr = os.environ.get("SCAN_READER", "").strip().lower()
    if sr == "openai_compatible":
        loc = os.environ.get("SCAN_DATA_LOCATION", "auto")
        if loc == "auto":
            loc = detect_location(os.environ.get("SCAN_BASE_URL", ""))
        notices = {"local": "A szkennelt dokumentumokat a helyi OCR olvassa, bizonytalan esetben egy helyi modell; az adatok nem hagyják el a gépet.",
                   "eu": "Ha a helyi OCR bizonytalan, a szkennelt kép EU-s AI-szolgáltatóhoz kerül olvasásra.",
                   "third_party": "FIGYELEM: ha a helyi OCR bizonytalan, a szkennelt kép külső AI-szolgáltatóhoz kerül olvasásra (" + os.environ.get("SCAN_BASE_URL", "") + ")."}
        return {"name": "ai-scan", "label": "Helyi OCR, bizonytalan esetben AI olvassa a képet (" + os.environ.get("SCAN_MODEL", "") + ")",
                "location": loc if loc in notices else "third_party", "notice": notices.get(loc, notices["third_party"]),
                "model": os.environ.get("SCAN_MODEL", "")}
    if sr == "claude":
        return {"name": "claude-scan", "label": "Helyi OCR, bizonytalan esetben Claude olvassa a képet (Anthropic API)", "location": "third_party",
                "notice": "FIGYELEM: ha a helyi OCR bizonytalan, a szkennelt kép az Anthropic (Claude) szolgáltatóhoz kerül olvasásra.",
                "model": os.environ.get("SCAN_MODEL", "claude-opus-5-5")}
    return {"name": p, "label": PROVIDERS[p]["label"], "location": loc, "notice": LOCATION_HU.get(loc, LOCATION_HU["third_party"]),
            "model": os.environ.get("LLM_MODEL", "")}


SCHEMA_HINT = ('Válaszolj kizárólag JSON-nal: {"doc_type": "electricity_invoice|gas_invoice|heat_invoice|water_invoice|lpg_invoice|other", '
               '"period_start": "YYYY-MM-DD", "period_end": "YYYY-MM-DD", "quantity": szám, "unit": "kWh|MJ|GJ|m3|kg|l|db", "source_text": "a sor, ahonnan az értéket vetted"}. '
               "Ha egy érték nem szerepel a szövegben, null. Ne becsülj, ne számolj.")


def extract_json(text: str) -> dict[str, Any] | None:
    """Ask the configured model for a structured reading of an unrecognised document. None if disabled."""
    p = provider_name()
    if p == "none":
        return None
    prompt = f"{SCHEMA_HINT}\n\nDOKUMENTUM:\n{text[:12000]}"
    model = os.environ.get("LLM_MODEL", "")
    if p == "ollama":
        url = os.environ.get("OLLAMA_URL", "http://ollama:11434") + "/api/generate"
        body = {"model": model or "llama3.1", "prompt": prompt, "format": "json", "stream": False}
        raw = _post(url, body, {})
        return json.loads(raw.get("response", "{}"))
    if p == "openai_compatible":
        url = os.environ["LLM_BASE_URL"].rstrip("/") + "/chat/completions"
        body = {"model": model, "messages": [{"role": "user", "content": prompt}], "response_format": {"type": "json_object"}, "temperature": 0}
        raw = _post(url, body, {"Authorization": f"Bearer {os.environ['LLM_API_KEY']}"})
        return json.loads(raw["choices"][0]["message"]["content"])
    if p == "anthropic":
        body = {"model": model or "claude-sonnet-5-5", "max_tokens": 1024, "messages": [{"role": "user", "content": prompt}]}
        raw = _post("https://api.anthropic.com/v1/messages", body, {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
        txt = "".join(b.get("text", "") for b in raw.get("content", []))
        return json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
    return None


def _post(url: str, body: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310 - URL from operator config
        return json.loads(r.read())

# ESG Intelligence Platform – VSME alapmodul és beszállítói ESG-kérdőív KKV-knak

Status: Phase 1 (requirements & design). See `docs/`.

Implemented so far: `backend/app/export` – MKIK-ESG-2026 field registry, JSON/CSV serialisation and validation,
tested against the official `mezok.json` and `ellenorzo.py` (vendored in `backend/vendor/`).

```
cd backend && python3 -m pytest -q
```

Emission factors in `backend/app/calc/data/` are the HackX competition convention, **not official national factors**.

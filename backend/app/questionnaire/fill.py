"""Fill a configurable supplier questionnaire template from indicator results."""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from ..calc.engine import Result

TEMPLATE_DIR = Path(__file__).parent / "templates"


@dataclass
class FilledAnswer:
    id: str
    area: str
    text: str
    answer: str
    unit: str
    source_fields: list[str]
    origin: str  # calculated | manual | missing
    status: str
    caveat: str = ""


def load_template(path: Path | None = None) -> dict[str, Any]:
    p = path or TEMPLATE_DIR / "mkik_k01_k22.json"
    tpl = json.loads(p.read_text(encoding="utf-8"))
    for q in tpl["questions"]:
        if not {"id", "text", "type", "source"} <= q.keys():
            raise ValueError(f"Hibás kérdőív-sablon: {q}")
    return tpl


def _fmt(v: Any, decimals: int) -> str:
    if isinstance(v, bool):
        return "Igen" if v else "Nem"
    d = Decimal(str(v)).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    s = f"{d:,.{decimals}f}".replace(",", " ").replace(".", ",")
    return s


def fill(tpl: dict[str, Any], results: dict[str, Result]) -> list[FilledAnswer]:
    out: list[FilledAnswer] = []
    for q in tpl["questions"]:
        src = q["source"]
        if "field" in src:
            fids = [src["field"]]
            r = results.get(src["field"])
            if r is None or r.origin == "missing":
                out.append(FilledAnswer(q["id"], q.get("area", ""), q["text"], "— (hiányzik)", q.get("unit", ""), fids, "missing", "missing", q.get("caveat", "")))
                continue
            v = r.value if q["type"] != "bool" else bool(r.value)
            out.append(FilledAnswer(q["id"], q.get("area", ""), q["text"], _fmt(v, q.get("decimals", 0)), q.get("unit", ""), fids, r.origin, r.status, q.get("caveat", "")))
        elif "any_positive" in src:
            fids = src["any_positive"]
            rs = [results.get(f) for f in fids]
            if any(r is None or r.origin == "missing" for r in rs):
                out.append(FilledAnswer(q["id"], q.get("area", ""), q["text"], "— (hiányzik)", "", fids, "missing", "missing", q.get("caveat", "")))
                continue
            v = any(Decimal(str(r.value)) > 0 for r in rs if r is not None)
            out.append(FilledAnswer(q["id"], q.get("area", ""), q["text"], _fmt(v, 0), "", fids, "manual", min((r.status for r in rs if r), default="validated"), q.get("caveat", "")))
    return out

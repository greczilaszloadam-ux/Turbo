"""VSME Basic Module report (Hungarian) and questionnaire PDF via Jinja2 + WeasyPrint."""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..calc.engine import Result
from ..export.fields import FIELDS_BY_ID, FieldType

TEMPLATES = Path(__file__).parent / "templates"
env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))

ORIGIN_HU = {"calculated": "Számított", "manual": "Kézi adat", "missing": "Hiányzik", "estimated": "Becsült"}
STATUS_HU = {"approved": "Jóváhagyva", "validated": "Ellenőrzött", "needs_review": "Felülvizsgálandó", "missing": "Hiányzik"}

SECTIONS: list[tuple[str, str, list[str]]] = [
    ("B2", "Gyakorlatok, szabályzatok és jövőbeli kezdeményezések", ["P01", "P02", "P03", "P04", "P05", "P06"]),
    ("B3", "Energia és üvegházhatású gázok", ["E01", "E02", "E03", "E04", "E05", "E06", "E07", "E08", "E09", "E10", "E11", "G01", "G02", "G03", "G04"]),
    ("B4", "Levegő-, víz- és talajszennyezés", []),
    ("B5", "Biodiverzitás és földhasználat", ["T01", "T02", "T03"]),
    ("B6", "Víz", ["V01"]),
    ("B7", "Erőforrás-felhasználás, körforgásos gazdaság, hulladék", ["H01", "H02", "H03", "H04", "H05", "H06", "H07"]),
    ("B8", "Saját munkaerő – általános jellemzők", ["M01", "M02", "M03", "M04", "M05", "M06", "M07", "M08", "M09", "M10"]),
    ("B9", "Munkahelyi egészség és biztonság", ["S01", "S02", "S03", "S04"]),
    ("B10", "Javadalmazás, kollektív tárgyalás és képzés", ["J01", "J02", "J03", "J04", "J05", "J06"]),
    ("B11", "Korrupció és vesztegetés miatti elítélések és bírságok", ["C01", "C02"]),
]


def fmt_value(fid: str, v: Any) -> str:
    spec = FIELDS_BY_ID[fid]
    if spec.type is FieldType.BOOLEAN:
        return "Igen" if v else "Nem"
    d = Decimal(str(v))
    dec = spec.decimals or 0
    d = d.quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP)
    return f"{d:,.{dec}f}".replace(",", " ").replace(".", ",")


def build_context(name: str, profile: dict, results: dict[str, Result], findings: list, answers: dict, factors, questionnaire: list | None = None) -> dict[str, Any]:
    rows = {}
    for _, _, fids in SECTIONS:
        for fid in fids:
            r = results[fid]
            spec = FIELDS_BY_ID[fid]
            docs = sorted({i.get("document") for i in r.inputs if i.get("document")})
            rows[fid] = {
                "id": fid, "name": spec.name_hu, "unit": spec.unit, "value": fmt_value(fid, r.value) if r.origin != "missing" else "nem áll rendelkezésre",
                "origin": ORIGIN_HU.get(r.origin, r.origin), "status": STATUS_HU.get(r.status, r.status), "formula": r.formula,
                "docs": docs, "ref": spec.reference,
            }
    return {
        "name": name, "profile": profile, "sections": SECTIONS, "rows": rows, "findings": findings, "answers": answers,
        "factors": factors, "today": date.today().isoformat(), "questionnaire": questionnaire or [],
        "pending": [f for f, r in results.items() if r.status not in ("approved",)],
    }


def render_html(template: str, ctx: dict[str, Any]) -> str:
    return env.get_template(template).render(**ctx)


def pdf_available() -> bool:
    try:
        import weasyprint  # noqa: F401
        return True
    except Exception:  # missing GTK/Pango on Windows without Docker
        return False


def render_pdf(template: str, ctx: dict[str, Any]) -> bytes:
    from weasyprint import HTML

    return HTML(string=render_html(template, ctx)).write_pdf()

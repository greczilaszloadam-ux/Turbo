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
from ..explain import explain as _explain  # noqa: E402
env.globals["explain"] = _explain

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
        "pending": [f for f, r in results.items() if r.status == "needs_review"],
    }


def render_html(template: str, ctx: dict[str, Any]) -> str:
    return env.get_template(template).render(**ctx)


def _weasyprint_ok() -> bool:
    try:
        import weasyprint  # noqa: F401
        return True
    except Exception:  # missing GTK/Pango on Windows without Docker
        return False


def _xhtml2pdf_ok() -> bool:
    try:
        import xhtml2pdf  # noqa: F401
        return True
    except Exception:
        return False


def pdf_available() -> bool:
    return _weasyprint_ok() or _xhtml2pdf_ok()


_FONT_CANDIDATES = [
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
]


_FONT_DONE: list[bool] = []


def _register_font() -> bool:
    """xhtml2pdf's built-in Helvetica lacks ő/ű: register a system TTF with Latin-2 glyphs
    and map every generic family to it."""
    if _FONT_DONE:
        return _FONT_DONE[0]
    from pathlib import Path as _P

    from reportlab.lib.fonts import addMapping
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from xhtml2pdf import default as xd

    ok = False
    for reg, bold in _FONT_CANDIDATES:
        if _P(reg).exists():
            b = bold if _P(bold).exists() else reg
            pdfmetrics.registerFont(TTFont("HuSans", reg))
            pdfmetrics.registerFont(TTFont("HuSans-Bold", b))
            for bo, it, name in ((0, 0, "HuSans"), (1, 0, "HuSans-Bold"), (0, 1, "HuSans"), (1, 1, "HuSans-Bold")):
                addMapping("HuSans", bo, it, name)
            for k in list(xd.DEFAULT_FONT):
                xd.DEFAULT_FONT[k] = "HuSans"
            for k in ("sans-serif", "sans", "arial", "helvetica", "verdana", "segoe ui", "system-ui", "dejavu sans", "husans"):
                xd.DEFAULT_FONT[k] = "HuSans"
            ok = True
            break
    _FONT_DONE.append(ok)
    return ok


def render_pdf(template: str, ctx: dict[str, Any]) -> bytes:
    html = render_html(template, ctx)
    if _weasyprint_ok():
        from weasyprint import HTML

        return HTML(string=html).write_pdf()
    # Pure-Python fallback (Windows without GTK): simpler layout, same content.
    import io as _io

    from xhtml2pdf import pisa

    if _register_font():
        html = html.replace("</head>", "<style>body, td, th, div, p, span, h1, h2, h3, li { font-family: HuSans; }</style></head>", 1)
    buf = _io.BytesIO()
    status = pisa.CreatePDF(html, dest=buf, encoding="utf-8")
    if status.err:
        raise RuntimeError("PDF rendering failed")
    return buf.getvalue()

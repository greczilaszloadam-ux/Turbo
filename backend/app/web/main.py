"""Hungarian web UI (server-rendered, FastAPI + Jinja2)."""
from __future__ import annotations

import io
import json
import mimetypes
import zipfile
import re
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from ..explain import LEVEL_HU, LEVEL_ORDER, explain
from ..suggestions import build as build_suggestions

from ..export.fields import FIELDS, FIELDS_BY_ID, FieldType
from ..export.mkik import SubmissionError, to_csv, to_json
from ..llm import detect_location, provider_info
from ..questionnaire.fill import fill, load_template
from ..questions import BY_KEY, CATALOGUE, OPTIONAL, parse_answer
from ..reports.vsme import ORIGIN_HU, SECTIONS, STATUS_HU, build_context, fmt_value, pdf_available, render_html, render_pdf
from . import settings as user_settings
from .store import create_workspace, get_workspace, list_workspaces, now, delete_workspace

user_settings.apply()
app = FastAPI(title="ESG-jelentés asszisztens KKV-knak")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
templates.env.globals.update(ORIGIN_HU=ORIGIN_HU, STATUS_HU=STATUS_HU, llm=provider_info, FIELDS_BY_ID=FIELDS_BY_ID, fmt=fmt_value, explain=explain, LEVEL_HU=LEVEL_HU, LEVEL_ORDER=LEVEL_ORDER)

DOC_TYPE_HU = {
    "electricity_invoice": "Villamosenergia-számla", "gas_invoice": "Földgázszámla", "heat_invoice": "Távhőszámla",
    "water_invoice": "Víz- és csatornaszámla", "lpg_invoice": "PB-gáz számla", "fuel_statement": "Üzemanyagkártya-kivonat",
    "company_profile": "Cégadatok", "employee+hours_month": "Bérszámfejtés és ledolgozott órák", "accident": "Munkabaleseti nyilvántartás",
    "waste": "Hulladékátadási igazolások", "vehicle": "Flottalista", "solar_month": "Napelemes termelés", "other": "Egyéb / nem felismert",
    "error": "Feldolgozási hiba",
}
templates.env.globals["DOC_TYPE_HU"] = DOC_TYPE_HU


def _ws(wid: str):
    try:
        return get_workspace(wid)
    except KeyError:
        raise HTTPException(404, "Nincs ilyen cég")


def _ctx(request: Request, ws, **kw):
    st = ws.state()
    res = ws.result()
    eff = ws.effective(res)
    open_q = [q for q in res.output.questions]
    pending = [f.id for f in FIELDS if eff[f.id].status == "needs_review"]
    return {"request": request, "ws": ws, "st": st, "res": res, "eff": eff, "open_q": open_q, "pending": pending, **kw}


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request, "home.html", {"request": request, "workspaces": list_workspaces()})


def _company_roots(names: list[str]) -> list[str]:
    """Folders that look like one company each: they hold 00_cegadatok.json or a szamlak/ folder."""
    roots: set[str] = set()
    for n in names:
        parts = n.replace("\\", "/").split("/")
        if parts[-1].lower() == "00_cegadatok.json" and len(parts) > 1:
            roots.add("/".join(parts[:-1]))
        elif "szamlak" in [x.lower() for x in parts[:-1]]:
            i = [x.lower() for x in parts].index("szamlak")
            if i > 0:
                roots.add("/".join(parts[:i]))
    # keep only outermost-distinct roots (no root inside another)
    return sorted(r for r in roots if not any(o != r and r.startswith(o + "/") for o in roots))


def _expand_multi_zip(items: list[tuple[str, bytes]]) -> list[tuple[str, bytes]]:
    """A single ZIP holding several company folders is unpacked so it can be split."""
    if len(items) != 1 or not items[0][0].lower().endswith(".zip"):
        return items
    try:
        with zipfile.ZipFile(io.BytesIO(items[0][1])) as z:
            names = [i.filename for i in z.infolist() if not i.is_dir()]
            if len(_company_roots(names)) < 2 or sum(i.file_size for i in z.infolist()) > 500 * 1024 * 1024:
                return items
            return [(n, z.read(n)) for n in names]
    except zipfile.BadZipFile:
        return items


def _create_company(items: list[tuple[str, bytes]], name: str, ceg: str):
    ws = create_workspace(name.strip() or "Új cég", ceg)
    errors: list[str] = []
    stored: list[str] = []
    for fn, data in items:
        try:
            stored += ws.add_upload(fn or "fajl", data)
        except ValueError as e:
            errors.append(str(e))
    ws._strip_common_prefix(stored)  # a dropped folder "04_Ceg/…" behaves like its contents
    st = ws.state()
    if not name.strip():
        prof = ws.result().ingested.profile
        st["name"] = prof.get("cegnev") or (stored[0].split("/")[0] if stored and "/" in stored[0] else "Új cég")
    if errors:
        st["upload_errors"] = errors
    ws.audit(st, "feltöltés", {"files": [fn for fn, _ in items], "errors": errors})
    ws.save(st)
    return ws


@app.post("/ceg")
async def new_company(request: Request, name: str = Form(""), ceg: str = Form("04"), files: list[UploadFile] = File(...)):
    items = [(f.filename or "fajl", await f.read()) for f in files]
    items = _expand_multi_zip(items)
    roots = _company_roots([fn for fn, _ in items])
    if len(roots) >= 2:
        # Several company folders dropped at once: one workspace each.
        made = []
        for root in roots:
            pre = root + "/"
            part = [(fn.replace("\\", "/")[len(pre):], data) for fn, data in items if fn.replace("\\", "/").startswith(pre)]
            code = re.match(r"(0[1-4])[_ -]", root.split("/")[-1])
            made.append(await run_in_threadpool(_create_company, part, "", code.group(1) if code else ceg))
        url = f"/?uj={len(made)}"
    else:
        ws = await run_in_threadpool(_create_company, items, name, ceg)  # OCR must not block other pages
        url = f"/c/{ws.id}"
    if request.headers.get("x-requested-with") == "fetch":
        return {"url": url}
    return RedirectResponse(url, status_code=303)


@app.post("/c/{wid}/upload")
async def upload_more(wid: str, files: list[UploadFile] = File(...)):
    ws = _ws(wid)
    st = ws.state()
    for f in files:
        try:
            ws.add_upload(f.filename or "fajl", await f.read())
        except ValueError as e:
            st.setdefault("upload_errors", []).append(str(e))
    ws.audit(st, "feltöltés", {"files": [f.filename for f in files]})
    ws.save(st)
    return RedirectResponse(f"/c/{wid}/dokumentumok", status_code=303)


@app.get("/c/{wid}", response_class=HTMLResponse)
def overview(request: Request, wid: str):
    ws = _ws(wid)
    return templates.TemplateResponse(request, "overview.html", _ctx(request, ws, tab="attekintes"))


@app.get("/c/{wid}/dokumentumok", response_class=HTMLResponse)
def documents(request: Request, wid: str):
    ws = _ws(wid)
    ctx = _ctx(request, ws, tab="dokumentumok")
    counts: dict[str, int] = {}
    for r in ctx["res"].ingested.records:
        counts[r.document] = counts.get(r.document, 0) + 1
    ctx["counts"] = counts
    return templates.TemplateResponse(request, "documents.html", ctx)


@app.get("/c/{wid}/fajl/{rel:path}")
def file(wid: str, rel: str):
    ws = _ws(wid)
    p = (ws.docs / rel).resolve()
    if not str(p).startswith(str(ws.docs.resolve())) or not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, media_type=mimetypes.guess_type(p.name)[0] or "application/octet-stream")


@app.get("/c/{wid}/kerdesek", response_class=HTMLResponse)
def questions(request: Request, wid: str, hiba: str = ""):
    ws = _ws(wid)
    ctx = _ctx(request, ws, tab="kerdesek", hiba=hiba)
    asked = set(ctx["open_q"]) | {k for k in ctx["st"].get("answers", {}) if k in BY_KEY}
    ctx["qs"] = [q for q in CATALOGUE if q.key in asked or q.key in OPTIONAL]
    return templates.TemplateResponse(request, "questions.html", ctx)


@app.post("/c/{wid}/kerdesek")
async def save_answers(request: Request, wid: str):
    ws = _ws(wid)
    form = await request.form()
    st = ws.state()
    errs = []
    for key, raw in form.items():
        q = BY_KEY.get(key)
        if q is None or (raw == "" and q.answer_type != "text"):
            continue
        try:
            val = parse_answer(q, str(raw))
        except ValueError as e:
            errs.append(f"{q.text} – {e}")
            continue
        prev = st["answers"].get(key)
        if prev is None or prev["value"] != val:
            st["answers"][key] = {"value": val, "at": now(), "by": "felhasználó", "source": "manual"}
            st["answer_history"].append({"key": key, "old": prev["value"] if prev else None, "new": val, "at": now()})
            st["approvals"].pop(key, None)
            ws.audit(st, "válasz", {"key": key, "old": prev["value"] if prev else None, "new": val})
    ws.save(st)
    if errs:
        return RedirectResponse(f"/c/{wid}/kerdesek?hiba=" + " | ".join(errs)[:500], status_code=303)
    return RedirectResponse(f"/c/{wid}/mutatok", status_code=303)


@app.get("/c/{wid}/mutatok", response_class=HTMLResponse)
def indicators(request: Request, wid: str):
    ws = _ws(wid)
    ctx = _ctx(request, ws, tab="mutatok", sections=SECTIONS, fmt=fmt_value)
    return templates.TemplateResponse(request, "indicators.html", ctx)


@app.get("/c/{wid}/mutato/{fid}", response_class=HTMLResponse)
def trace(request: Request, wid: str, fid: str):
    ws = _ws(wid)
    if fid not in FIELDS_BY_ID:
        raise HTTPException(404)
    ctx = _ctx(request, ws, tab="mutatok", fid=fid, spec=FIELDS_BY_ID[fid], fmt=fmt_value)
    r = ctx["eff"][fid]
    ctx["r"] = r
    ctx["related"] = [f for f in ctx["res"].output.findings if fid in f.fields or any(d in {i.get("document") for i in r.inputs} for d in f.documents)]
    ctx["history"] = [a for a in ctx["st"].get("audit", []) if a.get("key") == fid or a.get("field") == fid]
    return templates.TemplateResponse(request, "trace.html", ctx)


@app.post("/c/{wid}/mutato/{fid}/jovahagy")
def approve(wid: str, fid: str):
    ws = _ws(wid)
    res = ws.result()
    if res.output.results[fid].origin == "missing":
        raise HTTPException(400, "Hiányzó érték nem hagyható jóvá – előbb válaszoljon a kérdésre.")
    st = ws.state()
    st["approvals"][fid] = {"at": now(), "by": "felhasználó"}
    ws.audit(st, "jóváhagyás", {"field": fid})
    ws.save(st)
    return RedirectResponse(f"/c/{wid}/mutato/{fid}", status_code=303)


@app.post("/c/{wid}/jovahagy-mind")
def approve_all(wid: str):
    ws = _ws(wid)
    eff = ws.effective(ws.result())
    st = ws.state()
    done = []
    for fid, r in eff.items():
        if r.status == "validated":
            st["approvals"][fid] = {"at": now(), "by": "felhasználó"}
            done.append(fid)
    ws.audit(st, "jóváhagyás (ellenőrzött értékek)", {"fields": done})
    ws.save(st)
    return RedirectResponse(f"/c/{wid}/mutatok", status_code=303)


@app.post("/c/{wid}/mutato/{fid}/javit")
def override(wid: str, fid: str, value: str = Form(...), reason: str = Form(...)):
    ws = _ws(wid)
    spec = FIELDS_BY_ID[fid]
    if not reason.strip():
        raise HTTPException(400, "Indoklás kötelező")
    try:
        v: object = value.strip().lower() in ("igen", "true", "1") if spec.type is FieldType.BOOLEAN else str(Decimal(value.replace(",", ".").replace(" ", "")))
    except Exception:
        raise HTTPException(400, "Érvénytelen szám")
    st = ws.state()
    st["overrides"][fid] = {"value": v, "reason": reason.strip(), "at": now()}
    st["approvals"].pop(fid, None)
    ws.audit(st, "kézi javítás", {"field": fid, "new": v, "reason": reason.strip()})
    ws.save(st)
    return RedirectResponse(f"/c/{wid}/mutato/{fid}", status_code=303)


@app.post("/c/{wid}/mutato/{fid}/javitas-torles")
def remove_override(wid: str, fid: str):
    ws = _ws(wid)
    st = ws.state()
    st["overrides"].pop(fid, None)
    st["approvals"].pop(fid, None)
    ws.audit(st, "kézi javítás visszavonása", {"field": fid})
    ws.save(st)
    return RedirectResponse(f"/c/{wid}/mutato/{fid}", status_code=303)


@app.get("/c/{wid}/elteresek", response_class=HTMLResponse)
def findings(request: Request, wid: str):
    ws = _ws(wid)
    return templates.TemplateResponse(request, "findings.html", _ctx(request, ws, tab="elteresek"))


@app.get("/c/{wid}/javaslatok", response_class=HTMLResponse)
def suggestions_page(request: Request, wid: str):
    ws = _ws(wid)
    ctx = _ctx(request, ws, tab="javaslatok")
    ctx["suggestions"] = build_suggestions(ctx["eff"])
    return templates.TemplateResponse(request, "suggestions.html", ctx)


@app.get("/c/{wid}/jelentesek", response_class=HTMLResponse)
def reports(request: Request, wid: str):
    ws = _ws(wid)
    ctx = _ctx(request, ws, tab="jelentesek")
    ctx["questionnaire"] = fill(load_template(), ctx["eff"])
    return templates.TemplateResponse(request, "reports.html", ctx)


def _report_ctx(ws):
    res = ws.result()
    eff = ws.effective(res)
    st = ws.state()
    tpl = load_template()
    q = fill(tpl, eff)
    ctx = build_context(st["name"], res.ingested.profile, eff, res.output.findings, ws.answers(st), res.factors, q)
    ctx.update(template_title=tpl["title"], template_note=tpl["note"])
    return res, eff, st, ctx


@app.get("/c/{wid}/export/vsme.pdf")
def export_vsme(wid: str):
    ws = _ws(wid)
    _, _, st, ctx = _report_ctx(ws)
    if not pdf_available():  # print-ready HTML (Ctrl+P → PDF) when WeasyPrint cannot load
        return HTMLResponse(render_html("vsme_report.html", ctx))
    pdf = render_pdf("vsme_report.html", ctx)
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="VSME_jelentes_{st["ceg"]}.pdf"'})


@app.get("/c/{wid}/export/kerdoiv.pdf")
def export_q_pdf(wid: str):
    ws = _ws(wid)
    _, _, st, ctx = _report_ctx(ws)
    if not pdf_available():  # print-ready HTML (Ctrl+P → PDF) when WeasyPrint cannot load
        return HTMLResponse(render_html("questionnaire.html", ctx))
    pdf = render_pdf("questionnaire.html", ctx)
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="ESG_kerdoiv_{st["ceg"]}.pdf"'})


@app.get("/c/{wid}/export/kerdoiv.xlsx")
def export_q_xlsx(wid: str):
    import openpyxl

    ws = _ws(wid)
    _, _, st, ctx = _report_ctx(ws)
    wb = openpyxl.Workbook()
    sh = wb.active
    sh.title = "Kérdőív"
    sh.append(["Azonosító", "Terület", "Kérdés", "Válasz", "Mértékegység", "Forrás", "Eredet", "Megjegyzés"])
    for a in ctx["questionnaire"]:
        sh.append([a.id, a.area, a.text, a.answer, a.unit, ", ".join(a.source_fields), a.origin, a.caveat])
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="ESG_kerdoiv_{st["ceg"]}.xlsx"'})


@app.get("/c/{wid}/export/mkik.{fmt}")
def export_mkik(wid: str, fmt: str):
    ws = _ws(wid)
    res = ws.result()
    eff = ws.effective(res)
    st = ws.state()
    vals = {}
    for f in FIELDS:
        v = eff[f.id].value
        vals[f.id] = bool(v) if f.type is FieldType.BOOLEAN else (int(Decimal(str(v))) if f.type is FieldType.INTEGER else Decimal(str(v)))
    try:
        if fmt == "json":
            body, mt = to_json(st["ceg"], vals, res.output.anomaly_codes, res.sources()), "application/json"
        elif fmt == "csv":
            body, mt = to_csv(st["ceg"], vals, res.output.anomaly_codes), "text/csv"
        else:
            raise HTTPException(404)
    except SubmissionError as e:
        raise HTTPException(400, "; ".join(e.errors))
    ws_state = ws.state()
    ws.audit(ws_state, "export", {"format": f"mkik.{fmt}", "missing": res.output.questions, "not_approved": [f.id for f in FIELDS if eff[f.id].status != "approved"]})
    ws.save(ws_state)
    return Response(body, media_type=mt, headers={"Content-Disposition": f'attachment; filename="kimenet_{st["ceg"]}.{fmt}"'})


@app.get("/c/{wid}/naplo", response_class=HTMLResponse)
def audit_log(request: Request, wid: str):
    ws = _ws(wid)
    return templates.TemplateResponse(request, "audit.html", _ctx(request, ws, tab="naplo"))


@app.get("/api/v1/c/{wid}/indicators")
def api_indicators(wid: str):
    ws = _ws(wid)
    eff = ws.effective(ws.result())
    return {fid: {"value": str(r.value), "origin": r.origin, "status": r.status, "formula": r.formula, "inputs": r.inputs, "factors": r.factors} for fid, r in eff.items()}


@app.post("/c/{wid}/torles")
def delete_company(wid: str):
    try:
        delete_workspace(wid)
    except KeyError:
        raise HTTPException(404, "Nincs ilyen cég")
    return RedirectResponse("/?torolve=1", status_code=303)


LOCATION_LABEL = {"local": "Helyi gép", "eu": "EU-n belül", "third_party": "EU-n kívül"}


@app.get("/beallitasok", response_class=HTMLResponse)
def settings_page(request: Request):
    s = user_settings.load()
    return templates.TemplateResponse(request, "settings.html", {
        "request": request, "s": s, "engines": user_settings.public_engines(), "location_label": LOCATION_LABEL,
        "masked": user_settings.masked_key(), "masked2": user_settings.masked_key("SCAN_API_KEY"),
        "detected": detect_location(s["SCAN_BASE_URL"])})


@app.post("/beallitasok")
def settings_save(SCAN_READER: str = Form(""), SCAN_MODEL: str = Form(""), ANTHROPIC_API_KEY: str = Form(""),
                  torol_kulcs: str = Form(""), SCAN_BASE_URL: str = Form(""), SCAN_API_KEY: str = Form(""),
                  torol_kulcs2: str = Form(""), SCAN_DATA_LOCATION: str = Form("auto"),
                  AI_ENGINE: str = Form(""), AI_ENABLED: str = Form(""), AI_MODEL: str = Form(""), AI_MODEL_CUSTOM: str = Form("")):
    if AI_ENGINE:  # the engine picker
        eid = AI_ENGINE if AI_ENGINE in {e["id"] for e in user_settings.public_engines()} else "claude"
        model = AI_MODEL_CUSTOM.strip() if AI_MODEL == "__egyeb__" else AI_MODEL.strip()
        if model:
            user_settings.save_engine(eid, model=model)
        user_settings.save({"AI_ENGINE": eid, "AI_ENABLED": "1" if AI_ENABLED else ""})
        return RedirectResponse("/beallitasok?mentve=1", status_code=303)
    # older form fields (scripts, tests)
    reader = SCAN_READER if SCAN_READER in ("tesseract", "claude", "openai_compatible") else "tesseract"
    base = SCAN_BASE_URL.strip()
    if base and not re.match(r"^https?://[^\s]+$", base):
        base = ""
    new = {"SCAN_READER": reader, "SCAN_MODEL": SCAN_MODEL.strip()[:120] or ("claude-opus-5-5" if reader == "claude" else ""),
           "SCAN_BASE_URL": base, "SCAN_DATA_LOCATION": SCAN_DATA_LOCATION if SCAN_DATA_LOCATION in ("auto", "local", "eu", "third_party") else "auto"}
    for field, val, clear in (("ANTHROPIC_API_KEY", ANTHROPIC_API_KEY, torol_kulcs), ("SCAN_API_KEY", SCAN_API_KEY, torol_kulcs2)):
        if clear:
            new[field] = ""
        elif val.strip():
            new[field] = val.strip()
    user_settings.save(new)
    return RedirectResponse("/beallitasok?mentve=1", status_code=303)


@app.post("/beallitasok/motor")
def engine_add(name: str = Form(...), url: str = Form(...), model: str = Form(""), key: str = Form("")):
    if not name.strip():
        raise HTTPException(400, "Adj nevet a motornak.")
    try:
        eid = user_settings.save_engine(None, name=name, url=url, model=model, key=key)
    except ValueError as e:
        raise HTTPException(400, str(e))
    user_settings.save({"AI_ENGINE": eid, "AI_ENABLED": "1"})
    return RedirectResponse("/beallitasok?mentve=1", status_code=303)


@app.post("/beallitasok/motor/{eid}")
def engine_setup(eid: str, url: str = Form(""), model: str = Form(""), key: str = Form(""), torol_kulcs: str = Form("")):
    try:
        user_settings.save_engine(eid, url=url or None, model=model, key=key, clear_key=bool(torol_kulcs))
    except KeyError:
        raise HTTPException(404, "Nincs ilyen motor")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return RedirectResponse("/beallitasok?mentve=1", status_code=303)


@app.get("/beallitasok/motor/{eid}/modellek")
def engine_models(eid: str):
    """Live model list from the provider (with the stored key); the page falls back to its own list."""
    if eid not in user_settings.engines():
        raise HTTPException(404, "Nincs ilyen motor")
    try:
        return {"models": user_settings.fetch_models(eid), "source": "live"}
    except Exception as e:  # no key, offline, unsupported endpoint
        return {"models": [], "source": "fallback", "error": type(e).__name__}


@app.post("/beallitasok/motor/{eid}/torles")
def engine_delete(eid: str):
    try:
        user_settings.delete_engine(eid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return RedirectResponse("/beallitasok?mentve=1", status_code=303)


@app.get("/utmutato.pdf")
def user_guide():
    """Downloadable Hungarian user guide."""
    if pdf_available():
        return Response(render_pdf("guide.html", {}), media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="hasznalati_utmutato.pdf"'})
    return HTMLResponse(render_html("guide.html", {}))


@app.get("/healthz")
def health():
    return {"ok": True}

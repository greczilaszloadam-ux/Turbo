"""OCR for scanned documents (Tesseract, Hungarian model, runs locally).

Fuel-card statement rows are reconstructed from OCR text and cross-checked:
quantity × unit price must equal the printed amount (±1 Ft). OCR often drops the
decimal comma and reads the unit 'l' as '1', so the quantity is taken as
amount / unit price (2 decimals) and accepted with high confidence only when it
agrees with one of the readings of the OCR quantity token.
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import threading

from .models import Record, parse_hu_date
from .pdf_parsers import FUEL_PRODUCTS, NON_FUEL_PATTERNS

_ROW = re.compile(r"^\W*([12][0O]\d{2,3}\.\s?[\dOBDSIl]{2}\.\s?[\dOBDSIl]{2}\.?)\s+(.*)$")
_DATEFIX = str.maketrans({"O": "0", "D": "0", "B": "8", "S": "5", "I": "1", "l": "1"})
# Plate: letters, up to two separators (OCR: "MNT.-306"), three digits possibly with one
# stray letter in between (OCR: "30L1" for 301).
_PLATE = re.compile(r"([A-Z]{2,5})[-.:,]{0,2}\s?(\d[\dA-Za-z|]{2,3})(?![\dA-Za-z])")


def _plate_digits(tok: str) -> str | None:
    d = re.sub(r"\D", "", tok)
    if len(d) == 3:
        return d
    d = _digits(tok)
    return d if len(d) == 3 else None


def _fix_year(date_tok: str) -> str:
    """'20275.08.01.' -> '2075.08.01.' (5-digit year from a stray digit; the year is
    re-aligned to the statement's majority year afterwards)."""
    y, _, rest = date_tok.partition(".")
    return (y[:2] + y[-2:] + "." + rest) if len(y) == 5 else date_tok
_TESSDATA_LOCK = threading.Lock()
_LANG = threading.local()  # which Tesseract model the last ocr_image call in this thread used
ENG_NOTE = "FIGYELEM: magyar OCR-modell nélkül, angol modellel olvasva"
_FIX = str.maketrans({"O": "0", "o": "0", "I": "1", "L": "1", "l": "1", "|": "1", "!": "1", "t": "1", "S": "5"})


SCAN_PROMPT = (
    "Ez egy szkennelt magyar üzleti dokumentum (számla vagy üzemanyagkártya-kivonat) képe. "
    "Írd át a szövegét pontosan, soronként, ahogy a képen látod. Szabályok:\n"
    "- Táblázatnál minden tételsort EGY sorba írj, ebben a sorrendben: dátum, kút, rendszám, termék, mennyiség, egységár, összeg.\n"
    "- Számokban NE használj ezres tagolást (27016, nem 27 016); a tizedesvessző maradjon.\n"
    "- Részösszeg, végösszeg, átlag és előző időszaki sor nem tétel: ezeket a tételsorok után, külön sorban írd.\n"
    "- Ne számolj, ne javíts, ne egészíts ki, ne foglald össze. Amit nem tudsz elolvasni, hagyd ki.\n"
    "- Csak az átírt szöveget add vissza, magyarázat nélkül."
)


def scan_reader() -> str:
    """SCAN_READER = tesseract (default) | claude | openai_compatible. Tesseract always reads
    first; the configured AI reads the image only when some OCR row fails the cross-check."""
    import os

    v = os.environ.get("SCAN_READER", "tesseract").strip().lower()
    return v if v in ("tesseract", "claude", "openai_compatible") else "tesseract"


def _prompt(ocr_text: str) -> str:
    return SCAN_PROMPT + "\n\nSegítségül a helyi szövegfelismerés (OCR) nyers kimenete, amely hibás lehet:\n" + ocr_text[:8000]


def openai_compatible_transcribe(path: Path, ocr_text: str = "") -> str:
    """Any OpenAI-compatible chat/completions endpoint with vision (OpenAI, Azure OpenAI v1,
    Mistral, Google Gemini's compatible endpoint, local Ollama / LM Studio …)."""
    import base64
    import json
    import os
    import urllib.request

    base = os.environ["SCAN_BASE_URL"].rstrip("/")
    media = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    url_img = f"data:{media};base64," + base64.standard_b64encode(path.read_bytes()).decode()
    body = {"model": os.environ.get("SCAN_MODEL", ""), "messages": [{"role": "user", "content": [
        {"type": "text", "text": _prompt(ocr_text)}, {"type": "image_url", "image_url": {"url": url_img}}]}]}
    headers = {"Content-Type": "application/json"}
    key = os.environ.get("SCAN_API_KEY", "")
    if key:
        headers["Authorization"] = f"Bearer {key}"
        headers["api-key"] = key  # Azure OpenAI accepts this header
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=90) as r:  # noqa: S310 - URL from the user's own settings
        raw = json.loads(r.read())
    content = raw["choices"][0]["message"]["content"]
    if isinstance(content, list):
        content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
    return content or ""


def claude_transcribe(path: Path, ocr_text: str = "") -> str:
    """Claude reads the image. Every row is still cross-checked deterministically
    (quantity × unit price = amount) by parse_scanned_fuel_text."""
    import base64
    import os

    import anthropic

    data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
    media = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=os.environ.get("SCAN_MODEL", "claude-opus-5-5"),
        max_tokens=8000,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}},
            {"type": "text", "text": _prompt(ocr_text)},
        ]}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("Claude declined the transcription")
    return "".join(b.text for b in resp.content if b.type == "text")


def _doc_type(rel: str, *texts: str) -> str:
    from .pdf_parsers import classify

    for t in texts:
        dt = classify(rel, t)
        if dt != "other":
            return dt
    if any(parse_scanned_fuel_text("x", t, 1)[0] for t in texts):
        return "fuel_statement"
    return "other"


def _score(text: str, dt: str, rel: str = "") -> tuple[int, int]:
    """(rows that pass the checks, rows found) for the document type."""
    from .pdf_parsers import parse_invoice

    if dt == "fuel_statement":
        rows = parse_scanned_fuel_text("x", text, 1)[0]
        return sum(r.status == "extracted" for r in rows), len(rows)
    if dt == "other":
        return 0, 0
    try:
        recs = parse_invoice(rel or "x", [text], dt, extractor="ocr+rule")
    except Exception:
        return 0, 0
    return sum(r.get("quantity") is not None for r in recs), max(len(recs), 1)


def read_image(path: Path, rel: str = "") -> tuple[str, str]:
    """Returns (text, how it was read). Local Tesseract always reads first. If every row it
    found passes the cross-check, that is the result (no wait, no cost). Otherwise the configured
    AI reads the image itself, and its reading is used when more rows pass the cross-check."""
    _LANG.value = "hun"
    text = ocr_image(path)
    english = getattr(_LANG, "value", "hun") == "eng"
    out, label = _read_image_inner(path, rel, text)
    return out, (label + " · " + ENG_NOTE) if english else label


def _read_image_inner(path: Path, rel: str, text: str) -> tuple[str, str]:
    reader = scan_reader()
    ocr_score = _score(text, _doc_type(rel, text), rel)
    if reader == "tesseract":
        return text, "helyi OCR"
    if ocr_score[1] and ocr_score[0] == ocr_score[1]:
        return text, "helyi OCR (minden sor ellenőrizve, AI nem kellett)"
    fn, label = (claude_transcribe, "Claude") if reader == "claude" else (openai_compatible_transcribe, "AI")
    try:
        ai_text = fn(path, text)
    except Exception as e:  # network, key, refusal: never lose the document
        return text, f"helyi OCR ({label} nem érhető el: {type(e).__name__})"
    if ai_text.strip() and _score(ai_text, _doc_type(rel, text, ai_text), rel) > ocr_score:
        return ai_text, f"{label} a képből (a helyi OCR bizonytalan volt)"
    return text, f"helyi OCR ({label} sem olvasott jobban)"


def ocr_image(path: Path) -> str:
    import os
    import shutil

    import pytesseract

    if not shutil.which("tesseract"):
        win = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        if os.path.exists(win):
            pytesseract.pytesseract.tesseract_cmd = win
    from PIL import Image, ImageOps

    im = Image.open(path)
    g = ImageOps.grayscale(im)
    if g.width < 1600:
        g = g.resize((g.width * 2, g.height * 2), Image.LANCZOS)
    g = g.point(lambda x: 255 if x > 150 else 0)
    bundled = Path(__file__).resolve().parents[2] / "tessdata"
    _LANG.value = "hun"
    try:
        return pytesseract.image_to_string(g, lang="hun", config="--psm 6")
    except pytesseract.TesseractError:
        pass
    if (bundled / "hun.traineddata").exists():
        # Hungarian model shipped with the app (tesseract-ocr/tessdata, Apache-2.0). Passed per
        # call, not through the environment, because files are read in parallel threads.
        # On Windows pytesseract keeps quotes literally, so the path goes unquoted (forward
        # slashes); a path with spaces uses the environment variable under a lock instead.
        tdir = bundled.as_posix()
        try:
            if " " not in tdir:
                return pytesseract.image_to_string(g, lang="hun", config=f"--psm 6 --tessdata-dir {tdir}")
            with _TESSDATA_LOCK:
                old = os.environ.get("TESSDATA_PREFIX")
                os.environ["TESSDATA_PREFIX"] = str(bundled)
                try:
                    return pytesseract.image_to_string(g, lang="hun", config="--psm 6")
                finally:
                    if old is None:
                        os.environ.pop("TESSDATA_PREFIX", None)
                    else:
                        os.environ["TESSDATA_PREFIX"] = old
        except pytesseract.TesseractError:
            pass
    # Hungarian model missing: digits, dates and plates still read with 'eng', but fewer rows
    # survive. Made visible in the document note and never cached (see read_image / ingest).
    _LANG.value = "eng"
    return pytesseract.image_to_string(g, lang="eng", config="--psm 6")


def _digits(tok: str) -> str:
    return re.sub(r"\D", "", tok.translate(_FIX))


def _qty_candidates(tok: str) -> list[Decimal]:
    raw = tok.strip("\"'()[]—–- ")
    out: list[Decimal] = []
    for s in {raw, raw[:-1] if raw[-1:] in "1lIt!|" else raw} if raw else set():
        d = _digits(s)
        if d:
            out.append(Decimal(d) / 100)
    return out


def parse_scanned_fuel_text(rel: str, text: str, page: int) -> tuple[list[Record], int | None]:
    """Returns rows and the declared transaction count. A printed control total, if present,
    is stored on every row as 'ocr_control_total' so the validator can compare sums."""
    declared = None
    total = None
    mt = re.search(r"végösszege[^:]*:\s*([\d \u00a0.]+)\s*Ft", text)
    if mt:
        total = Decimal(re.sub(r"\D", "", mt.group(1)))
    m = re.search(r"Tranzakciók száma\D{0,5}(\d+)", text)
    if m:
        declared = int(m.group(1))
    out: list[Record] = []
    for line in text.splitlines():
        rm = _ROW.match(line.strip())
        if not rm:
            continue
        rest = rm.group(2)
        pm = _PLATE.search(rest.replace("—", " ").replace("\"", " "))
        if not pm:
            continue
        plate_no = _plate_digits(pm.group(2))
        if plate_no is None:
            continue
        ocr_fixed = pm.group(2) != plate_no or len(rm.group(1).split(".")[0]) == 5 or bool(re.search(r"[-.:,]{2}", pm.group(0)))
        after = rest[pm.end():]
        low = after.lower()
        product_word = re.sub(r"[^a-záéíóöőúüű0-9 ]", " ", low).split()
        product = product_word[0] if product_word else ""
        # numeric tokens after the product
        toks = [t for t in re.split(r"[\s—–]+", after) if len(_digits(t)) >= 3]
        if len(toks) < 2:
            continue
        p_tok, a_tok = toks[-2], toks[-1]
        q_tok = toks[-3] if len(toks) >= 3 else ""
        try:
            pd_ = _digits(p_tok)
            amount = Decimal(_digits(a_tok))
        except Exception:
            continue
        cands = [pd_] + ([pd_[:i] + pd_[i + 1:] for i in range(len(pd_))] if len(pd_) > 5 else [])
        prices = [Decimal(c) / 100 for c in cands if c and Decimal(c) > 0]
        qcands = _qty_candidates(q_tok) if q_tok else []
        price, qty, agrees = None, None, False
        for pr in prices:
            q = (amount / pr).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if any(abs(c - q) <= Decimal("0.011") for c in qcands):
                price, qty, agrees = pr, q, True
                break
        if price is None:
            plausible = [pr for pr in prices if Decimal(100) <= pr <= Decimal(2000)]
            if not plausible:
                continue
            price = plausible[0]
            qty = (amount / price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        p = product
        if p.startswith("adb") or any(x[:5] in p for x in NON_FUEL_PATTERNS):
            fuel = None
        elif p.startswith(("gáz", "gaz", "gáx")) or "olaj" in p:
            fuel = "diesel"
        elif p.startswith("benz"):
            fuel = "petrol"
        else:
            fuel = next((v for k, v in FUEL_PRODUCTS.items() if k[:4] in p), None)
        non_fuel = fuel is None
        out.append(
            Record(
                kind="fuel_txn",
                document=rel,
                page=page,
                source_text=f"OCR: {line.strip()}",
                data={
                    "date": parse_hu_date(_fix_year(rm.group(1)).translate(_DATEFIX)),
                    "plate": f"{pm.group(1)[-3:]}-{plate_no}",
                    "product": product,
                    "fuel": None if non_fuel else fuel,
                    "non_fuel": non_fuel,
                    "quantity": qty,
                    "unit": "l",
                    "ocr_unit_price": price,
                    "ocr_amount": amount,
                    "ocr_qty_token": q_tok,
                    "ocr_control_total": total,
                },
                extractor="ocr+rule:fuel_v1",
                confidence=0.95 if agrees and not ocr_fixed else 0.6,
                status="extracted" if agrees and not ocr_fixed else "needs_review",
            )
        )
    # OCR can garble the year (2075 for 2025): align to the statement's majority year/month
    if out:
        from collections import Counter
        ym = Counter((r.data["date"].year, r.data["date"].month) for r in out).most_common(1)[0][0]
        for r in out:
            d = r.data["date"]
            if (d.year, d.month) != ym:
                try:
                    r.data["date"] = d.replace(year=ym[0], month=ym[1])
                    r.data["ocr_date_fixed"] = str(d)
                    r.status = "needs_review"
                except ValueError:
                    pass
    return out, declared

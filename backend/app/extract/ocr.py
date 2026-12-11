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
_FIX = str.maketrans({"O": "0", "o": "0", "I": "1", "L": "1", "l": "1", "|": "1", "!": "1", "t": "1", "S": "5"})


ARRANGE_PROMPT = (
    "Az alábbi szöveg egy szkennelt magyar üzemanyagkártya-kivonat vagy számla helyi szövegfelismerésének (OCR) "
    "nyers kimenete. A te feladatod csak a rendezés: a tranzakciós sorokat írd ki egységes formában, "
    "soronként EGY tételt, ebben a sorrendben:\n"
    "ÉÉÉÉ.HH.NN. kút rendszám termék mennyiség egységár összeg\n"
    "Szabályok:\n"
    "- Csak az OCR-szövegben szereplő számokat és szavakat használd. Ne számolj, ne becsülj, ne egészíts ki.\n"
    "- A szétszakadt sorokat illeszd össze, az oszlopokat rakd a fenti sorrendbe. A számokban ne legyen ezres tagolás, a tizedesvessző maradjon.\n"
    "- Részösszeg, végösszeg, átlag és előző időszaki sor NEM tétel, ezeket hagyd ki.\n"
    "- Amit nem lehet egyértelműen egy tételhez rendelni, hagyd ki.\n"
    "- Csak a rendezett sorokat add vissza, magyarázat nélkül."
)


def scan_reader() -> str:
    """SCAN_READER = tesseract (default) | claude | openai_compatible. Tesseract always reads
    the image; a configured AI only arranges the OCR text (it never sees the image)."""
    import os

    v = os.environ.get("SCAN_READER", "tesseract").strip().lower()
    return v if v in ("tesseract", "claude", "openai_compatible") else "tesseract"


def openai_compatible_arrange(text: str) -> str:
    """Any OpenAI-compatible chat/completions endpoint (OpenAI, Gemini, Mistral, Ollama …); text only."""
    import json
    import os
    import urllib.request

    base = os.environ["SCAN_BASE_URL"].rstrip("/")
    body = {"model": os.environ.get("SCAN_MODEL", ""), "messages": [
        {"role": "system", "content": ARRANGE_PROMPT},
        {"role": "user", "content": "OCR-SZÖVEG:\n" + text[:20000]}]}
    headers = {"Content-Type": "application/json"}
    key = os.environ.get("SCAN_API_KEY", "")
    if key:
        headers["Authorization"] = f"Bearer {key}"
        headers["api-key"] = key  # Azure OpenAI accepts this header
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - URL from the user's own settings
        raw = json.loads(r.read())
    content = raw["choices"][0]["message"]["content"]
    if isinstance(content, list):
        content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
    return content or ""


def claude_arrange(text: str) -> str:
    """Claude arranges the OCR text; it does not see the image."""
    import os

    import anthropic

    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=os.environ.get("SCAN_MODEL", "claude-opus-5-5"),
        max_tokens=8000,
        system=ARRANGE_PROMPT,
        messages=[{"role": "user", "content": "OCR-SZÖVEG:\n" + text[:20000]}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("Claude declined")
    return "".join(b.text for b in resp.content if b.type == "text")


def grounded_rows(arranged: str, ocr_text: str) -> list[str]:
    """Keep only arranged rows whose every number also occurs in the OCR text, so the AI
    can reorder what OCR read but cannot add or change a value."""
    blob = re.sub(r"\D", "", ocr_text)
    rows = []
    for line in arranged.splitlines():
        line = line.strip().strip("`").strip()
        if not _ROW.match(line):
            continue
        nums = [re.sub(r"\D", "", t) for t in re.findall(r"\d[\d.,]*", line)]
        if all(n in blob for n in nums if n):
            rows.append(line)
    return rows


def read_image(path: Path) -> tuple[str, str]:
    """Returns (text, engine). Tesseract always reads the image. The AI is asked only when some
    OCR row failed the cross-check (or none was found); then it rearranges the OCR rows (grounded in the OCR numbers); on any failure, or if it finds fewer
    rows than the plain OCR parse, the plain OCR text is used."""
    text = ocr_image(path)
    reader = scan_reader()
    if reader == "tesseract":
        return text, "tesseract"
    fn, label = (claude_arrange, "claude") if reader == "claude" else (openai_compatible_arrange, "ai-api")
    plain = parse_scanned_fuel_text("x", text, 1)[0]
    if plain and all(r.status == "extracted" for r in plain):
        return text, f"tesseract (minden sor ellenőrizve, {label} nem kellett)"  # no wait, no cost
    try:
        rows = grounded_rows(fn(text), text)
    except Exception as e:  # network, key, refusal: never lose the document
        return text, f"tesseract ({label} hiba: {type(e).__name__})"
    if not rows:
        return text, f"tesseract ({label}: nem talált tételt)"
    header = [ln for ln in text.splitlines() if not _ROW.match(ln.strip())]
    arranged = "\n".join(header + rows)
    if len(parse_scanned_fuel_text("x", arranged, 1)[0]) < len(plain):
        return text, f"tesseract ({label}: kevesebb tétel, OCR-sorok maradtak)"
    return arranged, f"tesseract + {label} rendezés"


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
    try:
        return pytesseract.image_to_string(g, lang="hun", config="--psm 6")
    except pytesseract.TesseractError:
        pass
    if (bundled / "hun.traineddata").exists():
        # Hungarian model shipped with the app (tesseract-ocr/tessdata, Apache-2.0)
        old = os.environ.get("TESSDATA_PREFIX")
        os.environ["TESSDATA_PREFIX"] = str(bundled)
        try:
            return pytesseract.image_to_string(g, lang="hun", config="--psm 6")
        except pytesseract.TesseractError:
            pass
        finally:
            if old is None:
                os.environ.pop("TESSDATA_PREFIX", None)
            else:
                os.environ["TESSDATA_PREFIX"] = old
    # Hungarian model missing: digits, dates and plates still read correctly with 'eng';
    # rows are cross-checked (qty × price = amount) anyway.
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

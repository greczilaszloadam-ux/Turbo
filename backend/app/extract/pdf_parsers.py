"""Rule-based parsers for invoice PDFs and fuel-card statements (text layer or OCR text).

Values are taken exactly as printed; no inference. Anything not found is left absent
so the validation layer can raise a finding / question.
"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

from .models import DocumentInfo, Record, parse_hu_date, parse_hu_number, parse_period, unit_of

_DATE_LINE = re.compile(r"^\d{4}\.\s?\d{2}\.\s?\d{2}\.?$")

NON_FUEL_PATTERNS = ("adblue", "mosó", "mosas", "mosás", "ablakmos", "folyadék", "kávé", "élelmiszer", "olaj 5w", "motorolaj", "matrica", "parkol")
FUEL_PRODUCTS = {
    "gázolaj": "diesel",
    "diesel": "diesel",
    "benzin": "petrol",
    "lpg": "lpg",
    "autógáz": "lpg",
}


def page_lines(pages: list[str]) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for pno, text in enumerate(pages, start=1):
        for line in text.splitlines():
            s = line.strip()
            if s:
                out.append((pno, s))
    return out


def classify(path: str, text: str) -> str:
    t = text.lower()
    p = path.lower()
    if "üzemanyagkártya" in t or "uzemanyag" in p or "tranzakciós kivonat" in t:
        return "fuel_statement"
    if "villamosenergia" in t or "villamos_energia" in p:
        return "electricity_invoice"
    if "távhő" in t or "tavho" in p or "hőszolgáltat" in t:
        return "heat_invoice"
    if "pb-gáz" in t or "palack" in t or "pb_gaz" in p or "lpg" in p:
        return "lpg_invoice"
    if "földgáz" in t or "foldgaz" in p:
        return "gas_invoice"
    if "víz" in t and "csatorna" in t or "/viz/" in p:
        return "water_invoice"
    return "other"


def _kv(lines: list[tuple[int, str]]) -> dict[str, tuple[int, str, str]]:
    """label -> (page, value_line, 'label value') for label/value pairs on consecutive lines."""
    out: dict[str, tuple[int, str, str]] = {}
    for i in range(len(lines) - 1):
        pno, label = lines[i]
        if label not in out:
            out[label] = (pno, lines[i + 1][1], f"{label} {lines[i + 1][1]}")
    return out


def _find(kv: dict[str, tuple[int, str, str]], *prefixes: str) -> tuple[int, str, str] | None:
    for pre in prefixes:
        for k, v in kv.items():
            if k.lower().startswith(pre.lower()):
                return v
    return None


def _qty_in_unit(value: str, unit: str) -> Decimal | None:
    """From '3 625 m³ / 34 508 kWh' or '7 416 kWh (= 26 696 MJ)' pick the number with the given unit."""
    norm = value.replace(" ", " ").replace("m³", "m3")
    for m in re.finditer(r"([-−–]?\d[\d  ]*(?:,\d+)?)\s*(kWh|MWh|MJ|GJ|m3|kg|db|l)\b", norm):
        if m.group(2) == unit:
            return parse_hu_number(m.group(1))
    return None


def parse_invoice(path: str, pages: list[str], doc_type: str, extractor: str = "rule") -> list[Record]:
    lines = page_lines(pages)
    kv = _kv(lines)
    text = "\n".join(pages)
    base: dict = {}
    src_parts: list[str] = []
    page_no = 1

    num = _find(kv, "Számla sorszáma")
    if num:
        base["invoice_number"] = num[1]
    iss = _find(kv, "Számla kelte")
    if iss:
        base["issue_date"] = parse_hu_date(iss[1])
    per = _find(kv, "Elszámolási időszak", "Teljesítési időszak", "Időszak")
    if per:
        base["period_start"], base["period_end"] = parse_period(per[1])
        src_parts.append(per[2])
    base["issuer"] = lines[3][1] if len(lines) > 3 else None
    title_lines = " ".join(l for _, l in lines[:12]).lower()
    if "helyesbítő" in title_lines:
        base["corrective"] = True
        ref = _find(kv, "Helyesbített számla")
        if ref:
            base["corrects_invoice"] = ref[1]
    for key, label in (("meter_open", "Nyitó mérőállás"), ("meter_close", "Záró mérőállás")):
        v = _find(kv, label)
        if v:
            base[key] = parse_hu_number(v[1])
            base[key + "_unit"] = unit_of(v[1])

    qty: Decimal | None = None
    unit: str | None = None
    conversion: str | None = None

    if doc_type == "electricity_invoice":
        # Guarantee-of-origin (zöldáram) wording: counts as renewable per the methodology.
        green = [l for _, l in lines if re.search(r"származási\s+garanci|zöld\s*áram|megújuló\s+(forrás|energi)", l, re.I)]
        if green:
            base["green_mention"] = green[0][:200]
            for l in green:
                m = re.search(r"([\d][\d \u00a0.]*(?:,\d+)?)\s*kWh", l)
                if m and re.search(r"garanci", l, re.I):
                    base["go_kwh"] = parse_hu_number(m.group(1))
                    break
        v = _find(kv, "Helyes mennyiség", "Elszámolt fogyasztás", "Elszámolt mennyiség", "Fogyasztás")
        if v:
            page_no = v[0]
            qty, unit = _qty_in_unit(v[1], "kWh"), "kWh"
            if qty is None and (mwh := _qty_in_unit(v[1], "MWh")) is not None:
                qty, conversion = mwh * 1000, "MWh × 1000"
            src_parts.append(v[2])
    elif doc_type == "gas_invoice":
        v = _find(kv, "Helyes mennyiség") if base.get("corrective") else None
        if v is None:
            # any 'Elszámolt …' line carrying an energy unit
            for k, val in kv.items():
                if k.lower().startswith("elszámolt") and re.search(r"\b(kWh|MJ)\b", val[1]):
                    v = val
                    break
        if v:
            page_no = v[0]
            src_parts.append(v[2])
            kwh = _qty_in_unit(v[1], "kWh")
            if kwh is not None:
                qty, unit = kwh, "kWh"
            else:
                mj = _qty_in_unit(v[1], "MJ")
                if mj is not None:
                    qty, unit, conversion = mj / Decimal("3.6"), "kWh", "MJ / 3,6"
                    base["billed_unit"] = "MJ"
                    base["billed_qty"] = mj
        if qty is None:
            m3v = _find(kv, "Elfogyasztott gázmennyiség", "Gázmennyiség")
            cv = _find(kv, "Elszámolási hőérték", "Hőérték")
            if m3v and cv:
                m3 = _qty_in_unit(m3v[1], "m3")
                cvv = parse_hu_number(cv[1])
                if m3 is not None:
                    qty, unit, conversion = m3 * cvv / Decimal("3.6"), "kWh", "m³ × hőérték / 3,6"
                    base["billed_unit"] = "m3"
                    src_parts += [m3v[2], cv[2]]
    elif doc_type == "heat_invoice":
        v = _find(kv, "Helyes mennyiség", "Elszámolt hőmennyiség", "Elszámolt energia", "Elszámolt", "Hőmennyiség")
        if v:
            page_no = v[0]
            src_parts.append(v[2])
            kwh = _qty_in_unit(v[1], "kWh")
            gj = _qty_in_unit(v[1], "GJ")
            mwh = _qty_in_unit(v[1], "MWh")
            if gj is not None:
                qty, unit, conversion = gj * Decimal("277.78"), "kWh", "GJ × 277,78"
                base["billed_unit"] = "GJ"
                base["billed_qty"] = gj
            elif kwh is not None:
                qty, unit = kwh, "kWh"
            elif mwh is not None:
                qty, unit, conversion = mwh * 1000, "kWh", "MWh × 1000"
    elif doc_type == "water_invoice":
        v = _find(kv, "Helyes mennyiség", "Vízfogyasztás", "Fogyasztás")
        if v:
            page_no = v[0]
            qty, unit = _qty_in_unit(v[1], "m3"), "m3"
            src_parts.append(v[2])
    elif doc_type == "lpg_invoice":
        for i, (pno, line) in enumerate(lines):
            low = line.lower()
            if ("palack" in low or "pb-gáz" in low or "lpg" in low or "propán" in low) and i + 1 < len(lines):
                nxt = lines[i + 1][1]
                u = unit_of(nxt)
                if u in ("db", "kg", "l"):
                    page_no = pno
                    qty, unit = parse_hu_number(nxt), u
                    src_parts.append(f"{line} {nxt}")
                    m = re.search(r"(\d+(?:,\d+)?)\s*kg", line)
                    if u == "db" and m:
                        base["kg_per_piece_printed"] = parse_hu_number(m.group(1))
                    break

    rec = Record(
        kind=doc_type,
        document=path,
        page=page_no,
        source_text=" | ".join(src_parts) or text[:120],
        data={**base, "quantity": qty, "unit": unit, "conversion": conversion},
        extractor=extractor,
        confidence=1.0 if qty is not None and extractor == "rule" else (0.8 if qty is not None else 0.0),
        status="extracted" if qty is not None else "needs_review",
    )
    return [rec]


def parse_fuel_statement(path: str, pages: list[str], extractor: str = "rule") -> list[Record]:
    lines = page_lines(pages)
    out: list[Record] = []
    for i, (pno, line) in enumerate(lines):
        if not _DATE_LINE.match(line) or i + 6 >= len(lines):
            continue
        station, plate, product, qty_s = (lines[i + 1][1], lines[i + 2][1], lines[i + 3][1], lines[i + 4][1])
        try:
            qty = parse_hu_number(qty_s)
        except ValueError:
            continue
        u = unit_of(qty_s) or qty_s.split()[-1]
        low = product.lower()
        fuel = next((v for k, v in FUEL_PRODUCTS.items() if k in low), None)
        non_fuel = fuel is None or any(p in low for p in NON_FUEL_PATTERNS)
        out.append(
            Record(
                kind="fuel_txn",
                document=path,
                page=pno,
                source_text=f"{line} {plate} {product} {qty_s}",
                data={
                    "date": parse_hu_date(line),
                    "station": station,
                    "plate": plate,
                    "product": product,
                    "fuel": None if non_fuel else fuel,
                    "non_fuel": non_fuel,
                    "quantity": qty,
                    "unit": u,
                },
                extractor=extractor,
                confidence=1.0 if extractor == "rule" else 0.85,
            )
        )
    return out


def pdf_pages(path: Path) -> list[str]:
    import pymupdf

    with pymupdf.open(path) as doc:
        return [p.get_text() for p in doc]


def parse_pdf_or_text(rel: str, pages: list[str], extractor: str = "rule") -> tuple[DocumentInfo, list[Record]]:
    text = "\n".join(pages)
    dt = classify(rel, text)
    info = DocumentInfo(path=rel, doc_type=dt, pages=len(pages))
    if dt == "fuel_statement":
        return info, parse_fuel_statement(rel, pages, extractor)
    if dt == "other":
        return info, []
    return info, parse_invoice(rel, pages, dt, extractor)

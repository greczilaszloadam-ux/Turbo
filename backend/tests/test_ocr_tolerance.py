"""OCR garbling seen on Windows Tesseract builds must not drop fuel rows."""
from decimal import Decimal

from app.extract.ocr import parse_scanned_fuel_text

BASE = "2025.08.01. Debrecen, Kishegyesi út ——— MNT-309 — Gázolaj 339.14l — 599.08 —— 203170"


def _rows(text):
    return parse_scanned_fuel_text("x.pdf", text, 1)[0]


def test_clean_row():
    (r,) = _rows(BASE)
    assert r.data["plate"] == "MNT-309" and r.data["quantity"] == Decimal("339.14") and r.status == "extracted"


def test_five_digit_year_double_separator_and_letter_in_plate():
    text = "\n".join([
        BASE,
        BASE.replace("2025.08.01.", "20275.08.02."),
        BASE.replace("MNT-309", "MNT.-306"),
        BASE.replace("MNT-309", "MNT-30L1"),
    ])
    rows = _rows(text)
    assert len(rows) == 4
    assert [r.data["plate"] for r in rows] == ["MNT-309", "MNT-309", "MNT-306", "MNT-301"]
    assert rows[1].data["date"].year == 2025
    assert all(r.status == "needs_review" for r in rows[1:])
    assert all(r.data["quantity"] == Decimal("339.14") for r in rows)

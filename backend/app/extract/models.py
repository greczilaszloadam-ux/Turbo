"""Extraction output model. Every extracted value carries its provenance."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any


@dataclass
class Record:
    kind: str  # electricity_invoice, gas_invoice, heat_invoice, water_invoice, lpg_invoice,
    #            fuel_txn, solar_month, employee, hours_month, accident, waste, vehicle
    document: str  # relative path inside the uploaded package
    page: int | None
    source_text: str
    data: dict[str, Any] = field(default_factory=dict)
    extractor: str = "rule"
    confidence: float = 1.0
    status: str = "extracted"  # extracted | needs_review | validated | rejected | superseded

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)


@dataclass
class DocumentInfo:
    path: str
    doc_type: str
    scanned: bool = False
    pages: int = 0
    notes: list[str] = field(default_factory=list)


_NUM_RE = re.compile(r"[-−–]?\d[\d\s  ]*(?:,\d+)?")


def parse_hu_number(text: str) -> Decimal:
    """Parse Hungarian formatted numbers: '6 703', '43,47', '−8 092'."""
    m = _NUM_RE.search(text)
    if not m:
        raise ValueError(f"no number in {text!r}")
    s = m.group(0)
    neg = s[0] in "-−–"
    s = re.sub(r"[\s  \-−–]", "", s).replace(",", ".")
    try:
        v = Decimal(s)
    except InvalidOperation as e:  # pragma: no cover - regex guarantees digits
        raise ValueError(text) from e
    return -v if neg else v


_DATE_RE = re.compile(r"(\d{4})\.\s?(\d{2})\.\s?(\d{2})\.?")


def parse_hu_date(text: str) -> date:
    m = _DATE_RE.search(text)
    if not m:
        raise ValueError(f"no date in {text!r}")
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))


def parse_period(text: str) -> tuple[date, date]:
    ds = _DATE_RE.findall(text)
    if len(ds) < 2:
        raise ValueError(f"no period in {text!r}")
    a, b = ds[0], ds[1]
    return date(int(a[0]), int(a[1]), int(a[2])), date(int(b[0]), int(b[1]), int(b[2]))


def unit_of(text: str) -> str | None:
    m = re.search(r"\b(kWh|MWh|MJ|GJ|m³|m3|kg|t|l|db)\b", text.replace(" ", " "))
    if not m:
        return None
    u = m.group(1)
    return "m3" if u in ("m³", "m3") else u

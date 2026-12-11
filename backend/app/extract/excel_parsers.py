"""Excel readers (openpyxl). Header rows are located by their column titles, not by position."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from .models import DocumentInfo, Record


def _d(v: Any) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip().rstrip(".").replace(".", "-")
    return date.fromisoformat(s[:10])


def _num(v: Any) -> Decimal | None:
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return Decimal(repr(v)) if isinstance(v, float) else Decimal(v)
    return Decimal(str(v).replace(" ", "").replace(" ", "").replace(",", "."))


def _yes(v: Any) -> bool:
    return str(v).strip().lower() in ("igen", "i", "yes", "true", "1", "x")


SHEET_SIGNATURES = {
    "employee": ("törzsszám", "nem"),
    "hours_month": ("hónap", "ledolgozott"),
    "accident": ("munkaképtelenség",),
    "waste": ("hulladékkód",),
    "vehicle": ("rendszám",),
    "solar_month": ("helyben felhasznált",),
}


def _find_header(rows: list[tuple]) -> tuple[str, int, list[str]] | None:
    for idx, row in enumerate(rows[:15]):
        cells = [str(c).strip().lower() if c is not None else "" for c in row]
        joined = " | ".join(cells)
        for kind, sig in SHEET_SIGNATURES.items():
            if all(s in joined for s in sig):
                return kind, idx, cells
    return None


def _col(header: list[str], *names: str) -> int | None:
    for n in names:
        for i, h in enumerate(header):
            if n in h:
                return i
    return None


def parse_excel(path: Path, rel: str) -> tuple[DocumentInfo, list[Record]]:
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    records: list[Record] = []
    kinds: list[str] = []
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        found = _find_header(rows)
        if not found:
            continue
        kind, hidx, header = found
        kinds.append(kind)
        for r_i, row in enumerate(rows[hidx + 1 :], start=hidx + 2):
            if row is None or all(c in (None, "") for c in row):
                continue
            first = row[0]
            if isinstance(first, str) and ("FIKTÍV" in first or first.lower().startswith("összes")):
                continue
            data = _row(kind, header, row)
            if data is None:
                continue
            records.append(
                Record(
                    kind=kind,
                    document=rel,
                    page=None,
                    source_text=f"{ws.title}!{r_i}: " + "; ".join("" if c is None else str(c) for c in row),
                    data={**data, "sheet": ws.title, "row": r_i},
                    extractor="rule:excel",
                )
            )
    wb.close()
    return DocumentInfo(path=rel, doc_type="+".join(kinds) or "other_excel"), records


def _row(kind: str, h: list[str], row: tuple) -> dict | None:
    g = lambda *n: row[c] if (c := _col(h, *n)) is not None and c < len(row) else None  # noqa: E731
    if kind == "employee":
        if g("törzsszám") in (None, ""):
            return None
        return {
            "id": str(g("törzsszám")),
            "gender": str(g("nem")).strip().lower(),
            "entry": _d(g("belépés")),
            "exit": _d(g("kilépés")),
            "contract": str(g("munkaszerződés") or "").strip().lower(),
            "weekly_hours": _num(g("heti munkaóra", "heti")),
            "base_salary": _num(g("alapbér", "bér")),
            "training_hours": _num(g("képzési")) or Decimal(0),
            "collective": _yes(g("kollektív")),
        }
    if kind == "hours_month":
        v = _num(row[1]) if len(row) > 1 else None
        if row[0] in (None, "") or v is None:
            return None
        return {"month": str(row[0]).strip(), "hours": v}
    if kind == "accident":
        if g("dátum") in (None, ""):
            return None
        desc = str(g("leírás") or "")
        return {
            "date": _d(g("dátum")),
            "description": desc,
            "lost_days": _num(g("munkaképtelenség")) or Decimal(0),
            "fatal": _yes(g("halálos")),
        }
    if kind == "waste":
        if g("mennyiség") in (None, ""):
            return None
        return {
            "date": _d(g("dátum")),
            "code": str(g("hulladékkód") or "").strip(),
            "name": str(g("megnevezés") or ""),
            "hazardous_flag": _yes(g("veszélyes")),
            "quantity": _num(g("mennyiség")),
            "unit": str(g("mértékegység") or "").strip(),
            "treatment": str(g("kezelési kód") or "").strip().upper(),
        }
    if kind == "vehicle":
        if g("rendszám") in (None, ""):
            return None
        return {
            "plate": str(g("rendszám")).strip(),
            "type": str(g("típus") or ""),
            "fuel": str(g("üzemanyag") or "").strip().lower(),
            "ownership": str(g("tulajdon") or "").strip().lower(),
        }
    if kind == "solar_month":
        if row[0] in (None, "") or g("helyben felhasznált") in (None, ""):
            return None
        return {
            "month": str(row[0]).strip(),
            "produced": _num(g("megtermelt")),
            "exported": _num(g("betáplált")),
            "self_consumed": _num(g("helyben felhasznált")),
        }
    return None

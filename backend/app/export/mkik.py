"""Serialize and validate MKIK-ESG-2026 submissions (JSON and CSV).

Rules from the official spec:
- all 54 fields mandatory, unknown fields rejected
- numbers must be JSON numbers, never strings
- integers and booleans must match exactly
- intermediate values must not be rounded; we round only at serialization,
  using ROUND_HALF_UP on Decimal (ties accept both directions per spec).
"""
from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Mapping

from .fields import ANOMALY_CODES, COMPANY_CODES, FIELDS, FIELDS_BY_ID, FORMAT_ID, FieldType

Value = Decimal | int | bool


class SubmissionError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


def _quantize(value: Decimal, decimals: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def validate(company: str, values: Mapping[str, Value], anomalies: list[str]) -> list[str]:
    errors: list[str] = []
    if company not in COMPANY_CODES:
        errors.append(f"Ismeretlen cégkód: {company!r}")
    missing = [f.id for f in FIELDS if f.id not in values]
    if missing:
        errors.append(f"Hiányzó mezők: {', '.join(missing)}")
    unknown = sorted(set(values) - set(FIELDS_BY_ID))
    if unknown:
        errors.append(f"Ismeretlen mezők: {', '.join(unknown)}")
    for fid, v in values.items():
        spec = FIELDS_BY_ID.get(fid)
        if spec is None:
            continue
        if spec.type is FieldType.BOOLEAN:
            if not isinstance(v, bool):
                errors.append(f"{fid}: igen/nem értéket vár")
        elif isinstance(v, bool) or not isinstance(v, (int, Decimal)):
            errors.append(f"{fid}: számot vár, kapott: {type(v).__name__}")
        elif spec.type is FieldType.INTEGER and isinstance(v, Decimal) and v != v.to_integral_value():
            errors.append(f"{fid}: egész számot vár")
    bad = sorted(set(anomalies) - ANOMALY_CODES)
    if bad:
        errors.append(f"Ismeretlen anomáliakód: {', '.join(bad)}")
    return errors


def _json_value(fid: str, v: Value) -> Any:
    spec = FIELDS_BY_ID[fid]
    if spec.type is FieldType.BOOLEAN:
        return bool(v)
    if spec.type is FieldType.INTEGER:
        return int(Decimal(v).to_integral_value(rounding=ROUND_HALF_UP))
    q = _quantize(Decimal(v), spec.decimals or 0)
    # json can't emit Decimal; float of a quantized short decimal round-trips exactly in repr
    return int(q) if q == q.to_integral_value() else float(q)


def to_json(
    company: str,
    values: Mapping[str, Value],
    anomalies: list[str],
    sources: Mapping[str, str] | None = None,
) -> str:
    errors = validate(company, values, anomalies)
    if errors:
        raise SubmissionError(errors)
    doc = {
        "formatum": FORMAT_ID,
        "ceg": company,
        "ertekek": {f.id: _json_value(f.id, values[f.id]) for f in FIELDS},
        "anomaliak": sorted(set(anomalies)),
        "forrasok": dict(sources or {}),
    }
    return json.dumps(doc, ensure_ascii=False, indent=2)


def to_csv(company: str, values: Mapping[str, Value], anomalies: list[str]) -> str:
    errors = validate(company, values, anomalies)
    if errors:
        raise SubmissionError(errors)
    lines = [f"#formatum;{FORMAT_ID}", f"#ceg;{company}", "mezo;ertek"]
    for f in FIELDS:
        v = _json_value(f.id, values[f.id])
        if isinstance(v, bool):
            s = "igen" if v else "nem"
        else:
            s = str(v).replace(".", ",")
        lines.append(f"{f.id};{s}")
    lines.append(f"#anomaliak;{','.join(sorted(set(anomalies)))}")
    return "\n".join(lines) + "\n"

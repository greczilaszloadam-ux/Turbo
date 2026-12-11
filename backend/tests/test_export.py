import json
from decimal import Decimal

import pytest

from app.export.fields import FIELDS, FieldType
from app.export.mkik import SubmissionError, to_csv, to_json


def _zero_values() -> dict:
    out = {}
    for f in FIELDS:
        out[f.id] = False if f.type is FieldType.BOOLEAN else (Decimal("0") if f.type is FieldType.NUMBER else 0)
    return out


def test_registry_has_54_unique_fields():
    assert len(FIELDS) == 54
    assert len({f.id for f in FIELDS}) == 54


def test_json_numbers_are_numbers_not_strings():
    vals = _zero_values()
    vals["E01"] = Decimal("244.0324")
    vals["M01"] = 33
    vals["T03"] = True
    doc = json.loads(to_json("04", vals, ["MERTEKEGYSEG_MJ"]))
    assert doc["formatum"] == "MKIK-ESG-2026"
    assert doc["ertekek"]["E01"] == 244.032
    assert isinstance(doc["ertekek"]["E01"], float)
    assert doc["ertekek"]["M01"] == 33
    assert doc["ertekek"]["T03"] is True
    assert list(doc["ertekek"]) == [f.id for f in FIELDS]


def test_half_up_rounding_at_output_only():
    vals = _zero_values()
    vals["G01"] = Decimal("1.005")
    assert json.loads(to_json("01", vals, []))["ertekek"]["G01"] == 1.01


def test_missing_field_rejected():
    vals = _zero_values()
    del vals["P06"]
    with pytest.raises(SubmissionError, match="P06"):
        to_json("01", vals, [])


def test_unknown_anomaly_and_bad_type_rejected():
    vals = _zero_values()
    vals["E01"] = "12"
    with pytest.raises(SubmissionError) as e:
        to_json("01", vals, ["FOO"])
    assert any("E01" in m for m in e.value.errors)
    assert any("FOO" in m for m in e.value.errors)


def test_csv_uses_decimal_comma_and_igen_nem():
    vals = _zero_values()
    vals["E01"] = Decimal("1.5")
    vals["P01"] = True
    csv = to_csv("02", vals, ["KIUGRO_ERTEK"])
    assert "E01;1,5" in csv
    assert "P01;igen" in csv
    assert csv.splitlines()[0] == "#formatum;MKIK-ESG-2026"
    assert csv.rstrip().endswith("#anomaliak;KIUGRO_ERTEK")

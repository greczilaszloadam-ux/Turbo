"""Golden test: full pipeline on the three sample companies vs the official references,
using the exact comparison rule of the official ellenorzo.py."""
import json
from pathlib import Path

import pytest

from app.export.fields import FIELDS
from app.export.mkik import to_json
from app.pipeline import run_folder

FIX = Path(__file__).parent / "fixtures"
COMPANIES = {"01": "01_Kovaszos_Kenyer_Kft", "02": "02_Precizfem_Kft", "03": "03_Tiszaut_Trans_Kft"}


def same(ftype, decimals, got, ref):
    if ftype == "logikai":
        return got is ref
    if ftype == "egesz":
        return int(got) == int(ref)
    return abs(float(got) - float(ref)) <= 0.5 * 10 ** -decimals + 1e-9


@pytest.mark.parametrize("ceg", sorted(COMPANIES))
def test_company_matches_reference(ceg):
    answers = json.loads((FIX / "answers" / f"{ceg}.json").read_text())
    res = run_folder(FIX / "mintacegek" / COMPANIES[ceg], answers)
    out = json.loads(to_json(ceg, res.mkik_values(), res.output.anomaly_codes, res.sources()))
    ref = json.loads(next((FIX / "fejlesztesi_referencia").glob(f"{ceg}_*.json")).read_text())
    bad = [f.id for f in FIELDS if not same(f.type.value, f.decimals or 0, out["ertekek"][f.id], ref["ertekek"][f.id])]
    assert bad == []
    assert sorted(out["anomaliak"]) == sorted(ref["anomaliak"])


def test_missing_answers_become_questions_not_values():
    res = run_folder(FIX / "mintacegek" / COMPANIES["01"], {})
    assert set(res.output.questions) == {"T03", "C01", "C02", "P01", "P02", "P03", "P04", "P05", "P06"}
    assert all(res.output.results[q].origin == "missing" for q in res.output.questions)


def test_deterministic_rerun():
    a = run_folder(FIX / "mintacegek" / COMPANIES["02"], {})
    b = run_folder(FIX / "mintacegek" / COMPANIES["02"], {})
    assert {k: v.value for k, v in a.output.results.items()} == {k: v.value for k, v in b.output.results.items()}

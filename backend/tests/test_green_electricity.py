"""Methodology: renewable = own solar self-consumption + guarantee-of-origin (GO) electricity."""
import json
from decimal import Decimal
from pathlib import Path

from app.calc.engine import run
from app.calc.factors import load_factors
from app.extract.ingest import ingest_folder

FIX = Path(__file__).parent / "fixtures"
CO = FIX / "mintacegek" / "01_Kovaszos_Kenyer_Kft"
ANS = json.loads((FIX / "answers" / "01.json").read_text())


def _with_green(go_kwh=None):
    ing = ingest_folder(CO)
    recs = ing.records
    el = [r for r in recs if r.kind == "electricity_invoice"]
    for r in el:
        r.data["green_mention"] = "Származási garanciával igazolt megújuló villamos energia"
        if go_kwh is not None:
            r.data["go_kwh"] = Decimal(go_kwh)
    return ing, len(el)


def test_green_mention_without_amount_asks_question():
    ing, _ = _with_green()
    out = run(ing.records, ing.profile, ANS, load_factors())
    assert "ZOLDARAM" in out.questions
    ans = dict(ANS, ZOLDARAM=10000)
    out2 = run(ing.records, ing.profile, ans, load_factors())
    assert "ZOLDARAM" not in out2.questions
    assert out2.results["E09"].value == out2.results["E02"].value + Decimal(10)


def test_green_amount_on_invoices_is_summed():
    ing, n = _with_green("1000")
    out = run(ing.records, ing.profile, ANS, load_factors())
    assert "ZOLDARAM" not in out.questions
    assert out.results["E09"].value == out.results["E02"].value + Decimal(n)


def test_no_green_no_question():
    ing = ingest_folder(CO)
    out = run(ing.records, ing.profile, ANS, load_factors())
    assert "ZOLDARAM" not in out.questions

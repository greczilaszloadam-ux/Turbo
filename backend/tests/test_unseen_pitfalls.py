"""Synthetic documents for pitfalls not present in samples 01-03 (MJ gas, GJ district heat,
year-crossing invoice, below-minimum-wage employee)."""
from datetime import date
from decimal import Decimal

from app.calc.engine import run
from app.calc.factors import load_factors
from app.extract.models import Record
from app.extract.pdf_parsers import parse_pdf_or_text

GAS_MJ = """Kárpát Minta Gázszolgáltató Zrt.
1117 Budapest, Próbaút 22.
Adószám: 1
Földgázszámla
Számla sorszáma
KMG-1
Elszámolási időszak
2025.01.01. – 2025.01.31.
Elszámolt energia
36 000 MJ
"""
HEAT_GJ = """Minta Távhő Zrt.
1000 Budapest
Adószám: 1
Távhőszolgáltatási számla
Számla sorszáma
TH-1
Elszámolási időszak
2024.12.15. – 2025.01.14.
Elszámolt hőmennyiség
31,000 GJ
"""


def test_gas_in_mj_converted_and_flagged():
    info, recs = parse_pdf_or_text("szamlak/foldgaz/2025-01.pdf", [GAS_MJ])
    assert info.doc_type == "gas_invoice"
    assert recs[0].get("quantity") == Decimal(10000)
    out = run(recs, {}, {}, load_factors())
    assert out.results["E03"].value == Decimal(10)
    assert "MERTEKEGYSEG_MJ" in out.anomaly_codes


def test_district_heat_in_gj_prorated_and_flagged():
    info, recs = parse_pdf_or_text("szamlak/tavho/2025-01.pdf", [HEAT_GJ])
    assert info.doc_type == "heat_invoice"
    assert recs[0].get("quantity") == Decimal("31") * Decimal("277.78")
    out = run(recs, {}, {}, load_factors())
    expected = Decimal("31") * Decimal("277.78") * 14 / 31 / 1000
    assert out.results["E04"].value == expected
    assert {"MERTEKEGYSEG_GJ", "IDOSZAK_ATNYULIK"} <= set(out.anomaly_codes)
    # Scope 2 uses the district heat factor 0.18
    assert out.results["G02"].value == expected * 1000 * Decimal("0.18") / 1000


def test_minimum_wage_check():
    def emp(i, sal, hrs):
        return Record("employee", "hr.xlsx", None, "", {"id": i, "gender": "nő", "entry": date(2020, 1, 1), "exit": None,
                                                        "contract": "határozatlan", "weekly_hours": Decimal(hrs), "base_salary": Decimal(sal),
                                                        "training_hours": Decimal(0), "collective": False})
    ok = run([emp("a", 290800, 40), emp("b", 145400, 20)], {}, {}, load_factors())
    assert ok.results["J01"].value is True
    bad = run([emp("a", 290799, 40)], {}, {}, load_factors())
    assert bad.results["J01"].value is False
    assert "MINIMALBER_ALATT" in bad.anomaly_codes

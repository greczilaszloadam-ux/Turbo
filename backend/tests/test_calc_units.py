"""Hand-calculated reference cases for the deterministic engine."""
from datetime import date
from decimal import Decimal

from app.calc.engine import outliers, prorate
from app.extract.models import parse_hu_number


def test_prorate_year_crossing_invoice():
    q, partial = prorate(Decimal(1000), date(2024, 12, 16), date(2025, 1, 15))
    assert partial and q == Decimal(1000) * 15 / 31


def test_prorate_inside_year_untouched():
    assert prorate(Decimal(7), date(2025, 3, 1), date(2025, 3, 31)) == (Decimal(7), False)


def test_hungarian_numbers():
    assert parse_hu_number("6 703 kWh") == Decimal(6703)
    assert parse_hu_number("43,47 l") == Decimal("43.47")
    assert parse_hu_number("−8 092 kWh") == Decimal(-8092)


def test_outlier_neighbour_rule():
    s = [(date(2025, m, 1), Decimal(v)) for m, v in enumerate([100, 100, 40, 100, 100], start=1)]
    assert outliers(s) == [date(2025, 3, 1)]

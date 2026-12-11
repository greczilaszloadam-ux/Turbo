"""Bonus features: rule-based suggestions quote their triggering indicator; advisor list shows key figures."""
import json
from pathlib import Path

from app.pipeline import run_folder
from app.suggestions import build

FIX = Path(__file__).parent / "fixtures"


def test_suggestions_are_triggered_by_indicators():
    ans = json.loads((FIX / "answers" / "03.json").read_text())
    res = run_folder(FIX / "mintacegek" / "03_Tiszaut_Trans_Kft", ans)
    out = build(res.output.results)
    titles = [s.title for s in out]
    assert "Csökkentse a flotta üzemanyag-felhasználását" in titles
    for s in out:
        assert s.fields and any(f in s.why for f in s.fields)  # every suggestion cites its field


def test_no_suggestion_without_data():
    assert build({}) == []

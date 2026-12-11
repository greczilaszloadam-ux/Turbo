import json
from pathlib import Path

from app.export.fields import ANOMALY_CODES, FIELDS

MEZOK = json.loads((Path(__file__).parents[1] / "vendor" / "mezok.json").read_text(encoding="utf-8"))


def test_fields_match_official_catalogue():
    official = {f["id"]: f for f in MEZOK["mezok"]}
    assert [f.id for f in FIELDS] == [f["id"] for f in MEZOK["mezok"]]
    for f in FIELDS:
        o = official[f.id]
        assert f.type.value == o["tipus"], f.id
        assert f.weight == o["suly"], f.id
        if f.type.value == "szam":
            assert f.decimals == o["tizedes"], f.id


def test_anomaly_codes_match_official():
    assert ANOMALY_CODES == {a["kod"] for a in MEZOK["anomalia_kodok"]}

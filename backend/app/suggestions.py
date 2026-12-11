"""Rule-based improvement suggestions (bonus feature: "Fejlesztési javaslatok").

Deterministic: every suggestion is triggered by a computed indicator value and quotes
that value. No savings estimates, no invented grant programmes, no LLM. The text is
general guidance, not expert advice (the page says so).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass
class Suggestion:
    area: str          # Energia, Kibocsátás, Hulladék, Munkavállalók, Irányítás
    title: str
    why: str           # quotes the triggering indicator(s)
    action: str
    fields: list[str]


def _v(eff: dict[str, Any], fid: str):
    r = eff.get(fid)
    if r is None or r.origin == "missing" or r.value is None:
        return None
    return r.value


def _d(x) -> Decimal:
    return Decimal(str(x))


def _fmt(x, nd: int = 1) -> str:
    q = _d(x).quantize(Decimal(1) / (Decimal(10) ** nd)) if nd else _d(x).quantize(Decimal(1))
    return f"{q:,}".replace(",", " ").replace(".", ",")


def build(eff: dict[str, Any]) -> list[Suggestion]:
    out: list[Suggestion] = []
    e08, e11 = _v(eff, "E08"), _v(eff, "E11")
    if e11 is not None and _d(e11) < 20:
        out.append(Suggestion("Energia", "Növelje a megújuló energia arányát",
            f"A megújuló energia aránya {_fmt(e11)} % (E11).",
            "Vizsgálja meg napelemes rendszer telepítését a tetőn, vagy zöld (megújuló eredetű) villamosenergia-termék vásárlását.",
            ["E11", "E02"]))
    fuel = [x for x in (_v(eff, "E05"), _v(eff, "E06"), _v(eff, "E07")) if x is not None]
    if e08 and fuel and _d(e08) > 0:
        share = sum(_d(x) for x in fuel) / _d(e08) * 100
        if share >= 25:
            out.append(Suggestion("Energia", "Csökkentse a flotta üzemanyag-felhasználását",
                f"Az üzemanyagok (gázolaj, benzin, LPG) a teljes energiafelhasználás {_fmt(share)} %-át adják (E05–E07 / E08).",
                "Útvonaltervezés, takarékos vezetési képzés, és a csereciklusban hibrid vagy elektromos járművek mérlegelése.",
                ["E05", "E06", "E07"]))
    e03 = _v(eff, "E03")
    if e08 and e03 is not None and _d(e08) > 0 and _d(e03) / _d(e08) * 100 >= 30:
        out.append(Suggestion("Energia", "Vizsgálja felül a fűtési rendszert",
            f"A földgáz a teljes energiafelhasználás {_fmt(_d(e03) / _d(e08) * 100)} %-a (E03 / E08).",
            "Energetikai átvilágítás, épületszigetelés, hőszivattyús vagy hővisszanyerős megoldások vizsgálata.",
            ["E03"]))
    g01, g02 = _v(eff, "G01"), _v(eff, "G02")
    if g01 is not None and g02 is not None and (_d(g01) + _d(g02)) > 0:
        big = "Scope 1 (saját égetés, járművek)" if _d(g01) >= _d(g02) else "Scope 2 (vásárolt villamos energia, távhő)"
        out.append(Suggestion("Kibocsátás", "Tűzzön ki kibocsátás-csökkentési célt",
            f"A Scope 1 + 2 kibocsátás {_fmt(_d(g01) + _d(g02), 2)} tCO2e (G03); a nagyobb tétel a {big}.",
            "Rögzítsen egy mérhető célt (pl. a következő évekre vállalt százalékos csökkentést), és évente kövesse ugyanezzel az eszközzel.",
            ["G01", "G02", "G03"]))
    h07, h01 = _v(eff, "H07"), _v(eff, "H01")
    if h07 is not None and h01 and _d(h01) > 0 and _d(h07) < 50:
        out.append(Suggestion("Hulladék", "Javítsa a hulladék újrahasznosítási arányát",
            f"Az újrahasznosítási arány {_fmt(h07)} % (H07).",
            "Szelektív gyűjtés bővítése, a hulladékkezelővel R-kódos (hasznosítási) átadás egyeztetése a D-kódos ártalmatlanítás helyett.",
            ["H07", "H04", "H06"]))
    h02 = _v(eff, "H02")
    if h02 is not None and h01 and _d(h01) > 0 and _d(h02) > 0:
        out.append(Suggestion("Hulladék", "Kövesse kiemelten a veszélyes hulladékot",
            f"A veszélyes hulladék {_fmt(h02, 3)} t (H02).",
            "Vizsgálja meg, kiváltható-e a keletkezést okozó anyag (pl. oldószer, festék) kevésbé veszélyesre.",
            ["H02"]))
    s04 = _v(eff, "S04")
    if s04 is not None and _d(s04) > 0:
        out.append(Suggestion("Munkavállalók", "Erősítse a munkavédelmet",
            f"A baleseti ráta {_fmt(s04, 2)} eset / 1 000 000 óra (S04).",
            "Elemezze a balesetek okait, és ezek alapján frissítse a munkavédelmi oktatást és az egyéni védőeszközöket.",
            ["S01", "S04"]))
    j02 = _v(eff, "J02")
    if j02 is not None and abs(_d(j02)) >= 10:
        out.append(Suggestion("Munkavállalók", "Vizsgálja meg a nemek közötti bérkülönbséget",
            f"A nemek közötti bérszakadék {_fmt(j02)} % (J02).",
            "Nézze át az azonos munkakörök bérezését; az EU bértranszparencia-irányelv a következő években erre külön figyelmet ad.",
            ["J02"]))
    j06 = _v(eff, "J06")
    if j06 is not None and _d(j06) < 8:
        out.append(Suggestion("Munkavállalók", "Bővítse a képzéseket",
            f"Az átlagos képzési óraszám {_fmt(j06)} óra/fő (J06).",
            "Éves képzési terv készítése, a belső betanítások dokumentálása (ezek is képzési óráknak számítanak).",
            ["J06"]))
    m10 = _v(eff, "M10")
    if m10 is not None and _d(m10) >= 20:
        out.append(Suggestion("Munkavállalók", "Csökkentse a fluktuációt",
            f"A fluktuáció {_fmt(m10)} % (M10).",
            "Kilépő interjúk, a munkakörülmények és a bérezés felülvizsgálata.",
            ["M10"]))
    policies = {"P01": "írásos környezetvédelmi szabályzat", "P03": "írásos munkavédelmi szabályzat",
                "P04": "etikai kódex / korrupcióellenes szabályzat", "P05": "visszaélés-bejelentési rendszer",
                "P06": "beszállítói magatartási kódex"}
    missing = [(k, t) for k, t in policies.items() if _v(eff, k) is False]
    if missing:
        out.append(Suggestion("Irányítás", "Pótolja a hiányzó szabályzatokat",
            "Nincs: " + ", ".join(f"{t} ({k})" for k, t in missing) + ".",
            "Ezeket a nagyvállalati partnerek beszállítói kérdőívei rendszeresen kérik; egyszerű, a cég méretéhez illő dokumentum is elég lehet.",
            [k for k, _ in missing]))
    return out

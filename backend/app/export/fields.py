"""MKIK-ESG-2026 field registry.

Transcribed from the official field table at https://hackx.hu/resztvevok.php#formatum
(read 2026-12-11). Must be kept in sync with mezok.json from the competitor package;
tests/test_export.py checks the count and ID set.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

FORMAT_ID = "MKIK-ESG-2026"


class FieldType(str, Enum):
    NUMBER = "szam"  # decimal number with stated precision (mezok.json tipus)
    INTEGER = "egesz"
    BOOLEAN = "logikai"


@dataclass(frozen=True)
class FieldSpec:
    id: str
    name_hu: str
    unit: str
    type: FieldType
    decimals: int | None
    weight: int
    reference: str


N, I, B = FieldType.NUMBER, FieldType.INTEGER, FieldType.BOOLEAN

FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("E01", "Hálózatból vételezett villamos energia", "MWh", N, 3, 3, "VSME B3"),
    FieldSpec("E02", "Saját napelemes termelés, helyben felhasználva", "MWh", N, 3, 3, "VSME B3"),
    FieldSpec("E03", "Földgáz", "MWh", N, 3, 3, "VSME B3"),
    FieldSpec("E04", "Távhő", "MWh", N, 3, 3, "VSME B3"),
    FieldSpec("E05", "Gázolaj", "MWh", N, 3, 3, "VSME B3"),
    FieldSpec("E06", "Benzin", "MWh", N, 3, 3, "VSME B3"),
    FieldSpec("E07", "LPG / PB-gáz", "MWh", N, 3, 3, "VSME B3"),
    FieldSpec("E08", "Teljes energiafelhasználás", "MWh", N, 3, 3, "VSME B3 · kérdőív K03"),
    FieldSpec("E09", "Ebből megújuló", "MWh", N, 3, 3, "VSME B3"),
    FieldSpec("E10", "Ebből nem megújuló", "MWh", N, 3, 3, "VSME B3"),
    FieldSpec("E11", "Megújuló energia aránya", "%", N, 1, 3, "VSME B3 · kérdőív K04"),
    FieldSpec("G01", "Scope 1 kibocsátás", "tCO2e", N, 2, 3, "VSME B3 · kérdőív K05"),
    FieldSpec("G02", "Scope 2 kibocsátás (helyalapú)", "tCO2e", N, 2, 3, "VSME B3 · kérdőív K06"),
    FieldSpec("G03", "Scope 1 + 2 összesen", "tCO2e", N, 2, 3, "VSME B3"),
    FieldSpec("G04", "ÜHG-intenzitás", "tCO2e / millió Ft árbevétel", N, 4, 3, "VSME B3"),
    FieldSpec("T01", "Telephely összterülete", "m²", I, 0, 1, "VSME B5"),
    FieldSpec("T02", "Beépített vagy burkolt terület", "m²", I, 0, 1, "VSME B5"),
    FieldSpec("T03", "Telephely védett terület közelében (1 km-en belül)", "–", B, None, 1, "VSME B5 · kérdőív K11"),
    FieldSpec("V01", "Vízkivétel", "m³", I, 0, 1, "VSME B6 · kérdőív K07"),
    FieldSpec("H01", "Keletkezett hulladék összesen", "t", N, 3, 1, "VSME B7 · kérdőív K08"),
    FieldSpec("H02", "Ebből veszélyes", "t", N, 3, 1, "VSME B7 · kérdőív K09"),
    FieldSpec("H03", "Ebből nem veszélyes", "t", N, 3, 1, "VSME B7"),
    FieldSpec("H04", "Újrahasznosításra átadott (R2–R11)", "t", N, 3, 1, "VSME B7"),
    FieldSpec("H05", "Energetikai hasznosításra átadott (R1)", "t", N, 3, 1, "VSME B7"),
    FieldSpec("H06", "Ártalmatlanított (D kódok)", "t", N, 3, 1, "VSME B7"),
    FieldSpec("H07", "Újrahasznosítási arány", "%", N, 1, 1, "kérdőív K10"),
    FieldSpec("M01", "Létszám 2025.12.31-én", "fő", I, 0, 1, "VSME B8 · kérdőív K12"),
    FieldSpec("M02", "Ebből férfi", "fő", I, 0, 1, "VSME B8"),
    FieldSpec("M03", "Ebből nő", "fő", I, 0, 1, "VSME B8"),
    FieldSpec("M04", "A nők aránya", "%", N, 1, 1, "kérdőív K13"),
    FieldSpec("M05", "Határozatlan idejű szerződéssel", "fő", I, 0, 1, "VSME B8"),
    FieldSpec("M06", "Határozott idejű szerződéssel", "fő", I, 0, 1, "VSME B8"),
    FieldSpec("M07", "Teljes munkaidős", "fő", I, 0, 1, "VSME B8"),
    FieldSpec("M08", "Részmunkaidős", "fő", I, 0, 1, "VSME B8"),
    FieldSpec("M09", "2025-ben kilépők", "fő", I, 0, 1, "VSME B8"),
    FieldSpec("M10", "Fluktuáció", "%", N, 1, 1, "VSME B8"),
    FieldSpec("S01", "Munkabalesetek száma", "db", I, 0, 1, "VSME B9 · kérdőív K14"),
    FieldSpec("S02", "Halálos munkabalesetek", "db", I, 0, 1, "VSME B9 · kérdőív K15"),
    FieldSpec("S03", "Ledolgozott órák", "óra", I, 0, 1, "VSME B9"),
    FieldSpec("S04", "Baleseti ráta", "eset / 1 000 000 óra", N, 2, 1, "VSME B9"),
    FieldSpec("J01", "Minden munkavállaló legalább minimálbért kap", "–", B, None, 1, "VSME B10"),
    FieldSpec("J02", "Nemek közötti bérszakadék", "%", N, 1, 1, "VSME B10"),
    FieldSpec("J03", "Kollektív szerződés lefedettsége", "%", N, 1, 1, "VSME B10 · kérdőív K17"),
    FieldSpec("J04", "Átlagos képzési óra – férfiak", "óra/fő", N, 1, 1, "VSME B10"),
    FieldSpec("J05", "Átlagos képzési óra – nők", "óra/fő", N, 1, 1, "VSME B10"),
    FieldSpec("J06", "Átlagos képzési óra – összesen", "óra/fő", N, 1, 1, "kérdőív K18"),
    FieldSpec("C01", "Korrupció/vesztegetés miatti elítélések", "db", I, 0, 1, "VSME B11"),
    FieldSpec("C02", "Korrupció/vesztegetés miatti bírságok", "Ft", I, 0, 1, "VSME B11"),
    FieldSpec("P01", "Írásos környezetvédelmi szabályzat", "–", B, None, 1, "VSME B2 · kérdőív K01"),
    FieldSpec("P02", "ISO 14001 tanúsítás", "–", B, None, 1, "VSME B2 · kérdőív K02"),
    FieldSpec("P03", "Írásos munkavédelmi szabályzat", "–", B, None, 1, "kérdőív K16"),
    FieldSpec("P04", "Etikai kódex / korrupcióellenes szabályzat", "–", B, None, 1, "kérdőív K19"),
    FieldSpec("P05", "Visszaélés-bejelentési rendszer", "–", B, None, 1, "kérdőív K21"),
    FieldSpec("P06", "Beszállítói magatartási kódex", "–", B, None, 1, "kérdőív K22"),
)

FIELDS_BY_ID: dict[str, FieldSpec] = {f.id: f for f in FIELDS}

ANOMALY_CODES: frozenset[str] = frozenset(
    {
        "HIANYZO_SZAMLA",
        "HELYESBITO_SZAMLA",
        "IDOSZAK_ATNYULIK",
        "KIUGRO_ERTEK",
        "SZKENNELT_DOKUMENTUM",
        "NEM_UZEMANYAG_TETEL",
        "FLOTTA_VALTOZAS",
        "MERTEKEGYSEG_MJ",
        "MERTEKEGYSEG_GJ",
        "MERTEKEGYSEG_TONNA",
        "MERTEKEGYSEG_DARAB_KG",
        "MINIMALBER_ALATT",
    }
)

COMPANY_CODES: frozenset[str] = frozenset({"01", "02", "03", "04"})

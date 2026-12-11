"""Versioned, hash-pinned emission factor dataset and methodology file."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

DATA = Path(__file__).parent / "data"
FACTOR_FILE = DATA / "emisszios_tenyezok_verseny_konvencio.json"
METHOD_FILE = DATA / "modszertan.md"

# Pinned at vendoring time (2026-12-11). A changed file must be a new dataset version.
FACTOR_SHA256 = "PINNED_AT_IMPORT"
DATASET_CODE = "verseny_konvencio_2026"
METHODOLOGY_CODE = "MKIK-2026-modszertan-1"


@dataclass(frozen=True)
class Factor:
    key: str
    unit: str
    kgco2e: Decimal
    kwh: Decimal
    scope: int | None
    renewable: bool


@dataclass(frozen=True)
class FactorSet:
    code: str
    sha256: str
    official: bool
    factors: dict[str, Factor]
    conversions: dict[str, Decimal]
    methodology_code: str
    methodology_sha256: str

    def f(self, key: str) -> Factor:
        if key not in self.factors:
            raise KeyError(f"Unknown emission factor '{key}' – never defaulted")
        return self.factors[key]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_factors() -> FactorSet:
    raw = json.loads(FACTOR_FILE.read_text(encoding="utf-8"), parse_float=Decimal)
    facs = {
        k: Factor(k, v["egyseg"], Decimal(v["kgco2e"]), Decimal(v["kwh"]), v["scope"], bool(v["megujulo"]))
        for k, v in raw["tenyezok"].items()
    }
    conv = {k: Decimal(v) for k, v in raw["atvaltasok"].items()}
    return FactorSet(DATASET_CODE, _sha(FACTOR_FILE), False, facs, conv, METHODOLOGY_CODE, _sha(METHOD_FILE))

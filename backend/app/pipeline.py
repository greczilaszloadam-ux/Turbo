"""End-to-end pipeline: folder -> records -> engine -> MKIK values."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from .calc.engine import EngineOutput, run
from .calc.factors import FactorSet, load_factors
from .export.fields import FIELDS, FieldType
from .extract.ingest import Ingested, ingest_folder


@dataclass
class PipelineResult:
    ingested: Ingested
    output: EngineOutput
    factors: FactorSet

    def mkik_values(self) -> dict[str, Any]:
        vals: dict[str, Any] = {}
        for f in FIELDS:
            v = self.output.results[f.id].value
            if f.type is FieldType.BOOLEAN:
                vals[f.id] = bool(v)
            elif f.type is FieldType.INTEGER:
                vals[f.id] = int(Decimal(v).to_integral_value()) if not isinstance(v, bool) else int(v)
            else:
                vals[f.id] = Decimal(v)
        return vals

    def sources(self) -> dict[str, str]:
        out = {}
        for fid, r in self.output.results.items():
            docs = sorted({i["document"] for i in r.inputs if i.get("document")})
            if docs:
                head = docs[0] if len(docs) == 1 else f"{len(docs)} dokumentum, pl. {docs[0]}"
                out[fid] = f"{head} – {r.formula}"[:300]
            else:
                out[fid] = r.formula[:300]
        return out


def run_folder(folder: Path, answers: dict[str, Any], cache_dir: Path | None = None) -> PipelineResult:
    ing = ingest_folder(folder, cache_dir)
    fs = load_factors()
    scanned = [d.path for d in ing.documents if d.scanned]
    out = run(ing.records, ing.profile, answers, fs, scanned)
    return PipelineResult(ing, out, fs)

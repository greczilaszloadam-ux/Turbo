"""CLI: python -m app.cli <company_folder> --ceg 04 --answers answers.json --out kimenet.json"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .export.mkik import to_csv, to_json
from .pipeline import run_folder


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--ceg", required=True)
    ap.add_argument("--answers", type=Path)
    ap.add_argument("--out", type=Path, default=Path("kimenet.json"))
    a = ap.parse_args()
    answers = json.loads(a.answers.read_text(encoding="utf-8")) if a.answers else {}
    res = run_folder(a.folder, answers)
    vals = res.mkik_values()
    txt = to_json(a.ceg, vals, res.output.anomaly_codes, res.sources())
    a.out.write_text(txt, encoding="utf-8")
    a.out.with_suffix(".csv").write_text(to_csv(a.ceg, vals, res.output.anomaly_codes), encoding="utf-8")
    if res.output.questions:
        print("Megválaszolatlan kérdések:", ", ".join(res.output.questions))
    for f in res.output.findings:
        print(f"[{f.code}] {f.message}")
    print(f"Kész: {a.out}")


if __name__ == "__main__":
    main()

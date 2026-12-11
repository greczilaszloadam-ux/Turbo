#!/usr/bin/env python3
"""MKIK AI hackaton – ESG-kimenet ellenőrző (ugyanaz a szabály, mint a webes felületen).

    python3 ellenorzo.py kimenet.json|kimenet.csv [referencia.json]
"""
import json, sys, os, csv
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
CAT = json.load(open(os.path.join(HERE, "mezok.json"), encoding="utf-8"))
FIELDS = {f["id"]: f for f in CAT["mezok"]}
CODES = {a["kod"] for a in CAT["anomalia_kodok"]}
CEGEK = {c["azonosito"] for c in CAT["cegek"]}


def rnd(x, d):
    return float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP))


def parse_bool(s):
    s = s.strip().lower()
    if s in ("igen", "true", "1", "i"): return True
    if s in ("nem", "false", "0", "n"): return False
    raise ValueError


def load(path):
    raw = open(path, encoding="utf-8-sig").read()
    if path.lower().endswith(".csv"):
        d = {"ertekek": {}, "anomaliak": []}; errs = []
        for row in csv.reader(raw.splitlines(), delimiter=";"):
            if not row or not row[0].strip(): continue
            k = row[0].strip(); v = row[1].strip() if len(row) > 1 else ""
            if k == "#formatum": d["formatum"] = v
            elif k == "#ceg": d["ceg"] = v
            elif k == "#anomaliak": d["anomaliak"] = [x.strip() for x in v.split(",") if x.strip()]
            elif k == "mezo" or k.startswith("#"): continue
            elif v == "": continue
            else:
                f = FIELDS.get(k)
                if not f: errs.append(f"Ismeretlen mező: {k}"); continue
                try:
                    if f["tipus"] == "logikai": d["ertekek"][k] = parse_bool(v)
                    elif f["tipus"] == "egesz": d["ertekek"][k] = int(v.replace(" ", ""))
                    else: d["ertekek"][k] = float(v.replace(" ", "").replace(",", "."))
                except ValueError:
                    errs.append(f"{k}: érvénytelen érték ({v!r})")
        return d, errs
    return json.loads(raw), []


def validate(d):
    errs, warns = [], []
    if not isinstance(d, dict): return ["A fájl gyökere objektum legyen."], warns
    if d.get("formatum") != CAT["formatum"]: errs.append(f"A 'formatum' értéke legyen \"{CAT['formatum']}\".")
    if str(d.get("ceg")) not in CEGEK: errs.append("A 'ceg' értéke legyen: " + ", ".join(sorted(CEGEK)) + ".")
    vals = d.get("ertekek")
    if not isinstance(vals, dict): errs.append("Hiányzik az 'ertekek' objektum."); vals = {}
    for k, v in vals.items():
        f = FIELDS.get(k)
        if not f: errs.append(f"Ismeretlen mező: {k}"); continue
        if f["tipus"] == "logikai" and not isinstance(v, bool): errs.append(f"{k}: logikai érték kell (true/false), kapott: {v!r}")
        elif f["tipus"] == "egesz" and (isinstance(v, bool) or not isinstance(v, int)) and not (isinstance(v, float) and v.is_integer()):
            errs.append(f"{k}: egész szám kell, kapott: {v!r}")
        elif f["tipus"] == "szam" and (isinstance(v, bool) or not isinstance(v, (int, float))): errs.append(f"{k}: szám kell, kapott: {v!r}")
    missing = [k for k in FIELDS if k not in vals]
    if missing: warns.append(f"{len(missing)} mező hiányzik (0 pontot érnek): " + ", ".join(missing))
    an = d.get("anomaliak", [])
    if not isinstance(an, list): errs.append("Az 'anomaliak' lista legyen.")
    else:
        bad = [a for a in an if a not in CODES]
        if bad: errs.append("Ismeretlen anomáliakód: " + ", ".join(map(str, bad)))
    return errs, warns


def same(f, got, ref):
    if got is None: return False
    if f["tipus"] == "logikai": return got is ref
    if f["tipus"] == "egesz": return int(got) == int(ref)
    return abs(float(got) - float(ref)) <= 0.5 * 10 ** -f["tizedes"] + 1e-9


def score(d, ref):
    vals = d.get("ertekek", {}); rv = ref["ertekek"]
    ok_w = tot_w = 0; rows = []
    for k, f in FIELDS.items():
        g = vals.get(k); r = rv[k]; ok = same(f, g, r)
        tot_w += f["suly"]; ok_w += f["suly"] if ok else 0
        rows.append((k, f["megnevezes"], r, g, ok))
    exp, got = set(ref.get("anomaliak", [])), set(d.get("anomaliak", []))
    return round(30 * ok_w / tot_w, 1), rows, exp, got


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3): print(__doc__); sys.exit(1)
    d, perrs = load(sys.argv[1])
    errs, warns = validate(d)
    errs = perrs + errs
    for w in warns: print("FIGYELEM:", w)
    if errs:
        print("A FÁJL NEM FELEL MEG A FORMÁTUMNAK – a felület elutasítaná:"); [print("  -", e) for e in errs]; sys.exit(2)
    print("Formátum: rendben.")
    if len(sys.argv) == 3:
        ref = json.load(open(sys.argv[2], encoding="utf-8"))
        if str(ref.get("ceg")) != str(d.get("ceg")): print("FIGYELEM: a referencia más cégé!")
        p, rows, exp, got = score(d, ref)
        bad = [r for r in rows if not r[4]]
        print(f"Automatikus pont: {p} / 30  ({len(rows) - len(bad)}/{len(rows)} mező egyezik)")
        for k, n, r, g, _ in bad: print(f"  ✗ {k} {n}: várt {r!r}, kapott {g!r}")
        print(f"Anomáliák: {len(exp & got)}/{len(exp)} felismerve" + (f"; hiányzik: {', '.join(sorted(exp - got))}" if exp - got else "") + (f"; nem várt: {', '.join(sorted(got - exp))}" if got - exp else ""))

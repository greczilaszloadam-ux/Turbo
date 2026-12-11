"""Deterministic ESG calculation engine (MKIK modszertan.md).

Pure functions over extracted records, manual answers and a factor set.
No network, no LLM, Decimal arithmetic, no intermediate rounding.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Iterable

from ..extract.models import Record
from .factors import FactorSet

D0 = Decimal(0)
YEAR_START, YEAR_END = date(2025, 1, 1), date(2025, 12, 31)
MIN_WAGE = Decimal(290800)
HU_MONTHS = ["január", "február", "március", "április", "május", "június", "július",
             "augusztus", "szeptember", "október", "november", "december"]


@dataclass
class Result:
    field: str
    value: Any
    formula: str
    inputs: list[dict] = field(default_factory=list)
    origin: str = "calculated"  # calculated | manual | missing | estimated
    factors: list[dict] = field(default_factory=list)
    status: str = "validated"  # validated | needs_review | missing


@dataclass
class Finding:
    code: str
    message: str
    documents: list[str] = field(default_factory=list)
    fields: list[str] = field(default_factory=list)


@dataclass
class EngineOutput:
    results: dict[str, Result]
    findings: list[Finding]
    questions: list[str]  # question keys still needing an answer

    @property
    def anomaly_codes(self) -> list[str]:
        from ..export.fields import ANOMALY_CODES

        return sorted({f.code for f in self.findings if f.code in ANOMALY_CODES})


def _inp(r: Record, qty: Decimal, unit: str, note: str = "") -> dict:
    return {"document": r.document, "page": r.page, "source_text": r.source_text, "quantity": str(qty),
            "unit": unit, "extractor": r.extractor, "confidence": r.confidence, "note": note}


def _days(a: date, b: date) -> int:
    return (b - a).days + 1


def prorate(qty: Decimal, start: date, end: date) -> tuple[Decimal, bool]:
    s, e = max(start, YEAR_START), min(end, YEAR_END)
    if e < s:
        return D0, True
    if s == start and e == end:
        return qty, False
    return qty * Decimal(_days(s, e)) / Decimal(_days(start, end)), True


# ---------------------------------------------------------------- metered invoices
def metered_series(records: list[Record], kind: str, findings: list[Finding]) -> tuple[Decimal, list[dict], list[tuple[date, Decimal]]]:
    """Sum an invoice series for the year: corrections, pro-rata, gap reconstruction."""
    inv = [r for r in records if r.kind == kind and r.status != "rejected"]
    # corrective invoices supersede the original
    corrected = {r.get("corrects_invoice") for r in inv if r.get("corrective")}
    for r in inv:
        if r.get("invoice_number") in corrected and not r.get("corrective"):
            r.status = "superseded"
            findings.append(Finding("HELYESBITO_SZAMLA", f"A(z) {r.get('invoice_number')} számlát helyesbítő számla váltja fel; csak a helyesbített mennyiség számít.", [r.document]))
    active = [r for r in inv if r.status != "superseded" and r.get("quantity") is not None and r.get("period_start")]
    total, inputs, monthly = D0, [], []
    for r in sorted(active, key=lambda x: x.get("period_start")):
        q, partial = prorate(r.get("quantity"), r.get("period_start"), r.get("period_end"))
        note = ""
        if partial:
            note = f"időarányos: {r.get('period_start')}–{r.get('period_end')} → 2025-re eső rész"
            findings.append(Finding("IDOSZAK_ATNYULIK", f"{r.document}: az elszámolási időszak átnyúlik a tárgyéven, napok arányában megosztva.", [r.document]))
        if r.get("billed_unit") == "MJ":
            findings.append(Finding("MERTEKEGYSEG_MJ", f"{r.document}: MJ-ban elszámolt gáz, kWh = MJ / 3,6.", [r.document]))
            note += " MJ/3,6"
        if r.get("billed_unit") == "GJ":
            findings.append(Finding("MERTEKEGYSEG_GJ", f"{r.document}: GJ-ban elszámolt távhő, 1 GJ = 277,78 kWh.", [r.document]))
            note += " GJ×277,78"
        if q:
            total += q
            inputs.append(_inp(r, q, "kWh" if kind != "water_invoice" else "m3", note.strip()))
            monthly.append((r.get("period_start"), r.get("quantity") / Decimal(_days(r.get("period_start"), r.get("period_end")))))
    # coverage gaps inside the year → reconstruct from meter readings
    covered: list[tuple[date, date]] = sorted((r.get("period_start"), r.get("period_end")) for r in active)
    if covered:
        cursor = YEAR_START
        for s, e in covered + [(YEAR_END + timedelta(days=1), YEAR_END + timedelta(days=1))]:
            if s > cursor and cursor <= YEAR_END:
                gap = (cursor, min(s - timedelta(days=1), YEAR_END))
                prev = next((r for r in sorted(active, key=lambda x: x.get("period_end"), reverse=True) if r.get("period_end") < gap[0]), None)
                nxt = next((r for r in sorted(active, key=lambda x: x.get("period_start")) if r.get("period_start") > gap[1]), None)
                unit_ok = prev is not None and nxt is not None and prev.get("meter_close_unit") == nxt.get("meter_open_unit") and prev.get("meter_close_unit") in ("kWh", "m3")
                same_unit_as_qty = unit_ok and (prev.get("meter_close_unit") == prev.get("unit"))
                if prev is not None and nxt is not None and same_unit_as_qty and prev.get("meter_close") is not None and nxt.get("meter_open") is not None:
                    q = nxt.get("meter_open") - prev.get("meter_close")
                    total += q
                    inputs.append({"document": f"{prev.document} + {nxt.document}", "page": 1,
                                   "source_text": f"pótolt hónap {gap[0]}–{gap[1]}: nyitó (köv. számla) {nxt.get('meter_open')} − záró (előző számla) {prev.get('meter_close')}",
                                   "quantity": str(q), "unit": prev.get("unit"), "extractor": "calc:meter_gap", "confidence": 1.0, "note": "becsült/pótolt"})
                    findings.append(Finding("HIANYZO_SZAMLA", f"Hiányzik a(z) {gap[0]:%Y-%m} időszak számlája ({kind}); a mennyiséget a szomszédos számlák mérőállásaiból pótoltuk ({q}).", [prev.document, nxt.document]))
                else:
                    findings.append(Finding("HIANYZO_SZAMLA", f"Hiányzik a(z) {gap[0]}–{gap[1]} időszak számlája ({kind}), és mérőállásból sem pótolható – kérjük pótolja.", []))
            cursor = max(cursor, e + timedelta(days=1))
    return total, inputs, monthly


def outliers(series: list[tuple[date, Decimal]], low: Decimal = Decimal("0.65"), high: Decimal = Decimal("1.55")) -> list[date]:
    """Flag a period whose (daily) value deviates strongly from the mean of its two neighbours.

    modszertan.md gives no threshold (OPEN_QUESTIONS Q-MET-1). Neighbour comparison is used so that
    normal seasonality (heating) is not flagged. Flags never change values.
    """
    pts = sorted((d, v) for d, v in series if v is not None)
    out = []
    for i in range(1, len(pts) - 1):
        ref = (pts[i - 1][1] + pts[i + 1][1]) / 2
        if ref > 0 and not (low <= pts[i][1] / ref <= high):
            out.append(pts[i][0])
    return out


# ---------------------------------------------------------------- main
def run(records: list[Record], profile: dict, answers: dict[str, Any], fs: FactorSet,
        scanned_docs: Iterable[str] = ()) -> EngineOutput:
    F: list[Finding] = []
    R: dict[str, Result] = {}
    kwh = lambda mwh: mwh  # noqa: E731

    def put(fid: str, value: Any, formula: str, inputs: list[dict] | None = None, origin: str = "calculated", factors: list[dict] | None = None, status: str = "validated") -> None:
        R[fid] = Result(fid, value, formula, inputs or [], origin, factors or [], status)

    for d in scanned_docs:
        F.append(Finding("SZKENNELT_DOKUMENTUM", f"{d}: csak képként elérhető, OCR-rel olvastuk be – ellenőrizze.", [d]))

    # ---- energy: metered
    el_kwh, el_in, el_series = metered_series(records, "electricity_invoice", F)
    gas_kwh, gas_in, gas_series = metered_series(records, "gas_invoice", F)
    heat_kwh, heat_in, heat_series = metered_series(records, "heat_invoice", F)
    water_m3, water_in, water_series = metered_series(records, "water_invoice", F)
    # heating series are seasonal and small in summer → wider band
    for name, s, docs, lo, hi in (("villamos energia", el_series, el_in, "0.65", "1.55"), ("földgáz", gas_series, gas_in, "0.5", "2.0"),
                                   ("távhő", heat_series, heat_in, "0.5", "2.0"), ("víz", water_series, water_in, "0.65", "1.55")):
        for d in outliers(s, Decimal(lo), Decimal(hi)):
            F.append(Finding("KIUGRO_ERTEK", f"Szokatlan havi {name}-fogyasztás: {d:%Y-%m} – ellenőrizze.", [i["document"] for i in docs if d.strftime("%Y-%m") in i["document"]]))

    # ---- solar self-consumption
    solar = [r for r in records if r.kind == "solar_month"]
    solar_kwh = sum((r.get("self_consumed") or D0 for r in solar), D0)
    solar_in = [_inp(r, r.get("self_consumed"), "kWh", "helyben felhasznált") for r in solar]
    solar_series = [(date(2025, HU_MONTHS.index(r.get("month").lower()) + 1, 1), r.get("self_consumed")) for r in solar if r.get("month", "").lower() in HU_MONTHS and r.get("self_consumed") is not None]
    for d in outliers(solar_series):
        F.append(Finding("KIUGRO_ERTEK", f"Szokatlan havi napelemes termelés: {d:%Y-%m} – ellenőrizze (pl. inverterhiba?).", sorted({r.document for r in solar})))

    # ---- fuels
    txns = [r for r in records if r.kind == "fuel_txn" and r.status != "rejected"]
    fleet = {r.get("plate") for r in records if r.kind == "vehicle"}
    nonfuel = [r for r in txns if r.get("non_fuel")]
    if nonfuel:
        F.append(Finding("NEM_UZEMANYAG_TETEL", f"{len(nonfuel)} nem üzemanyag tétel az üzemanyag-kivonatokon (pl. {nonfuel[0].get('product')}), kihagyva.", sorted({r.document for r in nonfuel})[:5]))
    fuel_l = {"diesel": D0, "petrol": D0, "lpg": D0}
    fuel_in: dict[str, list[dict]] = {k: [] for k in fuel_l}
    for r in txns:
        if r.get("non_fuel") or not (YEAR_START <= r.get("date") <= YEAR_END):
            continue
        fuel_l[r.get("fuel")] += r.get("quantity")
        fuel_in[r.get("fuel")].append(_inp(r, r.get("quantity"), "l"))
    if fleet:
        # OCR may garble plates: map an OCR plate to the fleet plate with the same digits (or 1 digit off, if unique)
        for r in txns:
            pl = r.get("plate")
            if pl in fleet or not r.extractor.startswith("ocr"):
                continue
            dig = pl[-3:]
            same = [f for f in fleet if f[-3:] == dig]
            near = [f for f in fleet if len(f) >= 3 and sum(a != b for a, b in zip(f[-3:], dig)) == 1]
            pick = same[0] if len(same) == 1 else (near[0] if len(near) == 1 else None)
            if pick:
                r.data["plate_ocr"] = pl
                r.data["plate"] = pick
        unknown = sorted({r.get("plate") for r in txns} - fleet)
        if unknown:
            F.append(Finding("FLOTTA_VALTOZAS", f"Év közben megszűnt vagy új jármű: {', '.join(unknown)} tankolt, de nincs az év végi flottalistán. Tankolásai beszámítva.", []))
    ocr_low = [r for r in txns if r.confidence < 0.9]
    # ---- LPG invoices (cylinders / kg / litres)
    lpg_kg, lpg_l_inv, lpg_in = D0, D0, []
    for r in records:
        if r.kind != "lpg_invoice" or r.get("quantity") is None:
            continue
        q, partial = prorate(r.get("quantity"), r.get("period_start") or YEAR_START, r.get("period_end") or YEAR_END)
        if r.get("unit") == "db":
            kg = q * fs.conversions["kg_per_PB_palack_11_5"]
            lpg_kg += kg
            lpg_in.append(_inp(r, kg, "kg", f"{q} db × 11,5 kg"))
            F.append(Finding("MERTEKEGYSEG_DARAB_KG", f"{r.document}: PB-gáz darabszámban (palack) számlázva, × 11,5 kg.", [r.document]))
        elif r.get("unit") == "kg":
            lpg_kg += q
            lpg_in.append(_inp(r, q, "kg"))
        else:
            lpg_l_inv += q
            lpg_in.append(_inp(r, q, "l"))
    lpg_l = fuel_l["lpg"] + lpg_l_inv

    f_el, f_gas, f_heat = fs.f("villamos_halozat"), fs.f("foldgaz"), fs.f("tavho")
    f_d, f_p, f_ll, f_lk = fs.f("gazolaj"), fs.f("benzin"), fs.f("lpg_l"), fs.f("lpg_kg")
    E = {
        "E01": el_kwh / 1000,
        "E02": solar_kwh / 1000,
        "E03": gas_kwh / 1000,
        "E04": heat_kwh / 1000,
        "E05": fuel_l["diesel"] * f_d.kwh / 1000,
        "E06": fuel_l["petrol"] * f_p.kwh / 1000,
        "E07": (lpg_l * f_ll.kwh + lpg_kg * f_lk.kwh) / 1000,
    }
    put("E01", E["E01"], "Σ hálózati villamos energia (kWh) ÷ 1000", el_in)
    put("E02", E["E02"], "Σ napelemes, helyben felhasznált (kWh) ÷ 1000", solar_in)
    put("E03", E["E03"], "Σ földgáz elszámolt energia (kWh) ÷ 1000", gas_in)
    put("E04", E["E04"], "Σ távhő (kWh; GJ × 277,78) ÷ 1000", heat_in)
    put("E05", E["E05"], f"Σ gázolaj (l) × {f_d.kwh} kWh/l ÷ 1000", fuel_in["diesel"], factors=[{"key": "gazolaj", "kwh": str(f_d.kwh)}],
        status="needs_review" if any(r.get("fuel") == "diesel" for r in ocr_low) else "validated")
    put("E06", E["E06"], f"Σ benzin (l) × {f_p.kwh} kWh/l ÷ 1000", fuel_in["petrol"], factors=[{"key": "benzin", "kwh": str(f_p.kwh)}])
    put("E07", E["E07"], f"(LPG l × {f_ll.kwh} + LPG kg × {f_lk.kwh}) ÷ 1000", lpg_in + fuel_in["lpg"])
    e08 = sum(E.values(), D0)
    # Purchased renewable electricity with guarantee of origin (methodology: counts as renewable).
    el_recs = [r for r in records if r.kind == "electricity_invoice" and r.status != "rejected"]
    green_docs = sorted({r.document for r in el_recs if r.get("green_mention")})
    go_in: list[dict] = []
    if "ZOLDARAM" in answers:
        renew_grid = Decimal(str(answers["ZOLDARAM"] or 0))
        go_in = [{"document": "hiánypótló párbeszéd", "source_text": f"ZOLDARAM: {answers['ZOLDARAM']} kWh"}]
    elif green_docs and all(r.get("go_kwh") is not None for r in el_recs if r.get("green_mention")):
        renew_grid = sum((Decimal(str(r.get("go_kwh"))) for r in el_recs if r.get("green_mention")), D0)
        go_in = [_inp(r, r.get("go_kwh"), "kWh") for r in el_recs if r.get("green_mention")]
    else:
        renew_grid = Decimal(str(answers.get("go_renewable_kwh", 0) or 0))
    e09 = E["E02"] + renew_grid / 1000
    put("E08", e08, "E01 + E02 + E03 + E04 + E05 + E06 + E07")
    put("E09", e09, "E02 + származási garanciával igazolt megújuló villamos energia", solar_in + go_in,
        status="needs_review" if green_docs and not go_in else "validated")
    put("E10", e08 - e09, "E08 − E09")
    put("E11", (e09 / e08 * 100) if e08 else D0, "E09 ÷ E08 × 100")

    # ---- GHG
    g1 = (gas_kwh * f_gas.kgco2e + fuel_l["diesel"] * f_d.kgco2e + fuel_l["petrol"] * f_p.kgco2e
          + lpg_l * f_ll.kgco2e + lpg_kg * f_lk.kgco2e) / 1000
    g2 = (el_kwh * f_el.kgco2e + heat_kwh * f_heat.kgco2e) / 1000
    fac = lambda f: {"key": f.key, "kgco2e": str(f.kgco2e), "unit": f.unit, "dataset": fs.code, "official": fs.official}  # noqa: E731
    put("G01", g1, f"(földgáz kWh × {f_gas.kgco2e} + gázolaj l × {f_d.kgco2e} + benzin l × {f_p.kgco2e} + LPG l × {f_ll.kgco2e} + LPG kg × {f_lk.kgco2e}) ÷ 1000",
        [{"field": k} for k in ("E03", "E05", "E06", "E07")], factors=[fac(f) for f in (f_gas, f_d, f_p, f_ll, f_lk)])
    put("G02", g2, f"(hálózati villamos kWh × {f_el.kgco2e} + távhő kWh × {f_heat.kgco2e}) ÷ 1000 (helyalapú)",
        [{"field": k} for k in ("E01", "E04")], factors=[fac(f) for f in (f_el, f_heat)])
    put("G03", g1 + g2, "G01 + G02")
    rev = profile.get("netto_arbevetel_mft")
    if rev:
        rev_d = Decimal(str(rev))
        put("G04", (g1 + g2) / rev_d, f"G03 ÷ nettó árbevétel ({rev_d} millió Ft)", [{"document": "00_cegadatok.json", "source_text": f"netto_arbevetel_mft: {rev}"}])
    else:
        put("G04", D0, "G03 ÷ nettó árbevétel – HIÁNYZIK", origin="missing", status="missing")

    # ---- site
    sites = profile.get("telephelyek") or []
    missing_site: list[str] = []
    t01 = answers.get("T01", sum(int(s.get("osszterulet_m2") or 0) for s in sites) if sites else None)
    t02 = answers.get("T02", sum(int(s.get("burkolt_beepitett_terulet_m2") or 0) for s in sites) if sites else None)
    for fid, v, label in (("T01", t01, "osszterulet_m2"), ("T02", t02, "burkolt_beepitett_terulet_m2")):
        if v is None:
            put(fid, 0, "HIÁNYZIK – kérdés a felhasználónak", origin="missing", status="missing")
            missing_site.append(fid)
        else:
            put(fid, int(v), f"telephelyek {label} összege", [{"document": "00_cegadatok.json", "source_text": f"{label}"}],
                origin="manual" if fid in answers else "calculated")

    # ---- water
    put("V01", water_m3, "Σ vízfogyasztás (m³) a víziközmű-számlák szerint", water_in)

    # ---- waste
    waste = [r for r in records if r.kind == "waste" and r.get("quantity") is not None]
    tot = haz = rec = r1 = disp = D0
    w_in = []
    units = {(r.get("unit") or "").lower() for r in waste}
    for r in waste:
        u = (r.get("unit") or "").lower()
        t = r.get("quantity") / 1000 if u == "kg" else r.get("quantity")
        tot += t
        code = r.get("code") or ""
        if code.endswith("*"):
            haz += t
        tc = r.get("treatment") or ""
        if tc == "R1":
            r1 += t
        elif tc.startswith("R") and tc[1:].isdigit() and 2 <= int(tc[1:]) <= 11:
            rec += t
        elif tc.startswith("D"):
            disp += t
        w_in.append(_inp(r, t, "t", f"{r.get('quantity')} {u} {code} {tc}"))
    if "t" in units and "kg" in units:
        F.append(Finding("MERTEKEGYSEG_TONNA", "A hulladékátadási igazolásokon vegyesen kg és tonna szerepel; tonnára egységesítve.", []))
    put("H01", tot, "Σ átadott hulladék (t; kg ÷ 1000)", w_in)
    put("H02", haz, "Σ csillaggal (*) jelölt hulladékkód (t)")
    put("H03", tot - haz, "H01 − H02")
    put("H04", rec, "Σ R2–R11 kezelési kód (t)")
    put("H05", r1, "Σ R1 kezelési kód (t)")
    put("H06", disp, "Σ D kezelési kód (t)")
    put("H07", rec / tot * 100 if tot else D0, "H04 ÷ H01 × 100")

    # ---- workforce
    emps = [r for r in records if r.kind == "employee"]
    emp_in = lambda xs: [_inp(r, Decimal(1), "fő") for r in xs]  # noqa: E731

    def employed(r: Record, day: date) -> bool:
        return (r.get("entry") is None or r.get("entry") <= day) and (r.get("exit") is None or r.get("exit") >= day)

    ye = [r for r in emps if employed(r, YEAR_END)]
    ys = [r for r in emps if employed(r, YEAR_START)]
    male = [r for r in ye if r.get("gender").startswith("f")]
    female = [r for r in ye if r.get("gender").startswith("n")]
    leavers = [r for r in emps if r.get("exit") and YEAR_START <= r.get("exit") <= YEAR_END]
    put("M01", len(ye), "munkaviszonyban 2025.12.31-én", emp_in(ye))
    put("M02", len(male), "ebből férfi")
    put("M03", len(female), "ebből nő")
    put("M04", Decimal(len(female)) / len(ye) * 100 if ye else D0, "M03 ÷ M01 × 100")
    put("M05", sum(1 for r in ye if "határozatlan" in r.get("contract")), "határozatlan idejű szerződés")
    put("M06", sum(1 for r in ye if "határozott" in r.get("contract") and "határozatlan" not in r.get("contract")), "határozott idejű szerződés")
    put("M07", sum(1 for r in ye if (r.get("weekly_hours") or 0) >= 40), "heti 40 óra (teljes munkaidő)")
    put("M08", sum(1 for r in ye if (r.get("weekly_hours") or 0) < 40), "heti 40 óránál kevesebb (részmunkaidő)")
    put("M09", len(leavers), "2025-ben kilépők", emp_in(leavers))
    avg = (Decimal(len(ys)) + Decimal(len(ye))) / 2
    put("M10", Decimal(len(leavers)) / avg * 100 if avg else D0, f"M09 ÷ ((nyitó {len(ys)} + záró {len(ye)}) ÷ 2) × 100")

    # ---- safety
    acc = [r for r in records if r.kind == "accident"]
    real = [r for r in acc if (r.get("lost_days") or 0) >= 1 and "csak elsősegély" not in r.get("description", "").lower()]
    hours = sum((r.get("hours") for r in records if r.kind == "hours_month"), D0)
    put("S01", len(real), "nyilvántartott, ≥ 1 nap munkaképtelenséggel járó baleset", [_inp(r, Decimal(1), "db") for r in real])
    put("S02", sum(1 for r in acc if r.get("fatal")), "halálos baleset")
    put("S03", int(hours), "Σ havi ledolgozott órák", [_inp(r, r.get("hours"), "óra") for r in records if r.kind == "hours_month"])
    put("S04", Decimal(len(real)) / hours * 1_000_000 if hours else D0, "S01 ÷ S03 × 1 000 000")

    # ---- pay & training
    below = [r for r in ye if r.get("base_salary") is not None and r.get("weekly_hours") and r.get("base_salary") < MIN_WAGE * r.get("weekly_hours") / 40]
    if below:
        F.append(Finding("MINIMALBER_ALATT", f"{len(below)} munkavállaló alapbére a minimálbér (arányosított) alatt: {', '.join(r.get('id') for r in below)}.", []))
    put("J01", not below and bool(ye), "minden év végi munkavállaló: alapbér ≥ 290 800 × (heti óra ÷ 40)", [_inp(r, r.get("base_salary"), "Ft") for r in below])

    def hourly(r: Record) -> Decimal:
        return r.get("base_salary") / (r.get("weekly_hours") * 52 / 12)

    hm = [hourly(r) for r in male if r.get("weekly_hours")]
    hf = [hourly(r) for r in female if r.get("weekly_hours")]
    if hm and hf:
        mm, mf = sum(hm, D0) / len(hm), sum(hf, D0) / len(hf)
        put("J02", (mm - mf) / mm * 100, "(férfi átlagos órabér − női átlagos órabér) ÷ férfi átlagos órabér × 100; órabér = alapbér ÷ (heti óra × 52 ÷ 12)")
    else:
        put("J02", D0, "nem számítható (nincs mindkét nem)", status="needs_review")
    put("J03", Decimal(sum(1 for r in ye if r.get("collective"))) / len(ye) * 100 if ye else D0, "kollektív szerződés hatálya alá tartozók ÷ M01 × 100")
    avg_t = lambda xs: sum((r.get("training_hours") for r in xs), D0) / len(xs) if xs else D0  # noqa: E731
    put("J04", avg_t(male), "férfiak átlagos képzési órája")
    put("J05", avg_t(female), "nők átlagos képzési órája")
    put("J06", avg_t(ye), "év végi állomány átlagos képzési órája")

    # ---- manual answers (missing-data dialogue)
    questions: list[str] = list(missing_site)
    if green_docs and not go_in:
        questions.append("ZOLDARAM")
    for fid in ("T03", "C01", "C02", "P01", "P02", "P03", "P04", "P05", "P06"):
        if fid in answers:
            v = answers[fid]
            put(fid, v, "a cégvezető válasza (kézi adat)", [{"document": "hiánypótló párbeszéd", "source_text": f"{fid}: {v}"}], origin="manual")
        else:
            questions.append(fid)
            put(fid, False if fid.startswith(("P", "T")) else 0, "HIÁNYZIK – kérdés a felhasználónak", origin="missing", status="missing")
    return EngineOutput(R, _dedupe(F), questions)


def _dedupe(fs: list[Finding]) -> list[Finding]:
    seen, out = set(), []
    for f in fs:
        k = (f.code, f.message)
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out

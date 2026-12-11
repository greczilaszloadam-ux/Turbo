# ESG Calculation Methodology (implementation spec)

Status: draft v0.1 · 2026-12-11

**Governing source:** `tamogato_anyagok/modszertan.md` (MKIK hackathon, "1. feladat"), hereafter **MOD**. Factors: `emisszios_tenyezok_verseny_konvencio.json`, hereafter **EF** (dataset code `verseny_konvencio_2026`, `is_official=false`). Both files are vendored into `backend/app/calc/data/` and pinned by SHA-256. Nothing below adds rules beyond MOD; where MOD is silent this is marked **[GAP]** and listed in OPEN_QUESTIONS.md.

## 0. General rules (MOD §Általános)
- Reporting year 2025-01-01 … 2025-12-31 (inclusive). Quantities outside are excluded.
- Invoice crossing the year boundary: `q_in_year = q × days_in_year_overlap / days_in_billing_period` (inclusive day counts). Flag `IDOSZAK_ATNYULIK`.
- Corrective invoice (helyesbítő): the **corrected** quantity replaces the original; never add both. Flag `HELYESBITO_SZAMLA`.
- Missing monthly invoice: reconstruct from adjacent meter readings (`close(prev)` … `open(next)`); otherwise flag and ask. Flag `HIANYZO_SZAMLA`.
- No intermediate rounding. `Decimal` with context precision 28. Rounding only at export, half-up, to the field's `tizedes`.
- Document values used as printed (e.g. "6 703 kWh" → `Decimal("6703")`; Hungarian decimal comma handled).

## 1. Energy (B3) – E01…E11, all in MWh (= kWh / 1000)

| Field | Formula | Inputs |
|---|---|---|
| E01 | Σ grid electricity kWh in year / 1000 | electricity invoices "Elszámolt fogyasztás" (+ reconstructed months) |
| E02 | Σ solar **self-consumed** kWh / 1000 | solar production sheet column "Helyben felhasznált"; fed-in excluded |
| E03 | Σ natural gas kWh / 1000. If billed in MJ: kWh = MJ / 3.6 (flag `MERTEKEGYSEG_MJ`). If only m³ + calorific value: kWh = m³ × CV(MJ/m³) / 3.6 | gas invoices |
| E04 | Σ district heat kWh / 1000; GJ → kWh × 277.78 (flag `MERTEKEGYSEG_GJ`) | district heating invoices |
| E05 | Σ diesel litres × 10.0 kWh/l / 1000 | fuel-card statements, product "Gázolaj" |
| E06 | Σ petrol litres × 9.1 kWh/l / 1000 | product "Benzin 95/100" |
| E07 | LPG: litres × 6.9 kWh/l, or kg × 12.8 kWh/kg; cylinders: pieces × 11.5 kg × 12.8 (flag `MERTEKEGYSEG_DARAB_KG`) / 1000 | LPG invoices |
| E08 | E01+E02+E03+E04+E05+E06+E07 | |
| E09 | E02 + grid electricity with guarantee of origin (renewable) | GO evidence **[GAP: document form unknown]** |
| E10 | E08 − E09 | |
| E11 | E09 / E08 × 100 (0 if E08 = 0 **[GAP]**) | |

Non-fuel items on fuel statements (AdBlue, car wash, washer fluid, shop items) are excluded (flag `NEM_UZEMANYAG_TETEL`). Fuel for vehicles sold during the year is still counted for the period they were owned (flag `FLOTTA_VALTOZAS`); MOD Scope 1 covers "own or leased" assets.

## 2. GHG (B3) – G01…G04, tCO2e (= kg / 1000)

| Field | Formula |
|---|---|
| G01 Scope 1 | (gas_kWh × 0.202 + diesel_l × 2.66 + petrol_l × 2.31 + LPG_l × 1.61 + LPG_kg × 2.94) / 1000 |
| G02 Scope 2 location-based | (grid_kWh × 0.23 + district_heat_kWh × 0.18) / 1000 — green-power contracts do NOT reduce it |
| G03 | G01 + G02 |
| G04 | G03 / net revenue (million HUF) — revenue from company profile (`netto_arbevetel_mft`) |

Solar self-consumption has factor 0 and no scope.

Cross-check with reference 01: E05 = 96.0685 MWh ⇒ 9 606.85 l diesel; G01 contribution 9 606.85 × 2.66 / 1000 = 25.554 t. Full reconciliation is an automated test (AC-1), not a manual claim.

## 3. Site (B5)
T01, T02 from company profile / owner answer (integer m²). T03 = owner answer (protected area within 1 km) – manual question.

## 4. Water (B6)
V01 = Σ water consumption m³ from water/sewage invoices in year (quarterly invoices; pro-rata if crossing year). Integer output.

## 5. Waste (B7) – tonnes
- Convert each transfer: kg / 1000; already `t` kept (flag `MERTEKEGYSEG_TONNA` when mixed units appear).
- H01 = Σ all; H02 = Σ where waste code ends with `*`; H03 = H01 − H02.
- H04 = Σ treatment code R2…R11; H05 = Σ R1; H06 = Σ D-codes. **[GAP: R12/R13 not mentioned in MOD]**
- H07 = H04 / H01 × 100.

## 6. Workforce (B8)
Source: payroll sheet (one row per employee, entry/exit dates, gender, contract, weekly hours, base salary, training hours, collective agreement).
- Employed on day D ⇔ entry ≤ D and (exit is empty or exit ≥ D) **[GAP: is exit date itself counted as employed? verify against references]**.
- M01 = employed on 2025-12-31; M02/M03 by gender; M04 = M03/M01×100.
- M05/M06 by contract type (határozatlan/határozott); M07 = weekly hours = 40 **[GAP: full-time threshold]**, M08 = others.
- M09 = exits with exit date in 2025.
- M10 = M09 / ((headcount 2025-01-01 + headcount 2025-12-31)/2) × 100.

## 7. Health & safety (B9)
- S01 = accidents with ≥ 1 day incapacity ("Csak elsősegély" rows excluded); S02 = rows with Halálos = igen.
- S03 = Σ monthly worked hours (sheet "Ledolgozott órák").
- S04 = S01 / S03 × 1 000 000.

## 8. Pay & training (B10)
- J01 = for every year-end employee: base ≥ 290 800 × (weekly hours / 40). Else false + flag `MINIMALBER_ALATT`.
- Hourly wage = monthly base / (weekly hours × 52 / 12). J02 = (mean_hourly_male − mean_hourly_female) / mean_hourly_male × 100 (year-end staff).
- J03 = year-end employees covered by collective agreement / M01 × 100.
- J04/J05/J06 = mean training hours of year-end staff (male / female / all).

## 9. Governance (B11, B2)
C01, C02, P01–P06: manual answers via missing-data dialogue (no document source in the samples).

## 10. Outlier rule (KIUGRO_ERTEK) **[GAP: MOD gives no threshold]**
Proposal: for monthly series of the same meter, flag a month if `|x − median| > 3 × MAD` or `x > 2 × median`. Flags never change values; they require review.

## 11. Versioning
`methodology_versions.code = "MKIK-2026-modszertan-1"`, sha256 of MOD; `emission_factor_datasets.code = "verseny_konvencio_2026"`, sha256 of EF; engine version = git commit. All three are stored on every calculation run and printed in the PDF annex.

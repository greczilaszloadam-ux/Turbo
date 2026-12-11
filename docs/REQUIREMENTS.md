# Requirements Specification – ESG Intelligence Platform (MVP)

Status: draft v0.1 · 2026-12-11 · Phase 1 output

## 1. Sources analysed

| # | Source | Version / date | Role |
|---|---|---|---|
| S1 | Product brief (project thread, 2026-12-11) | — | Product scope, governance rules |
| S2 | HackX participant page `https://hackx.hu/resztvevok.php` | read 2026-12-11 18:30 CET | Task, scoring, rules, deadline |
| S3 | `MKIK_ESG_versenyzoi_csomag.zip` (5.9 MB, released 2026-12-11 18:23) | — | Competitor package |
| S3.1 | `tamogato_anyagok/modszertan.md` | "1. feladat" | **Governing calculation rules** |
| S3.2 | `tamogato_anyagok/emisszios_tenyezok_verseny_konvencio.json` | competition convention | Emission factors + energy contents (NOT official) |
| S3.3 | `tamogato_anyagok/vsme_alapmodul_adatpontok_egyszerusitett.json` | simplified, unofficial | VSME B1–B11 datapoints |
| S3.4 | `tamogato_anyagok/esg_kerdoiv_verseny_valtozat.json` | simplified, unofficial | Supplier questionnaire K01–K22 |
| S3.5 | `kimeneti_formatum/{FORMATUM.md,mezok.json,ellenorzo.py,sablon.*}` | MKIK-ESG-2026 | **Machine-readable output spec + validator** |
| S3.6 | `mintacegek/01..03` | tárgyév 2025 | Sample company documents |
| S3.7 | `fejlesztesi_referencia/01..03_referencia.json` | — | Ground-truth outputs for 3 sample companies |
| S4 | Commission Recommendation (EU) 2025/1710 (VSME) | OJ 2025 | Authoritative VSME text (https://eur-lex.europa.eu/eli/reco/2025/1710/oj/eng) |
| S5 | 2023. évi CVIII. törvény (Hungarian ESG Act) | consolidated state on njt.hu / jogtar | Legal context only |
| S6 | `esg.pdf` – MKIK "ESG gyorstalpaló" primer | state 2026-12-10 | Regulatory summary by the organisers (not legal advice) |

There was no pre-existing repository, no `modszertan.md` outside the package, and no other project files.

## 2. Regulatory context (what is and is not a legal obligation)

- **VSME (S4)** is a *voluntary* standard (EU Commission Recommendation, not binding). The Basic Module covers disclosures B1–B11. Our report follows the Basic Module structure as summarised in S3.3; the authoritative text is S4.
- **Hungarian ESG Act (S5)** places obligations on in-scope (large) companies, including supplier due diligence. An SME supplier is **not** obliged by the Act to produce a VSME report; it typically receives a questionnaire from its customer. The Act has been amended several times (2024, 2025); exact in-scope thresholds and dates are **not** encoded in the product (see OPEN_QUESTIONS Q-REG-1).
- Per the MKIK ESG primer (`esg.pdf`, state 2026-12-10, S6; informational, not legal advice — to be verified against njt.hu before any customer-facing claim):
  - the 2025-06-17 amendment narrowed the obligated circle and introduced an **SME moratorium until 2027-06-30**: no ESG data may be demanded from micro and small enterprises, and medium enterprises may not commit to it until that date;
  - supplier questionnaire content is set by **13/2024. (VIII. 15.) SZTFH rendelet** (amended Dec 2025); the HackX K01–K22 is only a model of it;
  - on the EU side, CSRD was narrowed by Omnibus I ((EU) 2026/470) with a "value-chain cap" tied to the voluntary standard, and a new voluntary standard **VS** (delegated regulation, OJ 2026-09-21) builds on VSME with fewer datapoints, applicable for financial years from 2027-01-01.
  - Product implication: position the tool as **voluntary** reporting for customers/banks/foreign partners; never imply an SME is legally obliged; keep the report structure swappable (VSME 2025/1710 now, VS later).
- The supplier questionnaire in S3.4 is a **model** of the Act-based questionnaire, explicitly not the official one → must be a configurable template.
- Emission factors in S3.2 are **competition conventions, not official national factors** → must be loaded as a versioned dataset labelled as such, and replaceable.
- The product must never state that a report is legally compliant, certified or assured.

## 3. Personas

| Persona | Need |
|---|---|
| SME owner / office manager (primary) | Upload documents, answer simple Hungarian questions, get report + questionnaire. No ESG expertise. |
| Accountant / ESG consultant (secondary, post-MVP multi-client) | Review, correct and approve on behalf of the SME. |
| Customer / bank (recipient) | Receives PDF and questionnaire; may spot-check sources. |
| Jury (HackX) | Uploads hidden company 04 docs, checks traceability of one value end-to-end. |

## 4. Functional requirements

Priority: **M** = MVP must, **S** = should (MVP if time), **L** = later.

### A. User & organisation
| ID | Requirement | Pri |
|---|---|---|
| FR-A1 | Email+password login; session cookie; password hashing (argon2/bcrypt). | M |
| FR-A2 | Organisation (tenant) with company profile: name, tax no., legal form, TEÁOR/NACE, country, net revenue (MFt), balance sheet total, sites (address, total m², built/sealed m²). | M |
| FR-A3 | Reporting period (default 2025-01-01 – 2025-12-31). One open period per org in MVP. | M |
| FR-A4 | Roles: `owner`, `editor`, `reviewer`(approve), `viewer`. | M (owner/editor/reviewer) |
| FR-A5 | Import company profile from `00_cegadatok.json`. | M |
| FR-A6 | Registration self-service, invitations, multiple orgs per user. | L |

### B. Document management
| ID | Requirement | Pri |
|---|---|---|
| FR-B1 | Multi-file and drag-and-drop upload; also ZIP of a folder tree (keeps relative path for `forrasok`). | M |
| FR-B2 | Accepted: PDF, JPG, JPEG, PNG, XLS, XLSX (+ JSON for company profile). Validate by magic bytes, size ≤ 20 MB/file. | M |
| FR-B3 | Store original bytes separately (object storage / volume), SHA-256 hash; duplicate detection by hash and by (issuer, invoice no.). | M |
| FR-B4 | Classification: electricity, natural gas, district heating, water, fuel card statement, LPG cylinder, solar production, fleet list, payroll/headcount, accident log, waste transfer, company profile, other. Rule-based first (path + keywords), LLM fallback. | M |
| FR-B5 | OCR for images and image-only PDFs (Tesseract `hun`). Flag `SZKENNELT_DOKUMENTUM`. | M |
| FR-B6 | Status: `uploaded → classified → extracted → needs_review → validated`. | M |
| FR-B7 | Preview (PDF page / image) next to extracted values. | S |
| FR-B8 | Bounding boxes for extracted values. | L (page + source text line in MVP) |

### C. Extraction
| ID | Requirement | Pri |
|---|---|---|
| FR-C1 | Extract per invoice: issuer, invoice no., issue date, billing period start/end, quantity + unit, meter readings (open/close), correction reference (helyesbítő → original invoice no., corrected quantity), net/gross amount. | M |
| FR-C2 | Fuel statements: per transaction date, plate, product, quantity, unit; mark non-fuel items (AdBlue, car wash, washer fluid, shop items). | M |
| FR-C3 | Excel: payroll (employee rows), worked hours per month, accident log, waste transfers, fleet list, solar production. | M |
| FR-C4 | Every extracted value: document id, page, source text snippet, extractor (`rule:<name>` / `ocr+rule` / `llm:<model>`), confidence 0–1, timestamp. | M |
| FR-C5 | Extracted values never flow directly into calculations; they enter as `extracted`, must pass validation. | M |
| FR-C6 | Never infer missing values; absent → `missing` + question (Module F). | M |

### D. Deterministic calculation engine
| ID | Requirement | Pri |
|---|---|---|
| FR-D1 | Pure Python, `Decimal`, no network, no LLM. Inputs: validated records + factor dataset version + methodology version + period. | M |
| FR-D2 | Implements every rule in `modszertan.md` (see ESG_METHODOLOGY.md), producing all 54 MKIK fields. | M |
| FR-D3 | No intermediate rounding; rounding only at export (half-up). | M |
| FR-D4 | Pro-rata split of invoices crossing the reporting period by days. | M |
| FR-D5 | Corrective invoice replaces original (never summed). | M |
| FR-D6 | Missing month: reconstruct from neighbouring meter readings; otherwise flag and ask. | M |
| FR-D7 | Outlier detection on monthly series (KIUGRO_ERTEK). | M |
| FR-D8 | Each result stores inputs, units, factor + source, formula, method version, timestamp, result, validation status. | M |
| FR-D9 | Reproducibility: re-running on the same snapshot yields bit-identical results (tested). | M |

### E. Traceability
| ID | Requirement | Pri |
|---|---|---|
| FR-E1 | For every indicator: the 13 attributes listed in the brief (see DATA_TRACEABILITY.md). | M |
| FR-E2 | Click on indicator → calculation tree down to document + page + snippet. | M |
| FR-E3 | `forrasok` text per field in export. | M |

### F. Missing-data dialogue
| ID | Requirement | Pri |
|---|---|---|
| FR-F1 | Question catalogue keyed to indicators; only ask when required input is missing and applicable. | M |
| FR-F2 | Hungarian, simple wording, typed answers (yes/no, number+unit, text). | M |
| FR-F3 | Answers saved as structured data with `source=manual`, user, timestamp; editable; history kept. | M |
| FR-F4 | Never ask twice for an answered question; never ask what documents already provide. | M |
| FR-F5 | Questions about detected anomalies (e.g. "Miért hiányzik a májusi villanyszámla?", "Mi történt az MNT-399 járművel?"). | S |
| FR-F6 | The tool must NOT read `tulajdonosi_valaszok.md` directly (package rule); answers are typed by the user. | M |

### G. Validation & approval
| ID | Requirement | Pri |
|---|---|---|
| FR-G1 | Checks: missing values, outliers, duplicates, conflicting values, invalid units, out-of-period, suspicious factors, missing source. | M |
| FR-G2 | Indicator status: `not_processed, extracted, needs_review, missing, validated, approved`. | M |
| FR-G3 | Manual correction with mandatory reason; audit log of before/after. | M |
| FR-G4 | Approval by `reviewer`/`owner` only; LLM can never approve. | M |
| FR-G5 | Anomaly list mapped to the 12 MKIK codes + free-text explanation. | M |

### H. VSME report (PDF)
| ID | Requirement | Pri |
|---|---|---|
| FR-H1 | Hungarian PDF, sections B1–B11, period, company data. | M |
| FR-H2 | Each datapoint marked: reported / not available / not applicable; manual / calculated / estimated. | M |
| FR-H3 | Methodology annex: method version, factor dataset + "verseny-konvenció, nem hivatalos" disclaimer, formulas. | M |
| FR-H4 | Source annex: indicator → documents. | M |
| FR-H5 | Disclaimers: AI used; not expert advice; not certified / assured. | M |

### I. Supplier questionnaire
| ID | Requirement | Pri |
|---|---|---|
| FR-I1 | Template-driven (JSON), K01–K22 shipped; mapping K → MKIK field or manual question. | M |
| FR-I2 | Unanswered questions surfaced; manual answers allowed. | M |
| FR-I3 | Export PDF + XLSX (+ JSON). | M (PDF+JSON), S (XLSX) |
| FR-I4 | Upload custom template. | S |

### J. Export
| ID | Requirement | Pri |
|---|---|---|
| FR-J1 | MKIK-ESG-2026 JSON exactly per `mezok.json`; CSV alternative. | M |
| FR-J2 | Self-validation with the official `ellenorzo.py` rules before download. | M |
| FR-J3 | Export blocked or watermarked if any field is not `approved` (configurable for demo). | M |

## 5. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-1 | One-command start: `docker compose up` (HackX rule). Clean-machine install via README. |
| NFR-2 | LLM provider configurable via env (`LLM_PROVIDER=none|ollama|openai_compatible|anthropic`); local open model pluggable (HackX rule). Default: `none` (rule-based only) or local Ollama. |
| NFR-3 | UI shows when data leaves the machine (banner per provider: "helyi" / "EU" / "harmadik fél"). Documents are never sent to an external provider without an org-level policy switch + per-upload notice. |
| NFR-4 | Tenant isolation enforced in every query (org_id scoping + Postgres RLS). |
| NFR-5 | TLS in transit (reverse proxy); at rest: encrypted volume / object storage SSE; secrets via env only. |
| NFR-6 | Audit log append-only. |
| NFR-7 | Hungarian UI and outputs; English code/docs. |
| NFR-8 | Licence: MIT (HackX allows EUPL-1.2 / Apache-2.0 / MIT). |
| NFR-9 | Processing of a 100-document company < 2 min without LLM. |
| NFR-10 | GDPR: payroll data is personal data (pseudonymised IDs in samples); retention policy, delete-org function. |

## 6. Acceptance criteria (MVP)

1. **AC-1 Accuracy:** for sample companies 01, 02, 03, the generated MKIK JSON passes `ellenorzo.py <out> <reference>` with **54/54 fields matching** (automated test in CI).
2. **AC-2 Anomalies:** generated `anomaliak` equals the reference list for 01–03.
3. **AC-3 Format:** output passes `ellenorzo.py` format validation with zero errors; numbers are JSON numbers.
4. **AC-4 Traceability:** for any E/G field, the UI shows the formula, factor (with dataset version), and every contributing document with page and source snippet in ≤ 3 clicks.
5. **AC-5 Determinism:** running the calculation twice on the same snapshot yields identical results; no LLM call happens inside the calculation module (enforced by test with network disabled).
6. **AC-6 Questions:** for each sample company, the tool asks exactly the questions whose answers are needed and not derivable from documents (P01–P06, T03, C01–C02, plus anomaly clarifications); re-running does not re-ask.
7. **AC-7 Approval:** export of the MKIK file requires all fields `validated` or `approved`; status changes are in the audit log with user and timestamp.
8. **AC-8 Isolation:** a user of org A gets 404 for any document/indicator id of org B (automated test).
9. **AC-9 Reports:** PDF VSME report and questionnaire are generated in Hungarian and contain the AI/not-advice/not-assured disclaimers.
10. **AC-10 Ops:** `docker compose up` on a clean machine starts the app; README steps verified.

## 7. HackX competition constraints (S2)

**Scoring (100):** accuracy 30 (exact per-field match on hidden company 04, E/G ×3) · traceability 15 (jury traces one value to its document; anomaly quality) · usability for an SME owner 20 · privacy/local running 10 (local or EU model; shows when data goes to a third party) · code quality, docs, install from README, tests 15 · bonus features & chamber usefulness 10.

**Rules that become requirements:**
- One-command start (Docker Compose); LLM swappable by config, local open model pluggable (NFR-1/2).
- UI and outputs in Hungarian; tool states it uses AI and that output is not expert advice (FR-H5, global banner).
- Only the fictional data may be used.
- Company 04 output must be produced by the tool itself; **no manual post-correction** → the pipeline must run end-to-end on unseen documents within minutes. Answers to the dialogue are allowed (they are user input), editing results by hand is not.
- Open licence (EUPL-1.2 / Apache-2.0 / MIT); copyright to MKIK.
- Submission: upload final MKIK file on the team portal (last valid upload counts) **and** email full source + generated reports of company 04 to the organisers by **22:00**, via a file share live ≥ 5 days. Missing either ⇒ disqualification.
- Self-check: the official `ellenorzo.py` against `fejlesztesi_referencia` uses the same rule as the portal → part of CI (AC-1).

**Intentional pitfalls to detect** (each → anomaly code): missing invoice (HIANYZO_SZAMLA), corrective invoice (HELYESBITO_SZAMLA), scanned statement (SZKENNELT_DOKUMENTUM), vehicle sold mid-year (FLOTTA_VALTOZAS), differing units (MERTEKEGYSEG_MJ / _GJ / _TONNA / _DARAB_KG), plus IDOSZAK_ATNYULIK, KIUGRO_ERTEK, NEM_UZEMANYAG_TETEL, MINIMALBER_ALATT. Observed in samples: 01 → HELYESBITO, HIANYZO; 02 → KIUGRO, DARAB_KG, TONNA, NEM_UZEMANYAG; 03 → FLOTTA, IDOSZAK, NEM_UZEMANYAG, SZKENNELT. Company 04 (printing house) may contain the ones not yet seen (MJ gas, GJ district heat, MINIMALBER_ALATT) → synthetic fixtures needed.

**Bonus features (optional, post-MVP unless trivial):**
| Bonus | Decision |
|---|---|
| Configurable questionnaire templates | **MVP** (already required by FR-I1; cheap) |
| Development suggestions & related grants (fejlesztési javaslatok, támogatások) | S – rule-based suggestions from the indicator profile (e.g. high gas share → heat pump); grant list only from a curated, dated source, no invented programmes |
| Year-over-year comparison, targets | L (data model already period-based) |
| Consultant view for several clients | L (multi-tenant model supports it) |
| NAV Online Számla import (test data) | L |
| EFRAG VSME digital template / XBRL | L |

## 8. Out of scope for MVP
Subscriptions, quotas, white-label, supplier portal, benchmarking, NAV Online Számla import, XBRL, year-over-year comparison, multi-org consultant view, SSO.

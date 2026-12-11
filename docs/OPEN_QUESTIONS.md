# Open Questions & Ambiguities

Status: 2026-12-11. Owner: who must answer. Each item says what we do until answered (no invented rules).

## Decisions for the product owner (László)

| ID | Question | Default until answered |
|---|---|---|
| Q-DEC-1 | **Do we target the HackX deadline today 22:00 (Track A) or only the production roadmap (Track B)?** Track A needs coding to start now, which conflicts with "no full coding before presenting the analysis". | Wait for decision; analysis delivered first as asked. |
| Q-DEC-2 | Repository: create a new private repo `esg-vsme-platform` under `greczilaszloadam-ux`? (No existing repo fits.) HackX requires sending the full source; public link or archive? | Create new private repo when coding starts. |
| Q-DEC-3 | Licence: MIT, Apache-2.0 or EUPL-1.2 (all accepted by HackX; copyright goes to MKIK per rules). | MIT. |
| Q-DEC-4 | LLM provider & document policy: none / local Ollama / EU-hosted (e.g. Mistral) / Anthropic Claude. Can fictional HackX docs be sent to an external API? Real customer docs? | `none` + local Ollama option; external disabled by default; fictional data only. |
| Q-DEC-5 | Frontend: Next.js (brief) vs server-rendered (faster for Track A). | Next.js for Track B; server-rendered for Track A if chosen. |
| Q-DEC-6 | ~~Who uploads and emails the organisers?~~ **Answered 18:38: László does the upload/submission.** | Tool produces the files. |

## Methodology gaps (ask organisers / verify against references)

| ID | Gap in modszertan.md | Interim approach |
|---|---|---|
| Q-MET-1 | Outlier threshold for KIUGRO_ERTEK not defined. | Median/MAD rule; flag only, never change value. Calibrate on sample 02. |
| Q-MET-2 | Employed-on-date: is the exit date itself counted (31 Dec exit)? | Derive from references 01–03; document result. |
| Q-MET-3 | Full-time definition (40 h?) for M07/M08. | weekly hours ≥ 40 ⇒ full-time; verify on references. |
| Q-MET-4 | Waste codes R12/R13 (storage/pre-treatment) classification. | Not in R2–R11 nor R1 ⇒ counted only in H01; finding raised. |
| Q-MET-5 | Guarantee-of-origin evidence format for renewable grid electricity (E09). | Only if invoice explicitly states GO; otherwise ask user. |
| Q-MET-6 | Missing month with no meter readings on neighbours: leave missing? | Missing + question; no estimate. |
| Q-MET-7 | Fuel bought for a vehicle after it was sold / private use. | Count per statement; flag FLOTTA_VALTOZAS for review. |
| Q-MET-8 | E11/H07/M04 when denominator is 0. | Output 0 with a finding (MKIK requires a number). |
| Q-MET-9 | Pro-rata day counting inclusive/exclusive. | Inclusive both ends; verify on sample 03 (IDOSZAK_ATNYULIK). |
| Q-MET-10 | Gas invoices state both m³ and kWh – which wins? | MOD: billed kWh wins; m³×CV only if no kWh. |

## Regulatory (to verify with authoritative text before customer-facing claims)

| ID | Question |
|---|---|
| Q-REG-1 | Current consolidated ESG Act thresholds and the SME moratorium (until 2027-06-30 per primer) – verify on njt.hu before stating in the UI. |
| Q-REG-2 | Official SZTFH supplier questionnaire (13/2024. (VIII. 15.) SZTFH rendelet, Dec 2025 amendment): obtain the official question list to ship as a template. |
| Q-REG-3 | VSME (2025/1710) vs new VS delegated regulation (OJ 2026-09-21): which structure should the commercial product default to from 2027? |
| Q-REG-4 | Official Hungarian emission factors for production use (e.g. grid electricity factor source and year); competition factors must not be used commercially. |
| Q-REG-5 | Is fluctuation (M10) required below 50 employees, and pay gap below 150? (VSME says conditional; MKIK format requires all fields anyway.) |

## Data & security

| ID | Question |
|---|---|
| Q-SEC-1 | Retention period for uploaded accounting documents (Hungarian accounting law retention vs GDPR minimisation) – customer setting? |
| Q-SEC-2 | Hosting region (EU) and provider for SaaS. |
| Q-SEC-3 | Payroll data: keep row-level employee data, or aggregate and discard after calculation? |
| Q-SEC-4 | May the fictional sample data be committed to a public repo as test fixtures? |

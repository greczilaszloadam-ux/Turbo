# Development Roadmap

Status: draft v0.1 · 2026-12-11

Two tracks exist because the HackX submission deadline is **today, 2026-12-11 22:00** (hidden company 04 released 21:50, 10 minutes to upload, no manual post-correction allowed). The person decides which track to follow (OPEN_QUESTIONS Q-DEC-1).

## Track A – HackX submission tonight (≈3 h of build time)

Goal: a working, honest MVP that scores on accuracy (30), traceability (15), usability (20), privacy (10), code quality (15). Ordered by points per hour.

| Step | Deliverable | Time | Gate |
|---|---|---|---|
| A1 | Repo, MIT licence, docker-compose (api + db), README | 15 min | `docker compose up` works |
| A2 | Deterministic engine + parsers for all sample document types, CLI `esg run <folder> --ceg 0X` → MKIK JSON | 90 min | 01–03 pass `ellenorzo.py` vs reference (54/54 target) |
| A3 | Anomaly detection (12 codes) | 20 min | reference `anomaliak` match |
| A4 | Minimal Hungarian web UI: upload ZIP, question form (P01–P06, T01–T03, C01–C02), indicator table with trace drill-down, approve, download JSON/PDF | 45 min | manual click-through |
| A5 | PDF VSME report + questionnaire (Jinja2 → WeasyPrint) with disclaimers | 20 min | PDF opens |
| A6 | 21:50 run on company 04, upload, email repo + reports to organisers | 10 min | before 22:00 |

Track A simplifications (documented, not hidden): single-tenant demo user, local file storage, no LLM by default (rule-based + Tesseract OCR), server-rendered UI instead of Next.js.

## Track B – production product (after the hackathon)

| Sprint (2 wk) | Scope | Exit criteria |
|---|---|---|
| S1 Foundation | Monorepo, CI, Docker, FastAPI skeleton, Alembic, auth, orgs, members, RLS, audit log | TS-SEC tenancy tests green |
| S2 Documents | Upload, storage, hashing, dedupe, classification, preview, job worker | upload 100 docs < 2 min |
| S3 Extraction | Rule parsers all types, OCR, provenance, LLM adapter (none/ollama/openai-compat/anthropic) with policy switch | TS-EXT green on samples |
| S4 Validation + Engine | Findings + 12 anomaly codes, snapshots, deterministic engine, factor/methodology versioning | TS-CALC-REF 54/54 for 01–03 |
| S5 Traceability + Questions | Trace API + UI, question catalogue, answer history | AC-4, AC-6 |
| S6 Approval + Reports | Review UI, approvals, VSME PDF, questionnaire (configurable templates), MKIK export | AC-7, AC-9, TS-EXP |
| S7 Hardening | E2E Playwright, ZAP baseline, backups (pg_dump + storage sync), retention/deletion, logging, docs | AC-10, restore drill |
| Later | Multi-client consultant view, NAV Online Számla import, VSME digital template/XBRL, VS (2026 delegated regulation) structure, year-over-year, subscriptions | — |

## Critical path
Methodology fidelity (engine + parsers matching references) → traceability → UI. UI polish never blocks the engine.

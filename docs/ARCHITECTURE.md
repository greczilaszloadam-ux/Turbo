# System Architecture

Status: draft v0.1 · 2026-12-11

## 1. Principles
1. **Modular monolith.** One backend deployable, internal modules with explicit interfaces. No microservices.
2. **LLM is an untrusted helper.** It may classify and extract; it never calculates, approves or supplies factors. Its output enters the same validation path as OCR/rule output.
3. **Deterministic core.** `calc` module is pure functions over immutable inputs, `Decimal` arithmetic, versioned factor datasets, no I/O.
4. **Provenance by construction.** Every value object carries its `Provenance`; there is no API to create a value without one.
5. **Local-first.** Runs fully offline with `LLM_PROVIDER=none` (rule-based + Tesseract). External providers are opt-in per organisation.

## 2. Context

```
 SME user ──HTTPS──► Web UI (Next.js) ──REST/JSON──► API (FastAPI)
                                                     │
                     ┌───────────────────────────────┼─────────────────────────┐
                     ▼               ▼               ▼              ▼          ▼
                PostgreSQL     Object storage    Worker (jobs)   LLM adapter  PDF renderer
               (structured)   (original files)  OCR/extract     (none|ollama| (WeasyPrint)
                                                                 openai-compat|anthropic)
```

## 3. Containers (docker compose)

| Service | Image / tech | Purpose |
|---|---|---|
| `web` | Next.js 15, React, TypeScript, Tailwind, shadcn/ui | Hungarian UI |
| `api` | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | REST API, business logic |
| `worker` | same image as `api`, runs job loop | OCR, extraction, calculation runs, PDF generation |
| `db` | PostgreSQL 16 | Data + job queue (`SELECT … FOR UPDATE SKIP LOCKED`, no Redis needed) |
| `storage` | local volume (MVP) / S3-compatible (MinIO) later | Original documents, generated reports |
| `ollama` (optional profile) | Ollama | Local open LLM |

Rationale for *no Redis/Celery*: job volume is tiny (≈100 docs/company); a Postgres-backed queue removes one dependency.

## 4. Backend module layout

```
backend/app/
  core/         config (env), db session, security, tenancy, audit
  auth/         users, sessions, roles
  orgs/         organisations, members, company profile, sites, reporting periods
  documents/    upload, storage, hashing, duplicate detection, classification
  extract/      pipelines per document type
     pdf_text.py      PyMuPDF text + positions
     ocr.py           Tesseract (hun) for images / image-only PDFs
     excel.py         openpyxl readers
     parsers/         electricity, gas, district_heat, water, fuel_card, lpg, solar,
                      fleet, payroll, hours, accidents, waste, company_profile
     llm/             provider adapter + JSON-schema-constrained extraction (fallback only)
  validate/     rule checks → findings + anomaly codes, status machine
  calc/         deterministic engine (no imports from extract/llm/db)
     factors.py       versioned factor dataset loader (hash-pinned)
     units.py         unit conversions
     energy.py, ghg.py, water.py, waste.py, workforce.py, safety.py, pay.py
     engine.py        builds all 54 indicators + CalculationResult records
  questions/    missing-data question catalogue + answer store
  questionnaire/ templates (JSON) + mapping + export
  reports/      VSME PDF (Jinja2 HTML → WeasyPrint)
  export/       MKIK-ESG-2026 JSON/CSV + validator (mirrors ellenorzo.py)
  api/          routers (thin), schemas
```

Dependency rule: `calc` and `export` depend only on the standard library + Pydantic models. Enforced by an import-linter test.

## 5. Processing pipeline

```
upload ─► store original (sha256) ─► dedupe ─► classify ─► extract (rule → OCR+rule → LLM fallback)
      ─► ExtractedRecords (status=extracted, confidence, provenance)
      ─► validate (units, period, duplicates, corrections, outliers, gaps) ─► findings/anomalies
      ─► questions for missing inputs ─► user answers (source=manual)
      ─► user review/correct/approve ─► snapshot (immutable set of approved inputs)
      ─► calc engine(snapshot, factor_dataset_v, methodology_v) ─► CalculationResults
      ─► indicator values (status validated) ─► approval ─► exports (PDF, questionnaire, MKIK)
```

A **snapshot** freezes inputs; every calculation run references one snapshot id, so any report can be reproduced later.

## 6. Extraction strategy (why rule-first)
The sample documents are text-layer PDFs from a small number of fictional issuers with stable labels ("Elszámolt fogyasztás", "Elszámolási időszak", "Helyes mennyiség"). Rule-based parsers give exact, explainable values with page+line provenance and no data leaves the machine. OCR handles the scanned JPG statement. The LLM path is a fallback for unknown layouts, constrained to a JSON schema, and its values are always `needs_review`.

## 7. LLM adapter
`LLMProvider` protocol: `classify(text) -> Label`, `extract(text, schema) -> dict`. Implementations: `NoneProvider`, `OllamaProvider` (local), `OpenAICompatibleProvider` (EU-hosted endpoints, e.g. Mistral), `AnthropicProvider`. Each declares `data_location ∈ {local, eu, third_party}` which the UI displays. Org setting `allow_external_llm` defaults to false.

## 8. Security architecture (summary)
- AuthN: session cookie (HttpOnly, Secure, SameSite=Lax), argon2id hashes, login rate limit.
- AuthZ: role checks in service layer; every repository method takes `org_id`; Postgres Row-Level Security as defence in depth (`SET app.org_id` per request).
- Uploads: magic-byte check, size limit, filename sanitisation, stored under random UUID keys, never served from a public path; downloads go through an authorised endpoint.
- Zip upload: path traversal and zip-bomb guards.
- Secrets: env only; `.env.example` committed, `.env` git-ignored.
- At rest: Postgres volume and storage on encrypted disk (deployment requirement); optional per-org envelope encryption of originals (later).
- Audit: append-only `audit_logs` (no UPDATE/DELETE grant for app role).
- GDPR: org deletion cascades documents + data; retention setting (default 8 years for accounting docs is a customer decision — see OPEN_QUESTIONS).

## 9. Key technology decisions (ADR summary)

| ADR | Decision | Alternatives | Why |
|---|---|---|---|
| ADR-1 | Modular monolith, FastAPI | microservices | team size, scope |
| ADR-2 | Postgres as job queue | Celery+Redis | fewer moving parts |
| ADR-3 | Rule-first extraction, LLM fallback | LLM-first | accuracy, provenance, privacy score |
| ADR-4 | Tesseract `hun` for OCR | PaddleOCR, cloud OCR | local, Docker-friendly, Hungarian model available |
| ADR-5 | WeasyPrint HTML→PDF | ReportLab | Hungarian typography, templating via Jinja2 |
| ADR-6 | `Decimal` everywhere in calc; float only at JSON serialisation | float | determinism, exact rounding |
| ADR-7 | Next.js frontend (brief preference) | server-rendered Jinja/HTMX | brief; **see OPEN_QUESTIONS Q-DEC-1 for the 22:00 deadline trade-off** |

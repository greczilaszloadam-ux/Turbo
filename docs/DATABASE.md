# Database Design (PostgreSQL 16)

Status: draft v0.1 · 2026-12-11

Conventions: UUID v4 primary keys (`id uuid default gen_random_uuid()`), `created_at/updated_at timestamptz`, every tenant-owned table has `org_id uuid not null` + RLS policy `org_id = current_setting('app.org_id')::uuid`. Numeric quantities stored as `numeric` (no float). Migrations via Alembic.

## 1. Entity overview

```
users ─< organization_members >─ organizations ─< sites
                                     │
                                     ├─< reporting_periods ─< documents ─< extracted_records
                                     │          │                              │
                                     │          ├─< data_sources (manual answers / docs / calc)
                                     │          ├─< input_snapshots ─< snapshot_items
                                     │          ├─< calculation_runs ─< calculation_results
                                     │          ├─< indicator_values ─< approvals
                                     │          ├─< findings (anomalies)
                                     │          ├─< missing_data_questions ─< questionnaire_answers(manual)
                                     │          ├─< questionnaires ─< questionnaire_answers
                                     │          └─< generated_reports
                                     └─< audit_logs
 global (not tenant): esg_indicators, emission_factor_datasets ─< emission_factors,
                      methodology_versions, questionnaire_templates (global or org-owned)
```

## 2. Tables

### Identity & tenancy
| Table | Key columns |
|---|---|
| `users` | id, email (unique, citext), password_hash, full_name, is_active, last_login_at |
| `organizations` | id, name, tax_number, legal_form, nace_code, country, size_class (`micro/small/medium`), net_revenue_mft numeric, balance_sheet_total_mft numeric, allow_external_llm bool default false, retention_days int |
| `organization_members` | id, org_id, user_id, role enum(`owner,editor,reviewer,viewer`), unique(org_id,user_id) |
| `sites` | id, org_id, address, site_type, total_area_m2 int, sealed_area_m2 int, near_protected_area bool null |
| `reporting_periods` | id, org_id, start_date, end_date, status enum(`open,locked`), methodology_version_id, factor_dataset_id |

### Reference data (versioned, global)
| Table | Key columns |
|---|---|
| `methodology_versions` | id, code (e.g. `MKIK-2026-modszertan-1`), source_file, sha256, effective_from, notes |
| `emission_factor_datasets` | id, code (`verseny_konvencio_2026`), source_file, sha256, is_official bool, valid_from, valid_to, notes |
| `emission_factors` | id, dataset_id, key (`villamos_halozat`, `gazolaj`, …), unit, kgco2e_per_unit numeric, kwh_per_unit numeric, scope smallint null, renewable bool |
| `unit_conversions` | id, dataset_id, key (`MJ_per_kWh`, `kWh_per_GJ`, `kg_per_PB_palack_11_5`), value numeric |
| `esg_indicators` | id (= `E01`…`P06` or internal), name_hu, unit, value_type enum(`number,integer,boolean`), decimals, vsme_ref, questionnaire_ref, weight |

Datasets are immutable once referenced; a change creates a new dataset row.

### Documents & extraction
| Table | Key columns |
|---|---|
| `documents` | id, org_id, period_id, original_filename, relative_path, storage_key, mime_type, size_bytes, sha256, doc_type enum, classification_confidence, issuer, invoice_number, is_scanned bool, status enum(`uploaded,classified,extracted,needs_review,validated,rejected`), duplicate_of uuid null, uploaded_by, uploaded_at. Unique(org_id, sha256). |
| `document_pages` | id, document_id, page_no, text, ocr_used bool, ocr_confidence |
| `extracted_records` | id, org_id, document_id, record_type (`invoice_total`, `fuel_txn`, `employee`, `waste_transfer`, `accident`, `hours_month`, `solar_month`, `vehicle`, `meter_reading`…), payload jsonb (typed by Pydantic schema per record_type), period_start, period_end, quantity numeric, unit, page_no, source_text, bbox jsonb null, extractor (`rule:gas_v1`, `ocr+rule:fuel_v1`, `llm:ollama/llama3.1`), confidence numeric(4,3), status enum(`extracted,needs_review,validated,rejected,superseded`), superseded_by uuid null (corrective invoices), extracted_at |

`extracted_records` are never deleted; corrections create a new row with `superseded_by` link plus an audit entry.

### Manual data & questions
| Table | Key columns |
|---|---|
| `missing_data_questions` | id, org_id, period_id, question_key (catalogue key), indicator_ids text[], text_hu, answer_type, status enum(`open,answered,dismissed`), reason (why asked), created_at |
| `data_sources` | id, org_id, kind enum(`document,manual,calculated,estimated`), document_id null, question_id null, user_id null, note — normalises "where a value came from" |

### Calculation & indicators
| Table | Key columns |
|---|---|
| `input_snapshots` | id, org_id, period_id, created_by, created_at, content_hash |
| `snapshot_items` | snapshot_id, extracted_record_id null, answer_id null (frozen membership) |
| `calculation_runs` | id, org_id, period_id, snapshot_id, methodology_version_id, factor_dataset_id, engine_version (git sha), started_at, finished_at, status |
| `calculation_results` | id, run_id, indicator_id, value numeric, unit, formula text (human-readable), formula_code (function id), inputs jsonb (list of {record_id, value, unit, factor_key}), factors_used jsonb, validation_status, created_at |
| `indicator_values` | id, org_id, period_id, indicator_id, current_result_id, value numeric/bool, unit, origin enum(`calculated,manual,estimated,missing,not_applicable`), status enum(`not_processed,extracted,needs_review,missing,validated,approved`), override_reason null |
| `approvals` | id, org_id, indicator_value_id, action enum(`validate,approve,reject,reopen`), user_id, comment, created_at |
| `findings` | id, org_id, period_id, code (MKIK anomaly code or internal), severity, message_hu, document_id null, record_id null, indicator_id null, status enum(`open,resolved,accepted`) |

### Questionnaires & reports
| Table | Key columns |
|---|---|
| `questionnaire_templates` | id, org_id null (global if null), code, version, definition jsonb (questions + mapping) |
| `questionnaires` | id, org_id, period_id, template_id, status |
| `questionnaire_answers` | id, org_id, questionnaire_id null, question_id null, question_key, value jsonb, source_kind (`indicator`,`manual`), indicator_value_id null, answered_by, answered_at, superseded_by null |
| `generated_reports` | id, org_id, period_id, kind enum(`vsme_pdf,questionnaire_pdf,questionnaire_xlsx,mkik_json,mkik_csv`), calculation_run_id, storage_key, sha256, created_by, created_at |

### Audit
| Table | Key columns |
|---|---|
| `audit_logs` | id bigserial, org_id, user_id null, actor_type (`user,system,llm`), action, entity, entity_id, before jsonb, after jsonb, ip, created_at. App role has INSERT/SELECT only. |

### Jobs
| Table | Key columns |
|---|---|
| `jobs` | id, org_id, kind, payload jsonb, status, attempts, run_after, locked_at, error |

## 3. Historical versions
Reports reference `calculation_run_id` → `snapshot_id` → frozen items, plus dataset/methodology ids. Locking a reporting period makes its rows read-only; a re-statement opens a new period version.

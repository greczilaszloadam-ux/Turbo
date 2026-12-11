# Data Traceability Design

Status: draft v0.1 · 2026-12-11

Goal: every number in every output can be explained and reproduced from original documents, manual answers, a versioned methodology and a versioned factor dataset.

## 1. Data origin classes (always shown in UI and reports)

| Origin | Meaning | Badge (HU) |
|---|---|---|
| `extracted` | read from a document (rule / OCR / LLM), not yet validated | Kinyert |
| `manual` | typed by a user in the question dialogue or as override | Kézi adat |
| `calculated` | output of the deterministic engine | Számított |
| `estimated` | reconstructed (e.g. missing month from meter readings, pro-rata split) | Becsült / pótolt |
| `missing` | required, not available | Hiányzik |
| `not_applicable` | does not apply (e.g. no district heating) – must be confirmed by user or by a rule | Nem releváns |
| `approved` | status overlay: approved by a human reviewer | Jóváhagyva |

## 2. Provenance object (attached to every extracted record and manual answer)
```
Provenance {
  source_kind: document | manual | calculated | estimated
  document_id, relative_path, page_no, source_text, bbox?        # for documents
  extractor: "rule:gas_v1" | "ocr+rule:fuel_v1" | "llm:<provider>/<model>"
  confidence: 0..1
  question_key, user_id                                           # for manual
  created_at
}
```

## 3. Indicator trace (the 13 required attributes)

| # | Attribute | Stored in |
|---|---|---|
| 1 | Indicator ID | `indicator_values.indicator_id` (E01…P06) |
| 2 | Indicator name | `esg_indicators.name_hu` |
| 3 | Calculated value | `calculation_results.value` (unrounded) |
| 4 | Unit | `esg_indicators.unit` |
| 5 | Source document ID(s) | `calculation_results.inputs[].record_id → extracted_records.document_id` |
| 6 | Source page | `extracted_records.page_no` |
| 7 | Extracted input value | `extracted_records.quantity/unit` + `source_text` |
| 8 | Emission factor | `calculation_results.factors_used[]` |
| 9 | Emission factor source | `emission_factor_datasets.code/source_file/sha256/is_official` |
| 10 | Formula | `calculation_results.formula` (human) + `formula_code` |
| 11 | Methodology version | `calculation_runs.methodology_version_id` |
| 12 | Validation status | `calculation_results.validation_status`, open `findings` |
| 13 | Approval status | `indicator_values.status` + `approvals` history |

Derived indicators (E08, G03, E11, M04, M10, S04, H07…) reference their component indicators, so the trace is a tree: G03 → G01 + G02 → E-level inputs → records → documents/pages.

## 4. UI trace view ("Honnan jön ez a szám?")
1. Indicator card: value, unit, origin badge, status, formula in plain Hungarian.
2. Expand: component lines (e.g. 12 monthly invoices) with quantity, unit, conversion, factor.
3. Click a line: document preview at the page, highlighted `source_text`, extractor + confidence, edit history.
4. Side panel: findings/anomalies affecting this indicator.

## 5. Export traceability
- MKIK `forrasok`: per field, short Hungarian text, e.g. `"E01": "12 villamosenergia-számla (2025-01…12), a 2025-05 hónap mérőállásból pótolva; Elszámolt fogyasztás sorok"`.
- PDF annex "Források és módszertan": table indicator → documents (relative path, page), manual answers (question, who, when), factor dataset with the "verseny-konvenció, nem hivatalos" note.

## 6. Audit trail
Every state change writes `audit_logs` (who, actor type user/system/llm, before/after JSON). Corrections never overwrite: they supersede. LLM actions are logged with `actor_type=llm` and can only create `extracted`/`needs_review` records.

## 7. Reproducibility
Calculation run = f(snapshot_id, methodology_version, factor_dataset, engine_version). Re-running must give identical unrounded results (test TS-CALC-REPRO). Generated report files are stored with SHA-256 and the run id.

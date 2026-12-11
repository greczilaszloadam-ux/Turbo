"""Walk an uploaded company folder and run the right extractor per file."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from .excel_parsers import parse_excel
from .models import DocumentInfo, Record
from .ocr import ocr_image, parse_scanned_fuel_text
from .pdf_parsers import classify, parse_pdf_or_text, pdf_pages

# The package says the tool must not read the simulated owner answers directly.
SKIP_NAMES = {"tulajdonosi_valaszok.md"}
IMAGE_EXT = {".jpg", ".jpeg", ".png"}


@dataclass
class Ingested:
    documents: list[DocumentInfo] = field(default_factory=list)
    records: list[Record] = field(default_factory=list)
    profile: dict = field(default_factory=dict)
    hashes: dict[str, str] = field(default_factory=dict)
    duplicates: list[tuple[str, str]] = field(default_factory=list)
    declared_txn_counts: dict[str, int] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)


def ingest_folder(root: Path) -> Ingested:
    out = Ingested()
    seen: dict[str, str] = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        if path.name in SKIP_NAMES or path.name.startswith("."):
            out.skipped.append(rel)
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen:
            out.duplicates.append((rel, seen[digest]))
            continue
        seen[digest] = rel
        out.hashes[rel] = digest
        ext = path.suffix.lower()
        try:
            if ext == ".json":
                data = json.loads(path.read_text(encoding="utf-8"))
                if "cegnev" in data:
                    out.profile = data
                    out.documents.append(DocumentInfo(path=rel, doc_type="company_profile"))
                continue
            if ext in (".xlsx", ".xlsm", ".xls"):
                info, recs = parse_excel(path, rel)
            elif ext == ".pdf":
                pages = pdf_pages(path)
                if sum(len(p.strip()) for p in pages) < 50:  # image-only PDF
                    info, recs = _ocr_doc(path, rel, pages_from_pdf=True)
                else:
                    info, recs = parse_pdf_or_text(rel, pages)
                    if info.doc_type == "other" or any(r.get("quantity") is None for r in recs if r.kind.endswith("invoice")):
                        _llm_suggest(info, "\n".join(pages))
            elif ext in IMAGE_EXT:
                info, recs = _ocr_doc(path, rel)
                if info.doc_type == "fuel_statement":
                    out.declared_txn_counts[rel] = next((int(n) for n in info.notes if n.isdigit()), 0)
            else:
                out.skipped.append(rel)
                continue
        except Exception as e:  # never silently drop: record the failure
            info, recs = DocumentInfo(path=rel, doc_type="error", notes=[f"{type(e).__name__}: {e}"]), []
        out.documents.append(info)
        out.records.extend(recs)
    return out


def _llm_suggest(info: DocumentInfo, text: str) -> None:
    """Optional AI reading of a document the rules could not parse. Stored as a suggestion only:
    it never enters the calculation until a human re-enters/approves it."""
    from ..llm import extract_json, provider_info

    try:
        sug = extract_json(text)
    except Exception as e:  # provider down etc. – visible, not fatal
        info.notes.append(f"AI-olvasás sikertelen: {type(e).__name__}")
        return
    if sug:
        info.notes.append("AI-javaslat (" + provider_info()["name"] + ", felülvizsgálandó, a számításba nem kerül be): " + json.dumps(sug, ensure_ascii=False))
    else:
        info.notes.append("A szabályalapú kinyerés nem ismerte fel – kézi ellenőrzés szükséges (nyelvi modell kikapcsolva).")


def _ocr_doc(path: Path, rel: str, pages_from_pdf: bool = False) -> tuple[DocumentInfo, list[Record]]:
    from .ocr import read_image

    engines: set[str] = set()
    if pages_from_pdf:
        import pymupdf

        texts = []
        with pymupdf.open(path) as doc:
            for pg in doc:
                pix = pg.get_pixmap(dpi=200)
                tmp = path.with_suffix(f".p{pg.number}.png")
                pix.save(tmp)
                t, eng = read_image(tmp)
                texts.append(t)
                engines.add(eng)
                tmp.unlink(missing_ok=True)
        text = "\n".join(texts)
    else:
        text, eng = read_image(path)
        engines.add(eng)
    dt = classify(rel, text)
    info = DocumentInfo(path=rel, doc_type=dt, scanned=True, pages=1)
    info.notes.append("Szövegfelismerés: " + ", ".join(sorted(engines)))
    if dt == "fuel_statement":
        recs, declared = parse_scanned_fuel_text(rel, text, page=1)
        if declared:
            info.notes.append(str(declared))
        return info, recs
    if dt == "other":
        return info, []
    from .pdf_parsers import parse_invoice

    recs = parse_invoice(rel, [text], dt, extractor="ocr+rule")
    for r in recs:
        r.status = "needs_review"
    return info, recs

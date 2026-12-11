"""Walk an uploaded company folder and run the right extractor per file."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import pickle
import threading
from concurrent.futures import ThreadPoolExecutor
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


# Per-file results, keyed by file content and the scan settings that affect reading. A new
# upload or an answered question re-runs the calculation, but an unchanged file is never
# OCR-ed (or sent to the AI) again. Kept in memory and next to the workspace on disk.
_FILE_CACHE: dict[str, tuple] = {}
_CACHE_LOCK = threading.Lock()
_PDF_LOCK = threading.Lock()
CACHE_VERSION = "4"


def _reader_signature() -> str:
    keys = ("SCAN_READER", "SCAN_MODEL", "SCAN_BASE_URL", "LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL")
    return "|".join([CACHE_VERSION] + [os.environ.get(k, "") for k in keys])


def _process(path: Path, rel: str) -> tuple:
    """('profile', data) | ('skip', None) | ('doc', (info, recs, declared))"""
    ext = path.suffix.lower()
    try:
        if ext == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            return ("profile", data) if "cegnev" in data else ("none", None)
        declared = None
        if ext in (".xlsx", ".xlsm", ".xls"):
            info, recs = parse_excel(path, rel)
        elif ext == ".pdf":
            with _PDF_LOCK:  # PyMuPDF is not thread-safe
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
                declared = next((int(n) for n in info.notes if n.isdigit()), 0)
        else:
            return ("skip", None)
    except Exception as e:  # never silently drop: record the failure
        info, recs, declared = DocumentInfo(path=rel, doc_type="error", notes=[f"{type(e).__name__}: {e}"]), [], None
    return ("doc", (info, recs, declared))


def _cached_process(path: Path, rel: str, digest: str, cache_dir: Path | None) -> tuple:
    key = hashlib.sha256(f"{digest}|{rel}|{_reader_signature()}".encode()).hexdigest()
    with _CACHE_LOCK:
        hit = _FILE_CACHE.get(key)
    disk = cache_dir / f"{key}.pkl" if cache_dir else None
    if hit is None and disk is not None and disk.exists():
        try:
            hit = pickle.loads(disk.read_bytes())  # written by this app only, below
        except Exception:
            hit = None
    if hit is None:
        hit = _process(path, rel)
        if hit[0] == "doc" and (hit[1][0].doc_type == "error" or any(
                "nem érhető el" in n or "AI-olvasás sikertelen" in n or "angol modellel" in n for n in hit[1][0].notes)):
            return hit  # do not cache failures (e.g. AI provider briefly down): retried next time
        if disk is not None:
            try:
                disk.parent.mkdir(parents=True, exist_ok=True)
                disk.write_bytes(pickle.dumps(hit))
            except OSError:
                pass
    with _CACHE_LOCK:
        _FILE_CACHE[key] = hit
    return copy.deepcopy(hit)


def ingest_folder(root: Path, cache_dir: Path | None = None) -> Ingested:
    out = Ingested()
    seen: dict[str, str] = {}
    todo: list[tuple[Path, str, str]] = []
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
        todo.append((path, rel, digest))
    # OCR (Tesseract runs as a separate process) and AI calls wait on I/O: run files in parallel.
    workers = max(1, min(4, (os.cpu_count() or 2)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda t: _cached_process(t[0], t[1], t[2], cache_dir), todo))
    for (path, rel, _), (kind, payload) in zip(todo, results):
        if kind == "profile":
            out.profile = payload
            out.documents.append(DocumentInfo(path=rel, doc_type="company_profile"))
        elif kind == "skip":
            out.skipped.append(rel)
        elif kind == "doc":
            info, recs, declared = payload
            if declared is not None:
                out.declared_txn_counts[rel] = declared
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

        import tempfile

        texts = []
        with tempfile.TemporaryDirectory() as td:
            tmps = []
            with _PDF_LOCK, pymupdf.open(path) as doc:  # PyMuPDF is not thread-safe
                for pg in doc:
                    tmp = Path(td) / f"p{pg.number}.png"
                    pg.get_pixmap(dpi=200).save(tmp)
                    tmps.append(tmp)
            for tmp in tmps:
                t, eng = read_image(tmp, rel)
                texts.append(t)
                engines.add(eng)
        text = "\n".join(texts)
    else:
        text, eng = read_image(path, rel)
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

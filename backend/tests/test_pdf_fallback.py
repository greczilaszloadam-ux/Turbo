"""Without WeasyPrint (Windows, no GTK) the VSME report is still a real PDF with Hungarian accents."""
import json
from pathlib import Path

import pytest

from app.pipeline import run_folder
from app.reports import vsme

FIX = Path(__file__).parent / "fixtures"


def test_xhtml2pdf_fallback(monkeypatch):
    pytest.importorskip("xhtml2pdf")
    monkeypatch.setattr(vsme, "_weasyprint_ok", lambda: False)
    ans = json.loads((FIX / "answers" / "01.json").read_text())
    res = run_folder(FIX / "mintacegek" / "01_Kovaszos_Kenyer_Kft", ans)
    ctx = vsme.build_context("Kovászos Kenyér Kft.", res.ingested.profile, res.output.results,
                             res.output.findings, ans, res.factors, [])
    pdf = vsme.render_pdf("vsme_report.html", ctx)
    assert pdf.startswith(b"%PDF")
    import pymupdf
    text = "".join(p.get_text() for p in pymupdf.open(stream=pdf, filetype="pdf"))
    assert "cégvezető" in text and "Scope 1" in text

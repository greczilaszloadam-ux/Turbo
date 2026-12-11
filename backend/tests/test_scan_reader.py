"""Optional Claude scan reader: transcription only; rows still cross-checked; Tesseract fallback."""
from decimal import Decimal
from pathlib import Path

from app.extract import ocr

CLAUDE_STYLE = "2025.01.01. Cegléd, Pesti út MNT-101 Gázolaj 43,47 l 621,48 27016"


def test_default_is_local_tesseract(monkeypatch):
    monkeypatch.delenv("SCAN_READER", raising=False)
    monkeypatch.setattr(ocr, "ocr_image", lambda p: "TESS")
    assert ocr.read_image(Path("x.png")) == ("TESS", "tesseract")


def test_claude_used_when_configured(monkeypatch):
    monkeypatch.setenv("SCAN_READER", "claude")
    monkeypatch.setattr(ocr, "claude_transcribe", lambda p: CLAUDE_STYLE)
    text, eng = ocr.read_image(Path("x.png"))
    assert eng == "claude"
    (r,) = ocr.parse_scanned_fuel_text("k.pdf", text, 1)[0]
    assert r.data["quantity"] == Decimal("43.47") and r.data["plate"] == "MNT-101" and r.status == "extracted"


def test_claude_failure_falls_back(monkeypatch):
    monkeypatch.setenv("SCAN_READER", "claude")
    def boom(p):
        raise ConnectionError("offline")
    monkeypatch.setattr(ocr, "claude_transcribe", boom)
    monkeypatch.setattr(ocr, "ocr_image", lambda p: "TESS")
    text, eng = ocr.read_image(Path("x.png"))
    assert text == "TESS" and eng.startswith("tesseract")


def test_banner_warns_when_claude_reads_scans(monkeypatch):
    from app.llm import provider_info
    monkeypatch.setenv("SCAN_READER", "claude")
    assert provider_info()["location"] == "third_party"

"""Tesseract first; the AI reads the image only when an OCR row fails the cross-check; better reading wins."""
from decimal import Decimal
from pathlib import Path

from app.extract import ocr

CLAUDE_STYLE = "2025.01.01. Cegléd, Pesti út MNT-101 Gázolaj 43,47 l 621,48 27016"


def test_default_is_local_tesseract(monkeypatch):
    monkeypatch.delenv("SCAN_READER", raising=False)
    monkeypatch.setattr(ocr, "ocr_image", lambda p: "TESS")
    assert ocr.read_image(Path("x.png")) == ("TESS", "helyi OCR")


# Tesseract output for one row: split columns, thousands space, unit read as '1'
OCR_RAW = ("Tranzakciók száma: 1\nMNT-101 Gázolaj\n2025.01.01. Cegléd, Pesti út\n43,47 1 621,48 27 016\n"
           "Kivonat végösszege: 27 016 Ft")


def test_ai_reads_image_when_ocr_is_unsure(monkeypatch):
    monkeypatch.setenv("SCAN_READER", "claude")
    monkeypatch.setattr(ocr, "ocr_image", lambda p: OCR_RAW)
    seen = {}
    def read(path, ocr_text):
        seen["ocr"] = ocr_text
        return CLAUDE_STYLE
    monkeypatch.setattr(ocr, "claude_transcribe", read)
    text, eng = ocr.read_image(Path("x.png"))
    assert seen["ocr"] == OCR_RAW and text == CLAUDE_STYLE and "képből" in eng
    (r,) = ocr.parse_scanned_fuel_text("k.pdf", text, 1)[0]
    assert r.data["quantity"] == Decimal("43.47") and r.data["plate"] == "MNT-101" and r.status == "extracted"


def test_worse_ai_reading_is_not_used(monkeypatch):
    monkeypatch.setenv("SCAN_READER", "claude")
    monkeypatch.setattr(ocr, "ocr_image", lambda p: OCR_RAW)
    monkeypatch.setattr(ocr, "claude_transcribe", lambda p, t: "olvashatatlan")
    text, eng = ocr.read_image(Path("x.png"))
    assert text == OCR_RAW and "sem olvasott jobban" in eng


def test_ai_failure_falls_back(monkeypatch):
    monkeypatch.setenv("SCAN_READER", "claude")
    def boom(p, t):
        raise ConnectionError("offline")
    monkeypatch.setattr(ocr, "claude_transcribe", boom)
    monkeypatch.setattr(ocr, "ocr_image", lambda p: "TESS")
    text, eng = ocr.read_image(Path("x.png"))
    assert text == "TESS" and "nem érhető el" in eng


def test_banner_warns_when_claude_reads_scans(monkeypatch):
    from app.llm import provider_info
    monkeypatch.setenv("SCAN_READER", "claude")
    assert provider_info()["location"] == "third_party"


def test_openai_compatible_reads_image(monkeypatch):
    import io, json
    monkeypatch.setenv("SCAN_READER", "openai_compatible")
    monkeypatch.setenv("SCAN_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("SCAN_MODEL", "llama3.2-vision")
    monkeypatch.setattr(ocr, "ocr_image", lambda p: OCR_RAW)
    seen = {}
    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    def fake_urlopen(req, timeout=0):
        seen["url"] = req.full_url
        seen["body"] = json.loads(req.data)
        return Resp(json.dumps({"choices": [{"message": {"content": CLAUDE_STYLE}}]}).encode())
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    p = Path(__file__).parent / "fixtures" / "_tiny.png"
    p.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    try:
        text, eng = ocr.read_image(p)
    finally:
        p.unlink()
    assert text == CLAUDE_STYLE and "képből" in eng
    assert seen["url"] == "http://localhost:11434/v1/chat/completions"
    assert seen["body"]["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_data_location_detected_from_url():
    from app.llm import detect_location
    assert detect_location("http://localhost:11434/v1") == "local"
    assert detect_location("http://192.168.1.20:1234/v1") == "local"
    assert detect_location("https://api.mistral.ai/v1") == "eu"
    assert detect_location("https://api.openai.com/v1") == "third_party"
    assert detect_location("https://x.openai.azure.com/openai/v1") == "third_party"
    assert detect_location("") == "third_party"


def test_ai_not_called_when_ocr_rows_all_check_out(monkeypatch):
    monkeypatch.setenv("SCAN_READER", "claude")
    monkeypatch.setattr(ocr, "ocr_image", lambda p: CLAUDE_STYLE)
    def never(p, t):
        raise AssertionError("AI must not be called")
    monkeypatch.setattr(ocr, "claude_transcribe", never)
    text, eng = ocr.read_image(Path("x.png"))
    assert text == CLAUDE_STYLE and "nem kellett" in eng


def test_scanned_invoice_uses_ai_reading_when_better(monkeypatch):
    monkeypatch.setenv("SCAN_READER", "claude")
    monkeypatch.setattr(ocr, "ocr_image", lambda p: "Villamos energia számla\nolvashatatlan sorok")
    good = "Villamosenergia számla\nElszámolási időszak: 2025.01.01 - 2025.01.31\nElszámolt fogyasztás: 1234 kWh"
    monkeypatch.setattr(ocr, "_score", lambda t, dt, rel="": (1, 1) if t == good else (0, 1))
    monkeypatch.setattr(ocr, "claude_transcribe", lambda p, t: good)
    text, eng = ocr.read_image(Path("x.png"), "szamlak/aram.jpg")
    assert text == good and "képből" in eng

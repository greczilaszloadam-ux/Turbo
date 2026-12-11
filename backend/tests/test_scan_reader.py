"""Optional AI arranger: Tesseract reads, the AI only arranges the OCR rows (grounded in OCR numbers); rows still cross-checked; fallback to plain OCR."""
from decimal import Decimal
from pathlib import Path

from app.extract import ocr

CLAUDE_STYLE = "2025.01.01. Cegléd, Pesti út MNT-101 Gázolaj 43,47 l 621,48 27016"


def test_default_is_local_tesseract(monkeypatch):
    monkeypatch.delenv("SCAN_READER", raising=False)
    monkeypatch.setattr(ocr, "ocr_image", lambda p: "TESS")
    assert ocr.read_image(Path("x.png")) == ("TESS", "tesseract")


# Tesseract output for one row: split columns, thousands space, unit read as '1'
OCR_RAW = ("Tranzakciók száma: 1\nMNT-101 Gázolaj\n2025.01.01. Cegléd, Pesti út\n43,47 1 621,48 27 016\n"
           "Kivonat végösszege: 27 016 Ft")


def test_ai_only_arranges_ocr_text(monkeypatch):
    monkeypatch.setenv("SCAN_READER", "claude")
    monkeypatch.setattr(ocr, "ocr_image", lambda p: OCR_RAW)
    seen = {}
    def arrange(text):
        seen["text"] = text
        return CLAUDE_STYLE
    monkeypatch.setattr(ocr, "claude_arrange", arrange)
    text, eng = ocr.read_image(Path("x.png"))
    assert seen["text"] == OCR_RAW  # the AI got the OCR text, not the image
    assert eng == "tesseract + claude rendezés" and "Tranzakciók száma" in text
    (r,) = ocr.parse_scanned_fuel_text("k.pdf", text, 1)[0]
    assert r.data["quantity"] == Decimal("43.47") and r.data["plate"] == "MNT-101" and r.status == "extracted"


def test_ai_cannot_invent_numbers(monkeypatch):
    monkeypatch.setenv("SCAN_READER", "claude")
    monkeypatch.setattr(ocr, "ocr_image", lambda p: OCR_RAW)
    monkeypatch.setattr(ocr, "claude_arrange", lambda t: CLAUDE_STYLE.replace("43,47", "53,47"))
    text, eng = ocr.read_image(Path("x.png"))
    assert text == OCR_RAW and "nem talált" in eng


def test_ai_failure_falls_back(monkeypatch):
    monkeypatch.setenv("SCAN_READER", "claude")
    def boom(t):
        raise ConnectionError("offline")
    monkeypatch.setattr(ocr, "claude_arrange", boom)
    monkeypatch.setattr(ocr, "ocr_image", lambda p: "TESS")
    text, eng = ocr.read_image(Path("x.png"))
    assert text == "TESS" and eng.startswith("tesseract (claude hiba")


def test_banner_warns_when_claude_reads_scans(monkeypatch):
    from app.llm import provider_info
    monkeypatch.setenv("SCAN_READER", "claude")
    assert provider_info()["location"] == "third_party"


def test_openai_compatible_arranger_sends_text_only(monkeypatch):
    import io, json
    monkeypatch.setenv("SCAN_READER", "openai_compatible")
    monkeypatch.setenv("SCAN_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("SCAN_MODEL", "llama3.1")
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
    text, eng = ocr.read_image(Path("x.png"))
    assert eng == "tesseract + ai-api rendezés" and CLAUDE_STYLE in text
    assert seen["url"] == "http://localhost:11434/v1/chat/completions"
    sent = json.dumps(seen["body"])
    assert "image_url" not in sent and "base64" not in sent and "43,47 1 621,48" in sent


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
    def never(t):
        raise AssertionError("AI must not be called")
    monkeypatch.setattr(ocr, "claude_arrange", never)
    text, eng = ocr.read_image(Path("x.png"))
    assert text == CLAUDE_STYLE and "nem kellett" in eng

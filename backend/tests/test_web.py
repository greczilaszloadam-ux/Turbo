"""End-to-end through the HTTP API: upload ZIP -> answer -> approve -> export."""
import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    import app.web.store as store

    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    from app.web.main import app

    return TestClient(app)


def _zip(folder: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for p in folder.rglob("*"):
            if p.is_file():
                z.write(p, f"{folder.name}/{p.relative_to(folder)}")
    return buf.getvalue()


def test_full_flow_company_01(client):
    data = _zip(FIX / "mintacegek" / "01_Kovaszos_Kenyer_Kft")
    r = client.post("/ceg", data={"name": "Kovászos", "ceg": "01"}, files=[("files", ("c.zip", data, "application/zip"))], follow_redirects=False)
    assert r.status_code == 303
    wid = r.headers["location"].rsplit("/", 1)[1]
    for page in ("", "/dokumentumok", "/kerdesek", "/mutatok", "/mutato/G02", "/elteresek", "/jelentesek", "/naplo"):
        assert client.get(f"/c/{wid}{page}").status_code == 200
    ans = json.loads((FIX / "answers" / "01.json").read_text())
    form = {k: ("igen" if v is True else "nem" if v is False else str(v)) for k, v in ans.items()}
    assert client.post(f"/c/{wid}/kerdesek", data=form, follow_redirects=False).status_code == 303
    client.post(f"/c/{wid}/jovahagy-mind")
    out = client.get(f"/c/{wid}/export/mkik.json").json()
    ref = json.loads(next((FIX / "fejlesztesi_referencia").glob("01_*.json")).read_text())
    assert out["ertekek"]["E01"] == pytest.approx(ref["ertekek"]["E01"], abs=0.0005)
    assert sorted(out["anomaliak"]) == sorted(ref["anomaliak"])
    assert client.get(f"/c/{wid}/export/vsme.pdf").content[:4] == b"%PDF"


def test_rejects_fake_pdf_and_unknown_workspace(client):
    r = client.post("/ceg", data={"name": "X", "ceg": "04"}, files=[("files", ("a.pdf", b"not a pdf", "application/pdf"))], follow_redirects=False)
    wid = r.headers["location"].rsplit("/", 1)[1]
    assert client.get(f"/c/{wid}/fajl/a.pdf").status_code == 404
    assert client.get("/c/000000000000").status_code == 404
    assert client.get(f"/c/{wid}/fajl/../../state.json").status_code == 404


def test_folder_drop_with_relative_paths(client):
    folder = FIX / "mintacegek" / "02_Precizfem_Kft"
    files = [("files", (f"{folder.name}/{p.relative_to(folder).as_posix()}", p.read_bytes(), "application/octet-stream"))
             for p in folder.rglob("*") if p.is_file()]
    r = client.post("/ceg", data={"name": "", "ceg": "02"}, files=files, headers={"X-Requested-With": "fetch"})
    wid = r.json()["url"].rsplit("/", 1)[1]
    import app.web.store as store
    ws = store.get_workspace(wid)
    assert ws.state()["name"] == "Precízfém Kft."
    assert (ws.docs / "szamlak").is_dir()
    assert ws.result().output.results["E02"].value > 0


def test_user_guide_download():
    from fastapi.testclient import TestClient
    from app.web.main import app
    r = TestClient(app).get("/utmutato.pdf")
    assert r.status_code == 200
    assert r.content.startswith(b"%PDF") or "Használati útmutató" in r.text


def test_delete_company(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.web import store
    from app.web.main import app
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    ws = store.create_workspace("Törlendő Kft.", "99")
    c = TestClient(app)
    assert "Törlendő Kft." in c.get("/").text
    r = c.post(f"/c/{ws.id}/torles", follow_redirects=False)
    assert r.status_code == 303
    assert not ws.root.exists()
    assert "Törlendő Kft." not in c.get("/").text
    assert c.post(f"/c/{ws.id}/torles").status_code == 404
    assert c.post("/c/..%2F..%2Fetc/torles").status_code == 404


def test_several_company_folders_in_one_drop(tmp_path, monkeypatch):
    from pathlib import Path
    from fastapi.testclient import TestClient
    from app.web import store
    from app.web.main import app
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    fx = Path(__file__).parent / "fixtures"
    folders = [fx / "mintacegek" / "01_Kovaszos_Kenyer_Kft", fx / "mintacegek" / "02_Precizfem_Kft",
               fx / "tesztceg_05" / "05_Teszt_Otos_Kft"]
    files = []
    for d in folders:  # as the browser sends a drop of three folders: "<folder>/<sub>/<file>"
        for p in sorted(d.rglob("*")):
            if p.is_file():
                files.append(("files", (f"{d.name}/{p.relative_to(d).as_posix()}", p.read_bytes())))
    r = TestClient(app).post("/ceg", data={"ceg": "04"}, files=files, headers={"X-Requested-With": "fetch"})
    assert r.json()["url"] == "/?uj=3"
    made = {w["name"]: w["ceg"] for w in store.list_workspaces()}
    assert made == {"Kovászos Kenyér Kft.": "01", "Precízfém Kft.": "02", "Teszt Ötös Kft.": "04"}
    for w in store.list_workspaces():  # each workspace holds only its own documents, at top level
        docs = store.get_workspace(w["id"]).docs
        assert (docs / "00_cegadatok.json").exists() and (docs / "szamlak").is_dir()


def test_settings_api_key_masked_and_stored_locally(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.web import settings as us
    from app.web.main import app
    monkeypatch.setattr(us, "FILE", tmp_path / "settings.json")
    for k in ("ANTHROPIC_API_KEY", "SCAN_READER", "SCAN_MODEL", "AI_ENABLED", "AI_ENGINE"):
        monkeypatch.delenv(k, raising=False)
    c = TestClient(app)
    assert c.get("/beallitasok").status_code == 200
    c.post("/beallitasok", data={"SCAN_READER": "claude", "SCAN_MODEL": "claude-opus-5-5", "ANTHROPIC_API_KEY": "sk-ant-test-1234567890abcd"})
    page = c.get("/beallitasok").text
    assert "sk-ant-test-1234567890abcd" not in page and "abcd" not in page  # not even the end of the key
    import os
    assert os.environ["SCAN_READER"] == "claude" and os.environ["ANTHROPIC_API_KEY"].endswith("abcd")
    assert "Anthropic" in c.get("/").text  # privacy banner shows data leaves the machine
    c.post("/beallitasok", data={"SCAN_READER": "tesseract", "SCAN_MODEL": "claude-opus-5-5", "torol_kulcs": "1"})
    assert "ANTHROPIC_API_KEY" not in os.environ and os.environ["SCAN_READER"] == "tesseract"


def test_engine_picker_setup_and_custom_engine(tmp_path, monkeypatch):
    import json, os
    from fastapi.testclient import TestClient
    from app.web import settings as us
    from app.web.main import app
    monkeypatch.setattr(us, "FILE", tmp_path / "settings.json")
    for k in ("ANTHROPIC_API_KEY", "SCAN_READER", "SCAN_MODEL", "SCAN_BASE_URL", "SCAN_API_KEY", "AI_ENABLED", "AI_ENGINE"):
        monkeypatch.delenv(k, raising=False)
    c = TestClient(app)
    page = c.get("/beallitasok").text
    for name in ("OpenAI", "Claude", "Gemini", "Hozzáadás", "Setup"):
        assert name in page
    # Setup: key is stored, never shown back
    c.post("/beallitasok/motor/openai", data={"key": "sk-secret-openai-9876", "model": "gpt-6-luna"})
    c.post("/beallitasok", data={"AI_ENGINE": "openai", "AI_ENABLED": "1"})
    page = c.get("/beallitasok").text
    assert "sk-secret-openai-9876" not in page and "9876" not in page
    assert os.environ["SCAN_READER"] == "openai_compatible" and os.environ["SCAN_API_KEY"] == "sk-secret-openai-9876"
    assert os.environ["SCAN_BASE_URL"] == "https://api.openai.com/v1"
    assert "ENGINES" not in os.environ
    # EU endpoint via the advanced field
    c.post("/beallitasok/motor/openai", data={"url": "https://eu.api.openai.com/v1"})
    assert os.environ["SCAN_BASE_URL"] == "https://eu.api.openai.com/v1"
    assert {e["id"]: e["location"] for e in us.public_engines()}["openai"] == "eu"
    # custom local engine, auto-selected; then deleted
    c.post("/beallitasok/motor", data={"name": "Ollama", "url": "http://localhost:11434/v1", "model": "qwen2.5vl"})
    eng = {e["name"]: e for e in us.public_engines()}["Ollama"]
    assert eng["location"] == "local" and os.environ["SCAN_BASE_URL"] == "http://localhost:11434/v1"
    c.post(f"/beallitasok/motor/{eng['id']}/torles")
    assert "Ollama" not in {e["name"] for e in us.public_engines()} and os.environ["SCAN_READER"] == "tesseract"
    # turning AI off falls back to local OCR, keys stay stored
    c.post("/beallitasok", data={"AI_ENGINE": "openai"})
    assert os.environ["SCAN_READER"] == "tesseract"
    assert json.loads((tmp_path / "settings.json").read_text())["ENGINES"]["openai"]["key"] == "sk-secret-openai-9876"


def test_location_detection():
    from app.llm import detect_location as d
    assert d("https://api.openai.com/v1") == "third_party"
    assert d("https://generativelanguage.googleapis.com/v1beta/openai") == "third_party"
    assert d("https://eu.api.openai.com/v1") == "eu" and d("https://api.mistral.ai/v1") == "eu"
    assert d("https://res-swedencentral.openai.azure.com/openai/v1") == "eu"
    assert d("http://localhost:11434/v1") == "local" and d("http://192.168.1.20:1234/v1") == "local"


def test_model_picker(tmp_path, monkeypatch):
    import os
    from fastapi.testclient import TestClient
    from app.web import settings as us
    from app.web.main import app
    monkeypatch.setattr(us, "FILE", tmp_path / "settings.json")
    for k in ("ANTHROPIC_API_KEY", "SCAN_READER", "SCAN_MODEL", "SCAN_BASE_URL", "SCAN_API_KEY", "AI_ENABLED", "AI_ENGINE"):
        monkeypatch.delenv(k, raising=False)
    c = TestClient(app)
    models = {e["id"]: e["models"] for e in us.public_engines()}
    assert "gpt-6-sol" in models["openai"] and "claude-sonnet-5-5" in models["claude"] and models["gemini"]
    c.post("/beallitasok", data={"AI_ENGINE": "claude", "AI_ENABLED": "1", "AI_MODEL": "claude-sonnet-5-5"})
    assert os.environ["SCAN_MODEL"] == "claude-sonnet-5-5"
    c.post("/beallitasok", data={"AI_ENGINE": "gemini", "AI_ENABLED": "1", "AI_MODEL": "__egyeb__", "AI_MODEL_CUSTOM": "gemini-sajat-teszt"})
    assert os.environ["SCAN_MODEL"] == "gemini-sajat-teszt"
    # no key / offline: the live list answers with an empty fallback, never an error page
    def boom(*a, **k): raise OSError("offline")
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    r = c.get("/beallitasok/motor/openai/modellek").json()
    assert r["source"] == "fallback" and r["models"] == []


def test_openai_live_list_drops_non_chat_models(tmp_path, monkeypatch):
    import io, json, urllib.request
    from app.web import settings as us
    monkeypatch.setattr(us, "FILE", tmp_path / "settings.json")
    us.save_engine("openai", key="k")
    class R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    ids = ["gpt-6-luna", "o9", "omni-moderation-latest", "text-embedding-3-large", "gpt-4o-audio-preview", "dall-e-3"]
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: R(json.dumps({"data": [{"id": i} for i in ids]}).encode()))
    assert us.fetch_models("openai") == ["gpt-6-luna", "o9"]


def test_unchanged_files_are_not_read_again(tmp_path, monkeypatch):
    """Answering a question or adding a file must not re-OCR (or re-send to the AI) old files."""
    import shutil
    from pathlib import Path
    from app.extract import ingest
    src = Path(__file__).parent / "fixtures" / "mintacegek" / "01_Kovaszos_Kenyer_Kft"
    docs = tmp_path / "docs"
    shutil.copytree(src, docs)
    calls = []
    real = ingest._process
    monkeypatch.setattr(ingest, "_process", lambda p, r: calls.append(r) or real(p, r))
    monkeypatch.setattr(ingest, "_FILE_CACHE", {})
    first = ingest.ingest_folder(docs, tmp_path / "cache")
    n = len(calls)
    assert n > 5
    again = ingest.ingest_folder(docs, tmp_path / "cache")
    assert len(calls) == n and len(again.records) == len(first.records)
    monkeypatch.setattr(ingest, "_FILE_CACHE", {})  # restart: disk cache still used
    ingest.ingest_folder(docs, tmp_path / "cache")
    assert len(calls) == n

"""Workspace store (MVP): one folder per company with uploaded originals + state.json.

Track A simplification (documented in DEVELOPMENT_ROADMAP.md): file-based, single tenant.
State changes are append-logged in the audit trail; answers and overrides keep history.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..calc.engine import Result
from ..pipeline import PipelineResult, run_folder

DATA_DIR = Path(os.environ.get("ESG_DATA_DIR", Path(__file__).resolve().parents[2] / "data"))
ALLOWED_EXT = {".pdf", ".jpg", ".jpeg", ".png", ".xls", ".xlsx", ".json"}
MAX_FILE = 20 * 1024 * 1024
MAGIC = {".pdf": [b"%PDF"], ".png": [b"\x89PNG"], ".jpg": [b"\xff\xd8"], ".jpeg": [b"\xff\xd8"],
         ".xlsx": [b"PK"], ".xls": [b"\xd0\xcf\x11\xe0", b"PK"], ".json": [b"{", b"\xef\xbb\xbf{"]}
_lock = threading.Lock()
_cache: dict[str, tuple[str, PipelineResult]] = {}


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _safe_rel(name: str) -> str:
    parts = [p for p in re.split(r"[\\/]+", name) if p not in ("", ".", "..")]
    return "/".join(re.sub(r"[^\w.\- áéíóöőúüűÁÉÍÓÖŐÚÜŰ]", "_", p) for p in parts)


@dataclass
class Workspace:
    id: str

    @property
    def root(self) -> Path:
        return DATA_DIR / "workspaces" / self.id

    @property
    def docs(self) -> Path:
        return self.root / "docs"

    @property
    def state_file(self) -> Path:
        return self.root / "state.json"

    # ---------------------------------------------------------------- state
    def state(self) -> dict[str, Any]:
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def save(self, st: dict[str, Any]) -> None:
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(self.state_file)

    def audit(self, st: dict[str, Any], action: str, detail: dict[str, Any], actor: str = "felhasználó") -> None:
        st.setdefault("audit", []).append({"at": now(), "actor": actor, "action": action, **detail})

    # ---------------------------------------------------------------- uploads
    def add_upload(self, filename: str, data: bytes) -> list[str]:
        """Store an uploaded file (or every member of a ZIP). Returns stored relative paths or raises ValueError."""
        stored: list[str] = []
        if filename.lower().endswith(".zip"):
            with zipfile.ZipFile(__import__("io").BytesIO(data)) as z:
                total = 0
                for info in z.infolist():
                    if info.is_dir():
                        continue
                    total += info.file_size
                    if info.file_size > MAX_FILE or total > 200 * MAX_FILE:
                        raise ValueError(f"Túl nagy fájl a ZIP-ben: {info.filename}")
                    rel = _safe_rel(info.filename)
                    # strip a single common top folder (e.g. 04_PapirPont_Nyomda_Kft/…)
                    stored += self._store(rel, z.read(info))
            return self._strip_common_prefix(stored)
        return self._store(_safe_rel(filename), data)

    def _store(self, rel: str, data: bytes) -> list[str]:
        ext = Path(rel).suffix.lower()
        if ext not in ALLOWED_EXT and not rel.endswith(".md"):
            return []
        if ext in MAGIC and not any(data.startswith(m) for m in MAGIC[ext]):
            raise ValueError(f"A fájl tartalma nem felel meg a kiterjesztésnek: {rel}")
        if len(data) > MAX_FILE:
            raise ValueError(f"Túl nagy fájl (max. 20 MB): {rel}")
        dest = self.docs / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return [rel]

    def _strip_common_prefix(self, rels: list[str]) -> list[str]:
        tops = {r.split("/")[0] for r in rels if "/" in r}
        if len(tops) == 1 and all("/" in r for r in rels):
            top = tops.pop()
            src = self.docs / top
            for p in list(src.iterdir()):
                target = self.docs / p.name
                if target.exists():
                    if target.is_dir():
                        shutil.copytree(p, target, dirs_exist_ok=True)
                        shutil.rmtree(p)
                    else:
                        p.replace(target)
                else:
                    p.replace(target)
            shutil.rmtree(src, ignore_errors=True)
            return [r.split("/", 1)[1] for r in rels]
        return rels

    # ---------------------------------------------------------------- calculation
    def _fingerprint(self, st: dict[str, Any]) -> str:
        files = sorted((str(p.relative_to(self.docs)), p.stat().st_mtime_ns, p.stat().st_size) for p in self.docs.rglob("*") if p.is_file())
        return json.dumps([files, st.get("answers", {})], sort_keys=True, default=str)

    def answers(self, st: dict[str, Any]) -> dict[str, Any]:
        return {k: v["value"] for k, v in st.get("answers", {}).items()}

    def result(self) -> PipelineResult:
        st = self.state()
        fp = self._fingerprint(st)
        with _lock:
            hit = _cache.get(self.id)
            if hit and hit[0] == fp:
                res = hit[1]
            else:
                res = run_folder(self.docs, self.answers(st), self.docs.parent / "cache")
                _cache[self.id] = (fp, res)
                self._save_summary(res)
        return res

    def _save_summary(self, res: PipelineResult) -> None:
        """Key figures for the multi-client (advisor) list on the home page."""
        try:
            r = res.output.results
            def val(fid):
                x = r.get(fid)
                return None if x is None or x.origin == "missing" else str(x.value)
            summary = {"G03": val("G03"), "E08": val("E08"), "E11": val("E11"), "M01": val("M01"),
                       "questions": len(res.output.questions), "findings": len(res.output.findings), "at": now()}
            (self.root / "summary.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
        except Exception:  # summary is cosmetic; never break the pipeline
            pass

    def effective(self, res: PipelineResult) -> dict[str, Result]:
        """Engine results with manual overrides and approvals applied (never mutating the engine output)."""
        st = self.state()
        out: dict[str, Result] = {}
        for fid, r in res.output.results.items():
            ov = st.get("overrides", {}).get(fid)
            if ov:
                r = Result(fid, Decimal(str(ov["value"])) if not isinstance(ov["value"], bool) else ov["value"],
                           f"KÉZI JAVÍTÁS ({ov['reason']}); számított érték: {r.value}", r.inputs, "manual", r.factors, "needs_review")
            if fid in st.get("approvals", {}):
                r = Result(r.field, r.value, r.formula, r.inputs, r.origin, r.factors, "approved")
            out[fid] = r
        return out


def create_workspace(name: str, ceg: str) -> Workspace:
    ws = Workspace(uuid.uuid4().hex[:12])
    ws.docs.mkdir(parents=True)
    st = {"id": ws.id, "name": name, "ceg": ceg, "created": now(), "answers": {}, "answer_history": [],
          "overrides": {}, "approvals": {}, "audit": []}
    ws.audit(st, "létrehozás", {"name": name, "ceg": ceg})
    ws.save(st)
    return ws


def list_workspaces() -> list[dict[str, Any]]:
    root = DATA_DIR / "workspaces"
    if not root.exists():
        return []
    out = []
    for d in sorted(root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        f = d / "state.json"
        if f.exists():
            st = json.loads(f.read_text(encoding="utf-8"))
            sf = d / "summary.json"
            st["summary"] = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
            out.append(st)
    return out


def delete_workspace(wid: str) -> None:
    """Remove a company's workspace (uploaded documents, answers, log) for good."""
    ws = get_workspace(wid)
    with _lock:
        _cache.pop(ws.id, None)
    shutil.rmtree(ws.root)


def get_workspace(wid: str) -> Workspace:
    if not re.fullmatch(r"[0-9a-f]{12}", wid):
        raise KeyError(wid)
    ws = Workspace(wid)
    if not ws.state_file.exists():
        raise KeyError(wid)
    return ws

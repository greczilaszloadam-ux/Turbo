"""Builds the fictional stress-test company 05 ("Teszt Ötös Kft.") from sample company 01.

Every number is identical to company 01, so the expected answer is 01's official
reference (with "ceg": "05"). What changes is the wording: energy carriers, labels,
document titles, folder and file names use synonyms, to stress the extractors.
Usage: python tools/make_tesztceg_05.py <01 folder> <01 reference json> <out dir>
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

TEXT = [  # (original, synonym) – applied in order
    ("Kovászos Kenyér Kft.", "Teszt Ötös Kft."),
    ("Villamosenergia-számla", "Áramszámla"),
    ("Villamos energia díj", "Áramdíj (hatásos energia)"),
    ("Elszámolt fogyasztás", "Felhasznált mennyiség"),
    ("Helyesbítő számla (földgáz)", "Számlát módosító okirat (vezetékes gáz)"),
    ("Helyesbített számla", "Módosított számla"),
    ("Helyes mennyiség", "Javított mennyiség"),
    ("Földgázszámla", "Vezetékes gáz számla"),
    ("Elfogyasztott gázmennyiség", "Felhasznált gáztérfogat"),
    ("Elszámolt energia", "Számlázott energia"),
    ("Földgáz energiadíj", "Gázenergia-díj"),
    ("Víz- és csatornaszolgáltatási számla", "Víziközmű-szolgáltatási számla"),
    ("Vízfogyasztás", "Szolgáltatott ivóvíz"),
    ("Üzemanyagkártya havi tranzakciós kivonat", "Flottakártya havi tankolási kivonat"),
    ("Tranzakciók száma", "Tételek száma"),
    ("Gázolaj", "Diesel"),
    ("Benzin 95", "ESZ-95"),
]
PATH = [
    ("villamos_energia", "aram"), ("foldgaz_HELYESBITO_szamla", "gaz_modosito_okirat"),
    ("foldgaz", "gaz"), ("viz_csatorna_szamla", "vizmu_szamla"), ("/viz/", "/vizmu/"),
    ("uzemanyagkartya_kivonat", "flottakartya"), ("uzemanyag", "tankolas"),
    ("_szamla.pdf", ".pdf"),
]
FONT = next(p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf") if Path(p).exists())


def syn(s: str, table) -> str:
    for a, b in table:
        s = s.replace(a, b)
    return s


def rewrite_pdf(src: Path, dst: Path) -> None:
    pdfmetrics.registerFont(TTFont("T", FONT))
    c = canvas.Canvas(str(dst), pagesize=A4)
    for page in pymupdf.open(src):
        y = 800
        c.setFont("T", 9)
        for line in page.get_text().splitlines():
            if y < 40:
                c.showPage(); c.setFont("T", 9); y = 800
            c.drawString(40, y, syn(line, TEXT)); y -= 12
        c.showPage()
    c.save()


def main(src: Path, ref: Path, out: Path) -> None:
    co = out / "05_Teszt_Otos_Kft"
    if co.exists():
        shutil.rmtree(co)
    for f in sorted(src.rglob("*")):
        if not f.is_file():
            continue
        rel = "/" + f.relative_to(src).as_posix()
        dst = co / syn(rel, PATH).lstrip("/")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if f.suffix == ".pdf":
            rewrite_pdf(f, dst)
        elif f.suffix in (".json", ".md"):
            dst.write_text(syn(f.read_text(encoding="utf-8"), TEXT[:1]), encoding="utf-8")
        else:
            shutil.copy(f, dst)
    r = json.loads(ref.read_text(encoding="utf-8"))
    r["ceg"] = "01"  # MKIK-ESG-2026 accepts only 01–04
    (out / "05_Teszt_Otos_Kft_referencia.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))

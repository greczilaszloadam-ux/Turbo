"""Missing-data question catalogue (Hungarian, plain language).

A question is asked only when its indicator cannot be derived from the uploaded documents.
Answers are stored as structured data with source=manual (see web/store.py).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Question:
    key: str  # = MKIK field id it fills
    text: str
    help: str
    answer_type: str  # bool | int | money
    section: str


CATALOGUE: tuple[Question, ...] = (
    Question("P01", "Van a cégnek írásos környezetvédelmi szabályzata vagy politikája?", "Bármilyen írásban rögzített környezetvédelmi elv vagy szabály számít.", "bool", "Szabályzatok"),
    Question("P02", "Van tanúsított környezetirányítási rendszerük (pl. ISO 14001)?", "Csak érvényes tanúsítvány számít; az ISO 9001 nem ilyen.", "bool", "Szabályzatok"),
    Question("P03", "Van írásos munkavédelmi szabályzatuk?", "", "bool", "Szabályzatok"),
    Question("P04", "Van etikai kódexük vagy korrupcióellenes szabályzatuk?", "", "bool", "Szabályzatok"),
    Question("P05", "Működtetnek visszaélés-bejelentési rendszert?", "Pl. névtelen bejelentő csatorna. 50 fő alatt nem kötelező.", "bool", "Szabályzatok"),
    Question("P06", "Van beszállítói magatartási kódexük?", "Olyan dokumentum, amely a beszállítóktól elvárt magatartást rögzíti.", "bool", "Szabályzatok"),
    Question("T03", "Van telephelyük védett természeti terület (pl. Natura 2000) közelében, 1 km-en belül?", "Ha bizonytalan, a természetvédelmi térképen (termeszetvedelem.hu) ellenőrizhető.", "bool", "Telephely"),
    Question("C01", "Hány alkalommal ítélték el a céget korrupció vagy vesztegetés miatt 2025-ben?", "Ha egyszer sem, írjon 0-t.", "int", "Irányítás"),
    Question("C02", "Mekkora összegű bírságot szabtak ki korrupció vagy vesztegetés miatt 2025-ben (Ft)?", "Ha nem volt bírság, írjon 0-t.", "money", "Irányítás"),
    Question("B4", "Jogszabály kötelezi-e Önöket légszennyezőanyag-kibocsátás jelentésére (pl. LAIR / E-PRTR)?", "VSME B4: csak akkor kell jelenteni, ha jogszabály már előírja.", "bool", "Kiegészítő (nem kötelező)"),
    Question("WSTRESS", "Vízhiányos (vízstresszes) területen működik a cég?", "VSME B6: ha igen, a vízfogyasztást is közölni kell.", "bool", "Kiegészítő (nem kötelező)"),
    Question("CERTS", "Milyen egyéb tanúsítványaik vannak (pl. ISO 9001, IFS)?", "VSME B1. Szabad szöveg, üresen is hagyható.", "text", "Kiegészítő (nem kötelező)"),
    Question("PLANS", "Milyen fenntarthatósági lépéseket terveznek a következő években?", "VSME B2. Szabad szöveg, üresen is hagyható.", "text", "Kiegészítő (nem kötelező)"),
    Question("ZOLDARAM", "A villamosenergia-számlák zöldáramot (származási garanciával igazolt megújuló villamos energiát) említenek. 2025-ben hány kWh volt ilyen?", "A származási garanciáról szóló igazolás vagy a szerződés szerint. Ha az egész vásárolt áram zöld volt, írja be a teljes éves kWh-t; ha egyáltalán nem, írjon 0-t.", "int", "Energia"),
    Question("T01", "Mekkora a telephely(ek) teljes területe (m²)?", "Csak akkor kérdezzük, ha a cégadatokból nem derül ki.", "int", "Telephely"),
    Question("T02", "Ebből mekkora a beépített vagy burkolt terület (m²)?", "Épületek, utak, parkolók, betonozott udvar.", "int", "Telephely"),
)

BY_KEY = {q.key: q for q in CATALOGUE}


OPTIONAL = {"B4", "WSTRESS", "CERTS", "PLANS"}


def parse_answer(q: Question, raw: str) -> bool | int | str:
    if q.answer_type == "text":
        return (raw or "").strip()[:2000]
    raw = (raw or "").strip().lower()
    if q.answer_type == "bool":
        if raw in ("igen", "true", "1", "i"):
            return True
        if raw in ("nem", "false", "0", "n"):
            return False
        raise ValueError("Kérjük, válasszon: igen vagy nem.")
    cleaned = raw.replace(" ", "").replace(" ", "").replace("ft", "")
    if not cleaned.lstrip("-").isdigit():
        raise ValueError("Kérjük, egész számot adjon meg.")
    v = int(cleaned)
    if v < 0:
        raise ValueError("Negatív szám nem adható meg.")
    return v

# MKIK ESG-asszisztens · ami az API-hoz kell

Forrás: https://github.com/ekantor/mkik-esg-asszisztens (main, 2026-12-11). Python 3.11+ / Flask 3.1 POC, gunicorn alatt 1 worker × 8 szál, port 8501. Adatbázis nincs, a vázlatok egy ideiglenes mappában élnek 2 óráig.

## 1. Végpontok

Két Flask-modul: `poc/app.py` (egydokumentumos értelmezés) és `poc/company_web.py` (Blueprint, cégszintű folyamat).

| Metódus | Útvonal | Mire való | Bemenet | Kimenet |
|---|---|---|---|---|
| GET | `/` | Cégszintű felület (HTML) | – | `company.html` |
| GET | `/dokumentum` | Egydokumentumos felület (HTML) | – | `index.html` |
| POST | `/interpret` | Egy dokumentum MI-értelmezése | multipart: `document` (fájl) vagy `sample` (`aram`/`foldgaz`/`szkennelt`/`excel`); fejléc `X-MKIK-Interpret: 1` | JSON: `filename, model, usage{prompt_tokens, completion_tokens}, result, sources, source_images{hely: base64 JPEG}` |
| POST | `/company/import` | Teljes cégcsomag feldolgozása | multipart: `docs[]` (több fájl és/vagy ZIP), `ai=on` (MI be), `sample=yes` + `cid` (beépített minta); fejléc `X-MKIK: 1`. `Accept: application/x-ndjson` esetén streamel | NDJSON események vagy egyetlen JSON (lásd 3.) |
| GET | `/company/source/<token>/<index>` | Feltöltött eredeti fájl letöltése | token 32 hex, index 1-től | fájl (attachment) |
| GET | `/company/source/<token>/<index>/page/<page>` | Szkennelt oldal képe (csak üzemanyag-ellenőrzéshez) | – | `image/jpeg` |
| GET | `/company/method/<kind>` | Módszertan / tényezők | `kind` = `rules` vagy `factors` | text/plain |
| POST | `/company/preview` | 54 mező újraszámolása válaszokkal, export nélkül | JSON (lásd 4.) | JSON: `values, exact, sources, dependencies, required[]` |
| POST | `/company/export` | Végső export | JSON (lásd 4.) + `format`: `json` / `zip` / null | `.json` vagy `.zip` (kimenet.json, jelentes.pdf, kerdoiv.pdf, vsme_alapmodul.xlsx) |

Hibák mindenhol `{"error": "<magyar szöveg>"}`: 400 rossz bemenet, 413 80 MB fölött, 502 modellhiba.

## 2. Bemeneti korlátok

- Fájltípusok: `.pdf .xlsx .json .png .jpg .jpeg .xml` (NAV Online Számla 3.0 XML is, base64 `invoiceData` is), plusz `.zip`.
- Fájlonként 8 MB, kérésenként 80 MB, ZIP-ben max 1000 fájl. PDF max 6 oldal; Excel max 2000 sor, 60 oszlop, 40 000 cella.
- PDF-oldal: ha a szöveg < 100 karakter, képként rendereli (szkennelt).
- A `referencia` nevű fájlokat és a tulajdonosi válaszlapot kihagyja.

## 3. Import eseményfolyam (`/company/import`)

```
{"type":"progress","index":1,"count":45,"filename":"..."}
{"type":"finalizing","count":45}
{"type":"result","draft":{...}}   vagy   {"type":"error","error":"..."}
```

`draft` mezői: `token, count, company_id, company_source, defaults{fields, green, revenue}, values{mezőkód: érték}, warnings[], documents[], fuel_checks[{status: match|mismatch|missing, message, quote, page}], report_questions{kulcs: kérdés}, revenue_source, sources{mezőkód: forrásszöveg}, flags[anomáliakódok], evidence{kód: [bizonyíték]}, revenue, fields[mezőleírások]`.

A szerveren tárolt teljes vázlat (`Company.finish()`) ezen felül: `ceg, ertekek, forrasok, anomaliak, raw, lpg_liters, profile`.

## 4. Preview / export kérés

```json
{
  "token": "32 hex",
  "company_id": "01",
  "answers": {"M01": "12", "P01": true},
  "revenue": "245.3",
  "green": "0",
  "notes": {"B1": "...", "B2": "...", "jogi_forma": "Kft."},
  "confirmed": ["revenue", "C02", "M05"],
  "confirmed_anomalies": ["HIANYZO_SZAMLA", "HELYESBITO_SZAMLA"],
  "approved": true,
  "format": "zip",
  "previous": {"E01": 12.3}
}
```

Export szabályai: minden `required` mező legyen a `confirmed`-ben (mindig `revenue` és `C02`, plusz az alapértéken hagyott mezők és az üres `notes` kulcsok); `confirmed_anomalies` pontosan egyezzen a felismert anomáliákkal; `approved: true`; `notes` értéke max 1200 karakter; `answers` számított mezőt nem tartalmazhat.

## 5. Adatmodell: 54 mező

| Csoport | Mezők | Megjegyzés |
|---|---|---|
| Energia (B3) | E01–E11 | E01 hálózati áram, E02 saját napenergia, E03 földgáz, E04 távhő, E05 gázolaj, E06 benzin, E07 PB/LPG, mind MWh. **Számított:** E08 összes, E09 megújuló (E02 + zöldáram), E10, E11 % |
| ÜHG (B3) | G01–G04 | **Mind számított:** G01 Scope 1, G02 Scope 2, G03 összesen, G04 intenzitás (tCO2e / millió Ft árbevétel) |
| Víz (B6) | V01 | m³ |
| Telephely (B5) | T01–T03 | |
| Hulladék (B7) | H01–H07 | **Számított:** H07 = 100 × H04 / H01 |
| Munkavállalók (B8) | M01–M10 | **Számított:** M04 = 100 × M03 / M01 |
| Munkabiztonság (B9) | S01–S04 | **Számított:** S04 = 1 000 000 × S01 / S03 |
| Bérezés, képzés (B10) | J01–J06 | J01: 290 800 Ft-os minimálbérküszöb |
| Szabályzatok (B2) | P01–P06 | tulajdonosi válasz |
| Korrupció (B11) | C01–C02 | tulajdonosi válasz |

Számított mezők: `DERIVED = E08 E09 E10 E11 G01 G02 G03 G04 S04 H07 M04`. Tulajdonosi (dokumentumból nem derül ki): `P01–P06, T03, C01, C02`. Mezőtípusok: `logikai`, `egesz`, tizedes (a `tizedes` szerint kerekít, ROUND_HALF_UP). Függőségek: `DEPENDENCIES` a `company_web.py`-ban.

Exportált JSON (`finalize`): `{formatum, ceg, ertekek{54 mező}, anomaliak[], forrasok{}}`.

Anomáliakódok: `HIANYZO_SZAMLA, HELYESBITO_SZAMLA, IDOSZAK_ATNYULIK, KIUGRO_ERTEK, FLOTTA_VALTOZAS, MINIMALBER_ALATT, NEM_UZEMANYAG_TETEL, SZKENNELT_DOKUMENTUM, MERTEKEGYSEG_MJ, MERTEKEGYSEG_GJ, MERTEKEGYSEG_DARAB_KG, MERTEKEGYSEG_TONNA`.

Átváltások: MJ / 3600 = MWh, távhő 1 GJ = 277,78 kWh, egyéb GJ / 3,6, PB-palack 11,5 kg, gáz m³ × hőérték / 3,6.

## 6. MI-hívás (`poc/model.py`)

- OpenAI-kompatibilis **Chat Completions** (`POST {MODEL_BASE_URL}/chat/completions`), sima `urllib`, nincs SDK, redirect tiltva, timeout 100 s.
- Üzenet: system = magyar utasítás (`INSTRUCTIONS`), user = kinyert szöveg (oldal/cella azonosítóval) + képek `image_url` data URL-ként.
- `response_format`: `json_schema` (strict, név `esg_document`), `json_object` vagy séma a promptban. Token: 6000 (szöveg) / 12000 (kép). OpenAI-nál `store: false`, GPT-6-nál `reasoning_effort: low`.
- Válaszséma: `tipus` (aram/foldgaz/tavho/viz/uzemanyag/napelem/egyeb), `bizonylatszam`, `helyesbiti`, `idoszak`, `tetelek[{szerep, megnevezes, mennyiseg, egyseg, forrashely, idezet}]`, `ellenorizendo[]`. Képnél tételenként `egysegar_brutto_ft`, `sorosszeg_brutto_ft` is.
- `szerep` értékei: `elszamolt_fogyasztas, eredeti_fogyasztas, helyesbitesi_kulonbozet, nyito_meroallas, zaro_meroallas, uzemanyag_tetel, nem_uzemanyag_tetel, termeles, helyben_felhasznalt, betaplalas, egyeb_mennyiseg`.
- Küldés előtt kitakarás: adószám, bankszámla, IBAN, e-mail, telefon, Vevő/Név sorok (`MODEL_REDACT=0` kikapcsolja).
- Az MI csak ismeretlen szerkezetű vagy szkennelt dokumentumra fut, és csak ha `ai=on`. Az ismert számlákat és táblákat regex/szabály dolgozza fel (`company.py`).

## 7. Környezeti változók

| Változó | Alapérték | Szerep |
|---|---|---|
| `OPENAI_API_KEY` | – | OpenAI kulcs (vagy `.env.local`, `sk-...` formátum) |
| `MODEL_API_KEY` | – | Más szolgáltató kulcsa |
| `MODEL_ID` | `gpt-6-luna` | Modell |
| `MODEL_BASE_URL` | `https://api.openai.com/v1` | Kulccsal csak HTTPS (kivéve localhost) |
| `MODEL_OUTPUT` | `json_schema` | `json_schema` / `json_object` / `prompt` |
| `MODEL_REASONING_EFFORT` | GPT-6-nál `low` | Üres érték kihagyja |
| `MODEL_TOKEN_PARAMETER` | OpenAI: `max_completion_tokens`, más: `max_tokens` | |
| `MODEL_REDACT` | `1` | `0` = nincs kitakarás |
| `SAMPLE_DIR` | csomag `mintacegek` mappája | Mintacégek |
| `KERDOIV_SABLON` | `poc/kerdoiv_megfeleltetes.json` | Kérdőív (K01–K22 → mező) |

## 8. Külső függőségek és fájlok

- Python: `Flask 3.1.2, openpyxl 3.1.5, pypdfium2 4.30.0, Pillow 11.3.0, reportlab 4.4.5, gunicorn 23.0.0`.
- **Szervezői versenycsomag** (`scripts/versenycsomag.py`, letöltés `hackx.hu`, SHA-256 ellenőrzés). Ebből jön futáskor: `kimeneti_formatum/mezok.json` (mezőkatalógus, cégek, anomáliakódok), `tamogato_anyagok/emisszios_tenyezok_verseny_konvencio.json` (tényezők), `tamogato_anyagok/esg_kerdoiv_verseny_valtozat.json` (kérdések), `modszertan.md`, `mintacegek/`. Nélküle az app el sem indul. A repóban nincs benne, és innen nem tudtam letölteni (a hálózat nem engedi a hackx.hu-t), ezért a mezők pontos nevei és mértékegységei a 5. pontban a kódból vannak kikövetkeztetve.
- Kimenetkészítők: `reports.py` (`report_pdf`, `questionnaire_pdf`, DejaVu fontok), `vsme_export.py` (`vsme_xlsx`, B1–B11).

## 9. Amire figyelni kell, ha önálló API lesz belőle

- **Nincs hitelesítés.** Az `X-MKIK` / `X-MKIK-Interpret` fejléc csak CSRF-szerű védelem, nem auth.
- **Állapot memóriában/ideiglenes mappában**, ezért csak 1 worker mehet. Több példányhoz közös tár kell (pl. DB + objektumtár a `token` alá).
- A token a vázlathoz és a forrásfájlokhoz is hozzáférést ad, tulajdonoshoz nincs kötve.
- Hosszú szinkron kérések (timeout 900 s). API-ként érdemes job-alapra tenni: `POST /imports` → `job_id`, majd eseményfolyam vagy polling.
- A szabályalapú feldolgozás a 3 mintacégre van hangolva; új formátumnál az MI-ág viszi.
- Javasolt REST-felosztás: `POST /imports`, `GET /imports/{id}` (draft), `GET /imports/{id}/documents/{n}`, `POST /imports/{id}/preview`, `POST /imports/{id}/export?format=json|zip`, `POST /documents/interpret`, `GET /meta/fields`, `GET /meta/factors`.

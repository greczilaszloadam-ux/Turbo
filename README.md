# ESG-jelentés asszisztens KKV-knak · ESG Intelligence Platform

Magyar nyelvű webalkalmazás, amely egy kisvállalkozás számláiból és nyilvántartásaiból félautomatikusan elkészíti a **VSME alapmodul** szerinti jelentést, a **beszállítói ESG-kérdőívet** és az **MKIK-ESG-2026** gépi beadandó fájlt – úgy, hogy minden szám visszavezethető a forrásdokumentumra és a képletre.

> Az eszköz mesterséges intelligenciát alkalmaz (OCR, opcionális nyelvi modell). A kimenet nem szakértői tanácsadás, nem hitelesített. A számokat determinisztikus számítómotor állítja elő; nyelvi modell nem számol, és emissziós tényezőt nem talál ki.

## Indítás (egy parancs)

```bash
docker compose up --build
# majd: http://localhost:8000
```
**Docker nélkül (Windows):** telepítsd a Pythont (python.org, „Add to PATH”), majd kattints duplán a `run_windows.bat` fájlra (másik porton: `set PORT=8001` előtte). A fekete ablakot hagyd nyitva, bezárva a program leáll. Szkennelt dokumentumokhoz Tesseract kell magyar nyelvvel (UB Mannheim telepítő); ha a WeasyPrint nem tölthető be, a jelentés nyomtatható HTML-ként nyílik meg (Ctrl+P → PDF).

Helyi nyílt nyelvi modellel (opcionális): `LLM_PROVIDER=ollama LLM_MODEL=llama3.1 docker compose --profile llm up --build`

## AI-beállítások (⚙️ Beállítások)

- **Motor:** legördülő lista (OpenAI, Claude, Gemini) + **＋ Hozzáadás** saját OpenAI-kompatibilis motorhoz (Mistral, Azure OpenAI, Ollama…).
- **⚙ Setup:** API-kulcs rejtett mezőben (az oldal soha nem mutatja vissza), haladó végpontcím.
- **Modell:** ajánlott lista, kulccsal a szolgáltató élő listája, vagy „Egyéb (saját név)”.
- **Adatok helye** automatikusan a végpont címéből: *Helyi gép* / *EU-n belül* / *EU-n kívül*.
- **Szkennelt dokumentum:** először mindig a helyi OCR (Tesseract, magyar) olvas, és minden sort ellenőriz (mennyiség × egységár = összeg). Az AI-t csak akkor hívja, ha egy sor nem stimmel; ekkor az AI a képből olvas, és az olvasata csak akkor kerül be, ha több sora megy át az ellenőrzésen. Bekapcsolt AI-nál a bizonytalan oldalak képe a szolgáltatóhoz kerül, és a hívás költséggel járhat.
- **Gyorsítótár:** a már kiolvasott fájlokat a program megjegyzi (munkaterület `cache` mappája), új feltöltés vagy megválaszolt kérdés után csak az új fájlt olvassa; a fájlok párhuzamosan futnak.

## Használat
1. **Új cég** → cégnév, azonosító (04), a cég mappája ZIP-ben (vagy a fájlok egyenként).
2. **Kérdések** → csak arra kérdez rá, ami a dokumentumokból nem derül ki (szabályzatok, védett terület, korrupciós ügyek…).
3. **Mutatók** → mind az 54 mutató; kattintásra képlet, tényező, forrásdokumentum oldalszámmal és a kiolvasott szöveggel. Jóváhagyás, indokolt kézi javítás, napló.
4. **Jelentések** → VSME PDF, kérdőív (PDF/Excel), MKIK JSON/CSV.

Parancssorból is futtatható (pl. a rejtett cégre):
```bash
cd backend
python -m app.cli /ut/a/04_ceg_mappa --ceg 04 --answers valaszok.json --out kimenet.json
python vendor/ellenorzo.py kimenet.json          # hivatalos formátum-ellenőrző
```
`valaszok.json` példa: `{"T03": false, "C01": 0, "C02": 0, "P01": true, "P02": false, "P03": true, "P04": true, "P05": false, "P06": false}`

**Használati útmutató:** [docs/HASZNALATI_UTMUTATO.pdf](docs/HASZNALATI_UTMUTATO.pdf), az appban a fejlécben is letölthető (mindig a legfrissebb változat). Egy nehezen olvasható próbadokumentum: [docs/minta_06](docs/minta_06/README.md).

## Bónuszfunkciók

- **Fejlesztési javaslatok** (💡 Javaslatok fül): szabályalapú, determinisztikus ötletek; mindegyik megmutatja, melyik mutató váltotta ki (pl. „megújuló arány 0,0 % (E11)”). Megtakarítást nem becsül, pályázatot nem talál ki.
- **Tanácsadói nézet több ügyfélhez**: a kezdőlapon minden feldolgozott cég egy táblában, a Scope 1+2, energia, megújuló arány, létszám és a nyitott teendők oszlopaival.
- **Beszállítói kérdőív** PDF-ben és Excelben (MKIK K01–K22 sablon), a mutatókból kitöltve.

## Tesztek
```bash
cd backend && pip install -r requirements.txt && python -m pytest -q
```
A `tests/test_reference_companies.py` a három mintacégre a teljes folyamatot lefuttatja, és a hivatalos `ellenorzo.py` összevetési szabályával ellenőrzi: **54/54 mező és az összes anomáliakód egyezik mindhárom cégnél.** OCR-hez Tesseract + magyar nyelvi csomag kell (`apt install tesseract-ocr tesseract-ocr-hun`), PDF-hez Pango (a Docker-kép tartalmazza).

---

## Architecture (English)

Modular monolith, see `docs/ARCHITECTURE.md`.

```
backend/app/
  extract/   rule-based parsers (PyMuPDF text layer, openpyxl), local OCR (Tesseract hun) with
             quantity × unit price = amount cross-check, provenance on every record
  calc/      deterministic engine (Decimal, no I/O, no LLM); factors + methodology vendored and SHA-256 pinned
  export/    MKIK-ESG-2026 field registry (checked against official mezok.json), JSON/CSV, validation
  questions.py, questionnaire/ (configurable JSON template K01–K22), reports/ (Jinja2 → WeasyPrint PDF)
  llm.py     optional provider (none | ollama | openai_compatible | anthropic); suggestions only, never calculated
  web/       FastAPI + server-rendered Hungarian UI, file-based workspace store with append-only audit log
docs/        requirements, architecture, DB, API, methodology, traceability, test strategy, roadmap, open questions
```

### Data protection
- Default `LLM_PROVIDER=none` and AI reading off: nothing leaves the machine (rule parsers + local OCR).
- Scanned pages: Tesseract first; only if a row fails the quantity × price = amount check is the image sent to the configured AI engine (settings page), and its reading is used only if more rows pass the same check.
- With an external provider the UI shows a permanent banner that document text goes to a third party (or EU provider if `LLM_DATA_LOCATION=eu`).
- LLM output is stored only as a reviewable suggestion; it never enters the calculation.
- Uploads: extension + magic-byte check, 20 MB limit, ZIP path sanitisation, served only through the app.
- The simulated owner-answers file (`tulajdonosi_valaszok.md`) is deliberately not read; answers are typed in the dialogue.

### Known MVP limitations (Track A, see `docs/DEVELOPMENT_ROADMAP.md`)
Single tenant, no login, file-based store instead of PostgreSQL, server-rendered UI instead of Next.js, no bounding boxes (page + source line instead). Emission factors are the competition convention, **not official national factors**.

## Licenc
MIT – a szerzői jog a Magyar Kereskedelmi és Iparkamaráé (a verseny szabályai szerint).

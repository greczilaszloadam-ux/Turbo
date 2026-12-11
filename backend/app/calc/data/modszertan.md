# Számítási módszertan – a hackaton egységes konvenciói (1. feladat)

> Ezek a szabályok azért kellenek, hogy minden csapat ugyanazt a „helyes” eredményt kapja, és a pontozás automatizálható legyen.
> Nem helyettesítik a hivatalos VSME-útmutatót vagy a jogszabályokat.

## Általános
- Tárgyév: **2025. január 1. – december 31.** Ami más időszakra esik, az nem számít bele. Ha egy számla átnyúlik a tárgyéven, a mennyiséget **a napok arányában** kell megosztani.
- Helyesbítő számlánál a **helyesbített** mennyiség érvényes; az eredeti és a helyesbítő számla nem adható össze.
- Hiányzó havi számlánál a mennyiség a szomszédos számlák mérőállásaiból pótolható. Ha erre nincs mód, a hiányt jelezni kell a felhasználónak.
- **Kerekítés: közbenső értéket soha nem kerekítünk.** A dokumentumokban szereplő értékeket úgy használjuk, ahogy vannak; csak a beadott végeredmény kerekedik, a kimeneti formátumban mezőnként megadott tizedesjegyre (fél felfelé). A rendszer ezen a pontosságon **egzakt egyezést** vizsgál: a beküldött érték akkor helyes, ha legfeljebb fél egységgel tér el a pontos értéktől a megadott tizedesjegyen (azaz a helyesen kerekített érték – holtversenynél mindkét irány elfogadott).

## Energia (VSME B3)
- Villamos energia: a hálózatból vételezett kWh a számlák szerint; a saját napelemes termelésből csak a **helyben felhasznált** rész számít (a hálózatba betáplált nem).
- Földgáz: a számlán elszámolt energiamennyiség (kWh). Ha a számla MJ-ban számol: kWh = MJ / 3,6. Ha csak m³ és hőérték van: kWh = m³ × hőérték (MJ/m³) / 3,6.
- Távhő: 1 GJ = 277,78 kWh.
- Üzemanyagok: liter × energiatartalom (lásd `emisszios_tenyezok_verseny_konvencio.json`). PB-gáz palack: darab × 11,5 kg, a kg-alapú tényezővel.
- **Nem üzemanyag** (nem számít bele): AdBlue, autómosás, ablakmosó folyadék és egyéb bolti tételek.
- Megújuló energia: a saját napelemes felhasználás, valamint a származási garanciával igazoltan megújuló forrásból vásárolt villamos energia.

## Üvegházhatású gázok (VSME B3)
- Scope 1: földgáz, gázolaj, benzin, LPG/PB-gáz elégetése a cég saját vagy lízingelt eszközeiben.
- Scope 2 (**helyalapú**): hálózati villamos energia és távhő. A helyalapú számításnál a zöldáram-szerződés NEM csökkenti a kibocsátást (a piaci alapú érték nem kötelező, és nem pontozzuk).
- Intenzitás: (Scope 1 + Scope 2) tCO2e / nettó árbevétel (millió Ft).

## Víz (B6) és hulladék (B7)
- Vízkivétel: a víziközmű-számlák vízfogyasztása (m³).
- Hulladék: az átadási igazolások mennyisége tonnában. Veszélyes = a hulladékkód csillaggal (*) jelölt.
- Újrahasznosított = R2–R11 kezelési kód; energetikai hasznosítás = R1; ártalmatlanított = D kódok.

## Munkaerő (B8–B10)
- Létszám: a 2025.12.31-én munkaviszonyban állók (fő). Fluktuáció = kilépők száma / ((nyitó létszám 01.01. + záró létszám 12.31.) / 2) × 100.
- Munkabaleset: a nyilvántartásban szereplő, legalább 1 nap munkaképtelenséggel járó eset. A „csak elsősegély” bejegyzés esemény, nem baleset.
- Baleseti ráta = balesetek száma / ledolgozott órák × 1 000 000.
- Minimálbér-megfelelés: minden év végi munkavállaló alapbére ≥ 290 800 Ft × (heti óra / 40).
- Nemek közötti bérszakadék: (férfi átlagos órabér − női átlagos órabér) / férfi átlagos órabér × 100, ahol órabér = havi alapbér / (heti óra × 52 / 12); az év végi állománnyal számolva.
- Képzési órák: az év végi állomány átlaga nemenként.

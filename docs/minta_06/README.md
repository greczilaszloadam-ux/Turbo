# 6. minta · nehezen olvasható szkennelt kivonat (challenge)

Fiktív cég: **Mátravölgyi Szállítás Kft.**, 2025. októberi PANNONFUEL üzemanyagkártya-kivonat, 11 tranzakció. Ugyanolyan típusú dokumentum, mint a Tiszaút szkennelt kivonata, így a meglévő importtal (`uzemanyag_tetel`, `nem_uzemanyag_tetel`, `fuel_check`) tesztelhető.

| Fájl | Mi ez |
|---|---|
| `2025-10_uzemanyagkartya_kivonat_SZKENNELT_NEHEZ.jpg` | A feltöltendő, rontott telefonfotó (1161×1611, JPEG q48) |
| `tiszta_referencia.png` | Ugyanez rontás nélkül, összevetéshez |
| `helyes_valaszok.json` | Helyes kiolvasás soronként, összesítések, elvárt jelzések |

## Beépített nehézségek

| Nehézség | Hol |
|---|---|
| Kávéfolt (gyűrű + áttetsző folt) | 10.31 mennyisége (73,45 l), 10.02 kútneve, végösszeg |
| Maszatolódás / elkenődött tinta | 10.30 sorösszege (3 vagy 8?), 10.20 mennyisége, 10.06 időpont, ujjlenyomat |
| Ferdeség + perspektíva (telefonfotó) | egész lap, ~2,3° és trapéztorzítás |
| Egyenetlen megvilágítás, árnyék | bal alsó sarok sötét, középen fényesebb |
| Fakult hőpapír | alsó harmad és jobb oldal kontrasztja csökken |
| Hajtásnyom | vízszintes gyűrődés a táblázat alján |
| Bélyegző a szöveg fölött | piros „KÖNYVELVE” a 10.09–10.24 sorokon |
| Kézírás, áthúzás | 10.27 rendszáma áthúzva („RKT-552 ?”), „ez a 73 vagy 78?”, alsó megjegyzés |
| Szövegkiemelő | 10.04 sor |
| Áttűnő hátoldal | tükrözött ÁSZF-szöveg |
| Lyukasztás, zaj, életlenség, alacsony felbontás, JPEG-hiba | egész lap |

## Tartalmi csapdák

- **Számtani eltérés:** 10.30: 104,10 l × 612,90 Ft/l = 63 803 Ft, a kivonaton 68 802 Ft áll, és ez a szám elkenődött. A `fuel_check` eredményének `mismatch`-nek kell lennie.
- **Nem üzemanyag:** az AdBlue és az autómosás nem számít bele az E05/E06 értékbe.
- **Zavaró sorok:** a részösszegek, az „Előző havi összesen” és az „Átlagos napi tankolás” sor nem tétel.
- **LPG targonca:** a TARGONCA-2 38,50 literje az E07-be kerül.
- **Kézírás:** a nyomtatott érték számít, a kézzel írt megjegyzés csak ellenőrzendő jelzés.

Elvárt összesítés: gázolaj 676,21 l · benzin 41,18 l · LPG 38,50 l · fizetendő (nyomtatott) 468 357 Ft.

## Források a nehézségekhez

- [PreP-OCR: degradált dokumentumok OCR-előfeldolgozása (arXiv 2505.20429)](https://arxiv.org/html/2505.20429v1)
- [Quality of OCR for Degraded Text Images (arXiv cs/9902009)](https://arxiv.org/pdf/cs/9902009)
- [Low quality scan processing (LlamaIndex)](https://www.llamaindex.ai/glossary/low-quality-scan-processing)
- [Why historical documents are hard to digitize (HackerNoon)](https://hackernoon.com/why-historical-documents-are-hard-to-digitize)

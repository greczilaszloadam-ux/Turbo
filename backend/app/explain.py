"""Plain-Hungarian explanations of the anomaly codes for SME managers.

For each code: a short title, what it means, what the tool already did about it,
what the user should do (if anything), and a severity: "info" (handled, nothing
to do), "check" (handled, worth a look) or "action" (the user should act).
"""
from __future__ import annotations

EXPLAIN: dict[str, dict[str, str]] = {
    "HIANYZO_SZAMLA": {
        "title": "Hiányzik egy számla",
        "meaning": "Az egyik hónapról (vagy negyedévről) nem találtunk számlát, ezért ennyi fogyasztás kimaradna az éves összegből.",
        "done": "Ha a szomszédos számlákon szerepelnek a mérőóra-állások, a hiányzó időszak fogyasztását ezekből pótoltuk.",
        "todo": "Keresse meg a hiányzó számlát (pl. a szolgáltató ügyfélportálján), és töltse fel. Ha a mérőállásból nem lehetett pótolni, a számla nélkül az éves szám hiányos marad.",
        "level": "action",
    },
    "HELYESBITO_SZAMLA": {
        "title": "Helyesbítő számla",
        "meaning": "A szolgáltató egy korábbi számlát utólag kijavított.",
        "done": "Csak a helyesbített mennyiséget vettük figyelembe, az eredetit nem, így nincs dupla számolás.",
        "todo": "Nincs teendő.",
        "level": "info",
    },
    "IDOSZAK_ATNYULIK": {
        "title": "Évhatáron átnyúló számla",
        "meaning": "Egy számla időszaka részben az előző vagy a következő évre esik.",
        "done": "A fogyasztást a napok arányában osztottuk meg, csak a 2025-re eső rész számít.",
        "todo": "Nincs teendő.",
        "level": "info",
    },
    "KIUGRO_ERTEK": {
        "title": "Szokatlan havi érték",
        "meaning": "Egy hónap fogyasztása vagy termelése sokkal magasabb vagy alacsonyabb, mint az előző és a következő hónapé.",
        "done": "Az értéket változatlanul beszámítottuk, csak megjelöltük.",
        "todo": "Nézze meg, van-e rá magyarázat (pl. leállás, új gép, inverterhiba, téves mérőállás). Ha a számla hibás, kérjen helyesbítést a szolgáltatótól.",
        "level": "check",
    },
    "SZKENNELT_DOKUMENTUM": {
        "title": "Szkennelt (képként feltöltött) dokumentum",
        "meaning": "A dokumentumban nincs kereshető szöveg, ezért szövegfelismeréssel (OCR) olvastuk be.",
        "done": "Minden sornál ellenőriztük, hogy mennyiség × egységár = összeg. A bizonytalan sorokat lent külön listázzuk.",
        "todo": "Szúrópróbaszerűen vesse össze a lenti bizonytalan sorokat az eredeti dokumentummal. Ha teheti, kérje a kivonatot elektronikus (PDF) formában.",
        "level": "check",
    },
    "NEM_UZEMANYAG_TETEL": {
        "title": "Nem üzemanyag a tankolási kivonaton",
        "meaning": "Az üzemanyagkártya-kivonaton más vásárlás is szerepel (pl. AdBlue, autómosás).",
        "done": "Ezeket kihagytuk az energiafelhasználásból, mert nem üzemanyagok.",
        "todo": "Nincs teendő.",
        "level": "info",
    },
    "FLOTTA_VALTOZAS": {
        "title": "Év közben változott a járműpark",
        "meaning": "Olyan rendszámú jármű is tankolt, amely nincs az év végi flottalistán (pl. év közben eladták vagy lecserélték).",
        "done": "A tankolásait beszámítottuk, mert az üzemanyagot a cég vette és használta.",
        "todo": "Ellenőrizze, hogy a jármű valóban a cégé volt-e. Ha nem a cég használta, szóljon, mert akkor ki kell venni.",
        "level": "check",
    },
    "MERTEKEGYSEG_MJ": {
        "title": "Gáz MJ-ban számlázva",
        "meaning": "A gázszámla nem kWh-ban, hanem megajoule-ban (MJ) adja meg a fogyasztást.",
        "done": "Átváltottuk: kWh = MJ ÷ 3,6.",
        "todo": "Nincs teendő.",
        "level": "info",
    },
    "MERTEKEGYSEG_GJ": {
        "title": "Távhő GJ-ban számlázva",
        "meaning": "A távhőszámla gigajoule-ban (GJ) adja meg a hőmennyiséget.",
        "done": "Átváltottuk: 1 GJ = 277,78 kWh.",
        "todo": "Nincs teendő.",
        "level": "info",
    },
    "MERTEKEGYSEG_TONNA": {
        "title": "Vegyes mértékegység a hulladéknál",
        "meaning": "A hulladékátadási igazolásokon hol kilogramm, hol tonna szerepel.",
        "done": "Mindent tonnára számoltunk át, hogy összeadható legyen.",
        "todo": "Nincs teendő.",
        "level": "info",
    },
    "MERTEKEGYSEG_DARAB_KG": {
        "title": "PB-gáz palackban (darabban) számlázva",
        "meaning": "A számla nem kilogrammban, hanem palackszámban adja meg a gázt.",
        "done": "Átszámoltuk kilogrammra (palackonként 11,5 kg), majd energiára.",
        "todo": "Ha a cég nem 11,5 kg-os palackot használ, jelezze, mert akkor más szorzó kell.",
        "level": "check",
    },
    "MINIMALBER_ALATT": {
        "title": "Minimálbér alatti alapbér",
        "meaning": "A bérösszesítő szerint legalább egy munkavállaló alapbére (részmunkaidőnél arányosítva) a minimálbér alatt van.",
        "done": "A J01 mezőt („Minden munkavállaló legalább minimálbért kap”) ezért Nem-re állítottuk.",
        "todo": "Nézze át a bérszámfejtést: lehet adatrögzítési hiba (pl. rossz munkaidő), vagy valódi elmaradás, amelyet a bérszámfejtővel rendezni kell.",
        "level": "action",
    },
}

LEVEL_HU = {"action": "Teendő van", "check": "Érdemes megnézni", "info": "Rendezve, nincs teendő"}
LEVEL_ORDER = {"action": 0, "check": 1, "info": 2}


def explain(code: str) -> dict[str, str]:
    return EXPLAIN.get(code, {"title": code, "meaning": "", "done": "", "todo": "", "level": "check"})

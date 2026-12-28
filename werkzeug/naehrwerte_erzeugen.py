"""Erzeugt app/naehrwerte.py aus dem npm-Paket @thereforejs/foods (Auszug aus dem BLS 4.0).

Aufruf: python3 werkzeug/naehrwerte_erzeugen.py <Ordner des entpackten Pakets>
"""
import re
import sys
from pathlib import Path

# Artikel: (BLS-Code oder Mischung, essbare Gramm je Einheit). Bei g und ml ist das der essbare Anteil.
MAP = {
    "kartoffeln": ("K110100", .85), "zwiebeln": ("G480100", .9), "knoblauch": ("G490100", 40), "moehren": ("G620100", .85),
    "suppengruen": ("G093100", 400), "zucchini": ("G582100", 230), "kuerbis": ("G581000", 850), "paprika": ("G543100", 130),
    "gurke": ("G520100", 380), "tomaten": ("G561100", .95), "champignons": ("K701100", .97), "lauch": ("G470100", 150),
    "blumenkohl": ("G311100", 600), "weisskohl": ("G342100", 1000), "spargel": ("G450100", .75), "salat": ("G105100", 180),
    "zitrone": ("F601600", 40), "bananen": ("F503100", .65), "aepfel": ("F110100", .92), "clementinen": ("F607100", .75),
    "obst": ("F110100", .9), "vollkornbrot": ("B101000", 500), "toast": ("B311000", 500), "burgerbroetchen": ("B511000", 300),
    "wraps": ("B783012", 500), "milch": ("M111200", 1), "joghurt": ("M141300", 1), "quark": ("M713300", 1),
    "butter": ("Q630000", 1), "gouda": ("M402600", 1), "kaesescheiben": ("M402600", 200), "reibekaese": ("M402500", 1),
    "emmentaler": ("M304600", 1), "hartkaese": ("M306400", 1), "mozzarella": ("M032100", 125), "feta": ("M052000", 1),
    "aufschnitt": ("W424000", 200), "aufstrich": ("H960000", 200), "eier": ("E111100", 52),
    "sahne": ({"M171500": .75, "M173800": .25}, 1), "schmand": ("M172700", 1), "spaetzle": ("E438000", 1), "gnocchi": ("K270000", 1),
    "haehnchenbrust": ("V416100", 1), "haehnchenschenkel": ({"V4A5100": .5, "V4B5100": .5}, .7), "putenschnitzel": ("V486100", 1),
    "hackfleisch": ("U050100", 1), "wiener": ("W211200", 400), "fischstaebchen": ("T930100", 450), "seelachs": ("T207200", 1),
    "tk_erbsen": ("G760200", 1), "tk_erbsen_moehren": ("G992200", 1), "tk_brokkoli": ("G312200", 1),
    "tk_rahmspinat": ({"G211200": .9, "M173800": .1}, 1), "tk_blattspinat": ("G211200", 1), "tk_mischgemuese": ("G090200", 1),
    "tk_kraeuter": ("G250200", 50), "tk_bratlinge": ("X503053", 300), "nudeln": ("E510000", 1), "spaghetti": ("E510000", 1),
    "lasagneplatten": ("E401000", 1), "reis": ("C352000", 1), "milchreis": ("C352000", 1), "couscous": ("C119200", 1),
    "griess": ("C218000", 1), "rote_linsen": ("H730000", 1), "tellerlinsen": ("H725100", 1), "kichererbsen": ("H720902", 240),
    "kidneybohnen": ("H742902", 240), "weisse_bohnen": ("H742902", 240), "mais": ("G570802", 285),
    "tomaten_passiert": ("R161200", 500), "tomaten_gehackt": ("G560900", 400), "kokosmilch": ("H154000", 400),
    "apfelmus": ("F921900", 700), "sauerkirschen": ("F212902", 350), "rosinen": ("F840100", 1), "roestzwiebeln": ("G860192", 100),
    "broesel": ("B821000", 1), "hefe": ("R458000", 7), "thunfisch": ("T121902", 140), "haferflocken": ("C133000", 1),
    "nussmus": ("H212800", 250), "saft": ("F603600", 1), "mehl": ("C214100", 1), "oel": ("Q180000", .92), "zucker": ("S111000", 1),
    "senf": ("R132000", 1),
    "milch_lf": ("M1A5200", 1), "joghurt_lf": ("M1E3300", 1), "quark_lf": ("M713300", 1), "butter_lf": ("Q630000", 1),
    "sahne_lf": ({"M171500": .75, "M173800": .25}, 1), "schmand_lf": ("M172700", 1), "mozzarella_lf": ("M032100", 125),
    "feta_lf": ("M052000", 1), "haferdrink": ("C660200", 1), "sojajoghurt": ("H844100", 1), "sojaquark": ("H844100", 1),
    "margarine": ("Q400000", 1), "pflanzensahne": ("H845000", 1), "vegane_scheiben": ("Q590100", 1),
    "veganer_reibekaese": ("Q590100", 1), "veganer_feta": ("Q590100", 1),
    "knaecke": ("B6A2100", 250), "salami": ("W140000", 1), "maiswaffeln": ("C533100", 110), "brezeln": ("D064000", 250), "cracker": ("D050000", 200),
    "suesskartoffeln": ("K420100", .85), "fladenbrot": ("B782100", 400), "bulgur": ("C119100", 1), "polenta": ("C346000", 1),
}
folder = Path(sys.argv[1])
text = (folder / "dist/index.mjs").read_text("utf-8")
names = dict(re.findall(r'"?([A-Z][A-Z0-9_]+)"?:\s*"((?:[^"\\]|\\.)*)"', (folder / "dist/names/de.mjs").read_text("utf-8")))


def values(code):
    start = text.index(f'"code": "{code}"')
    block = text[start:text.index("sources", start)]
    get = lambda key: float((re.search(rf'"{key}": "([\d.]+)"', block) or [0, 0])[1])
    fat, carbs, fibre, protein = map(get, ("fat", "carbohydrate", "fibre", "protein"))
    kcal = 9 * fat + 4 * carbs + 2 * fibre + 4 * protein + 2.4 * get("polyols") + 7 * get("alcohol") + 3 * get("organicAcids")
    return (kcal, protein, carbs, fat, fibre)


rows = []
for aid, (source, grams) in MAP.items():
    parts = source if isinstance(source, dict) else {source: 1}
    total, label = [0] * 5, []
    for code, share in parts.items():
        v = values(code)
        total = [t + share * x for t, x in zip(total, v)]
        label.append(f"{share:.0%} {names[code]}" if share != 1 else names[code])
    rows.append(f'    "{aid}": ({grams:g}, {", ".join(f"{x:.1f}" for x in total)}),  # {" + ".join(label)}')

Path(__file__).resolve().parent.parent.joinpath("app/naehrwerte.py").write_text(f'''"""Nährwerte der mitgelieferten Artikel. Erzeugt mit werkzeug/naehrwerte_erzeugen.py, nicht von Hand ändern.

Quelle: Max Rubner-Institut (2025): Bundeslebensmittelschlüssel (BLS), Version 4.0 - Deutsche
Nährstoffdatenbank. Karlsruhe. DOI: 10.25826/Data20251217-134202-0. Lizenz: CC BY 4.0.
Auszug aus dem npm-Paket @thereforejs/foods 0.0.3, nicht vom Max Rubner-Institut veröffentlicht.
Änderungen: Auswahl, gerundet, teils gemischt; Energie nach den Faktoren der EU-Lebensmittelinformations-
verordnung berechnet. Die Gramm je Einheit und der essbare Anteil sind eigene Schätzungen.
"""

# Artikel: essbare Gramm je Einheit (Stück, g oder ml), dann je 100 g: kcal, Eiweiß, Kohlenhydrate, Fett, Ballaststoffe
NUTRITION = {{
{chr(10).join(rows)}
    "bruehe": (1, 0, 0, 0, 0, 0),  # in den üblichen Mengen vernachlässigbar
    "essig": (1, 0, 0, 0, 0, 0),
    "gewuerze": (0, 0, 0, 0, 0, 0),
}}
''', "utf-8")

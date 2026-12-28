"""Nährwerte der mitgelieferten Artikel. Erzeugt mit werkzeug/naehrwerte_erzeugen.py, nicht von Hand ändern.

Quelle: Max Rubner-Institut (2025): Bundeslebensmittelschlüssel (BLS), Version 4.0 - Deutsche
Nährstoffdatenbank. Karlsruhe. DOI: 10.25826/Data20251217-134202-0. Lizenz: CC BY 4.0.
Auszug aus dem npm-Paket @thereforejs/foods 0.0.3, nicht vom Max Rubner-Institut veröffentlicht.
Änderungen: Auswahl, gerundet, teils gemischt; Energie nach den Faktoren der EU-Lebensmittelinformations-
verordnung berechnet. Die Gramm je Einheit und der essbare Anteil sind eigene Schätzungen.
"""

# Artikel: essbare Gramm je Einheit (Stück, g oder ml), dann je 100 g: kcal, Eiweiß, Kohlenhydrate, Fett, Ballaststoffe
NUTRITION = {
    "kartoffeln": (0.85, 83.1, 1.9, 17.9, 0.1, 1.4),  # Kartoffel geschält, roh
    "zwiebeln": (0.9, 33.6, 1.2, 6.0, 0.1, 1.4),  # Speisezwiebel roh
    "knoblauch": (40, 97.2, 6.0, 3.0, 0.4, 28.3),  # Knoblauch roh
    "moehren": (0.85, 39.9, 0.8, 6.5, 0.4, 2.9),  # Karotte/Möhre, roh
    "suppengruen": (400, 33.0, 2.2, 3.4, 0.3, 3.4),  # Suppengrün/Suppenkraut, roh
    "zucchini": (230, 22.0, 1.3, 3.0, 0.3, 1.1),  # Zucchini roh
    "kuerbis": (850, 30.2, 1.4, 5.3, 0.2, 0.8),  # Kürbis Hokkaido (C. maxima) roh
    "paprika": (130, 36.0, 1.0, 6.2, 0.2, 2.2),  # Gemüsepaprika rot, roh
    "gurke": (380, 16.5, 1.1, 2.0, 0.2, 0.9),  # Gurke roh
    "tomaten": (0.95, 21.6, 0.9, 3.2, 0.1, 1.3),  # Tomate roh
    "champignons": (0.97, 39.5, 3.7, 2.9, 0.3, 1.9),  # Champignon roh
    "lauch": (150, 35.9, 2.1, 5.0, 0.2, 2.2),  # Porree/Lauch, roh
    "blumenkohl": (600, 47.3, 2.4, 5.3, 0.3, 2.9),  # Blumenkohl roh
    "weisskohl": (1000, 32.3, 1.4, 4.5, 0.2, 3.0),  # Weißkohl roh
    "spargel": (0.75, 28.7, 2.0, 4.0, 0.2, 1.4),  # Spargel roh
    "salat": (180, 18.2, 1.5, 1.7, 0.2, 1.4),  # Kopfsalat roh
    "zitrone": (40, 30.3, 0.6, 1.7, 0.3, 0.1),  # Zitronensaft
    "bananen": (0.65, 79.2, 1.3, 15.9, 0.4, 2.0),  # Banane roh
    "aepfel": (0.92, 60.5, 0.4, 11.7, 0.5, 2.3),  # Apfel roh
    "clementinen": (0.75, 48.3, 0.8, 9.2, 0.1, 1.7),  # Clementine roh
    "obst": (0.9, 60.5, 0.4, 11.7, 0.5, 2.3),  # Apfel roh
    "vollkornbrot": (500, 209.8, 7.2, 38.0, 1.0, 10.0),  # Vollkornbrot
    "toast": (500, 272.3, 8.7, 50.5, 3.0, 4.0),  # Weizenbrot/Weißbrot
    "burgerbroetchen": (300, 279.7, 10.1, 54.0, 1.8, 3.6),  # Weizenbrötchen
    "wraps": (500, 295.7, 8.8, 46.6, 7.8, 1.2),  # Weizentortilla
    "milch": (1, 43.5, 3.5, 3.9, 1.5, 0.0),  # Milch fettarm, frisch, 1,5 % Fett, pasteurisiert
    "joghurt": (1, 66.8, 4.0, 4.1, 3.5, 0.0),  # Joghurt mild, mind. 3,5 % Fett
    "quark": (1, 109.8, 12.2, 3.0, 5.1, 0.0),  # Speisequark Halbfettstufe, 20 % Fett i. Tr.
    "butter": (1, 747.3, 0.6, 0.6, 82.5, 0.0),  # Süßrahmbutter
    "gouda": (1, 378.6, 22.5, 0.0, 31.6, 0.0),  # Gouda 48 % Fett i. Tr.
    "kaesescheiben": (200, 378.6, 22.5, 0.0, 31.6, 0.0),  # Gouda 48 % Fett i. Tr.
    "reibekaese": (1, 312.7, 24.7, 0.0, 23.4, 0.0),  # Gouda mind. 40 % Fett i. Tr.
    "emmentaler": (1, 374.0, 27.5, 0.0, 29.1, 0.0),  # Emmentaler mind. 45 % Fett i. Tr.
    "hartkaese": (1, 391.4, 35.6, 0.1, 27.4, 0.0),  # Parmesan mind. 30 % Fett i. Tr.
    "mozzarella": (125, 258.6, 17.1, 0.0, 21.0, 0.0),  # Mozzarella mind. 45 % Fett i. Tr.
    "feta": (1, 258.8, 16.4, 0.0, 21.0, 0.0),  # Salzlakenkäse aus Kuhmilch, Hirtenkäse, mind. 45 % Fett i. Tr.
    "aufschnitt": (200, 130.1, 22.5, 0.7, 3.7, 0.0),  # Schwein Kochschinken, Kochpökelware
    "aufstrich": (200, 324.1, 5.9, 8.0, 28.5, 5.9),  # Hummus/Kichererbsenmus
    "eier": (52, 135.1, 13.2, 0.3, 9.0, 0.0),  # Hühnerei roh
    "sahne": (1, 170.0, 2.9, 3.9, 15.8, 0.0),  # 75% Kaffeesahne mind. 10 % Fett + 25% Schlagsahne mind. 30 % Fett
    "schmand": (1, 205.9, 2.8, 3.0, 20.0, 0.0),  # Sauerrahm/Schmand, mind. 20 % Fett
    "spaetzle": (1, 296.7, 12.1, 51.8, 3.8, 3.6),  # Eier-Frischteigwaren roh
    "gnocchi": (1, 152.3, 3.9, 31.9, 0.6, 1.8),  # Gnocchi roh
    "haehnchenbrust": (1, 109.3, 23.2, 0.0, 1.8, 0.0),  # Hähnchen Brustfilet, roh
    "haehnchenschenkel": (0.7, 181.9, 17.9, 0.0, 12.3, 0.0),  # 50% Hähnchen Oberschenkel, mit Haut, roh + 50% Hähnchen Unterschenkel, mit Haut, roh
    "putenschnitzel": (1, 105.3, 24.1, 0.0, 1.0, 0.0),  # Pute Brust, ohne Haut, roh
    "hackfleisch": (1, 235.7, 18.8, 0.0, 17.8, 0.0),  # Rind/Schwein, Hackfleisch gemischt, roh
    "wiener": (400, 289.1, 12.9, 0.0, 26.1, 0.0),  # Wiener Würstchen
    "fischstaebchen": (450, 181.5, 12.1, 14.4, 8.2, 0.8),  # Fischstäbchen (Alaska-Seelachs) paniert, tiefgefroren
    "seelachs": (1, 80.9, 17.8, 0.0, 1.1, 0.0),  # Köhler/Seelachs, tiefgefroren
    "tk_erbsen": (1, 77.3, 4.9, 10.0, 0.7, 5.3),  # Erbse grün, tiefgefroren
    "tk_erbsen_moehren": (1, 62.3, 3.4, 8.9, 0.4, 4.0),  # Gemüsemischung Erbsen-Karotten, tiefgefroren
    "tk_brokkoli": (1, 33.0, 2.2, 2.4, 0.7, 3.3),  # Broccoli tiefgefroren
    "tk_rahmspinat": (1, 48.8, 2.3, 1.2, 3.5, 1.7),  # 90% Spinat tiefgefroren + 10% Schlagsahne mind. 30 % Fett
    "tk_blattspinat": (1, 20.0, 2.3, 1.0, 0.3, 1.9),  # Spinat tiefgefroren
    "tk_mischgemuese": (1, 39.9, 2.3, 4.4, 0.4, 2.9),  # Gemüsemischung Kaisergemüse, tiefgefroren
    "tk_kraeuter": (50, 33.3, 4.1, 1.3, 0.4, 4.2),  # Petersilienblatt tiefgefroren
    "tk_bratlinge": (300, 220.5, 7.8, 13.0, 14.6, 3.0),  # Zucchinibratlinge mit Käse gebraten
    "nudeln": (1, 355.6, 14.3, 62.9, 2.9, 10.2),  # Vollkornteigwaren eifrei, roh
    "spaghetti": (1, 355.6, 14.3, 62.9, 2.9, 10.2),  # Vollkornteigwaren eifrei, roh
    "lasagneplatten": (1, 346.1, 12.4, 68.8, 1.6, 3.4),  # Teigwaren eifrei, roh
    "reis": (1, 350.7, 7.9, 77.1, 0.6, 2.5),  # Reis poliert, roh
    "milchreis": (1, 350.7, 7.9, 77.1, 0.6, 2.5),  # Reis poliert, roh
    "couscous": (1, 350.1, 11.7, 68.9, 1.7, 6.2),  # Couscous (Hartweizen) roh
    "griess": (1, 354.8, 10.7, 74.0, 0.9, 4.1),  # Weichweizen Grieß
    "rote_linsen": (1, 334.1, 25.6, 48.8, 2.2, 8.5),  # Linse rot reif
    "tellerlinsen": (1, 323.1, 23.4, 44.8, 1.7, 17.6),  # Linse reif
    "kichererbsen": (240, 135.9, 7.5, 15.5, 2.7, 9.8),  # Kichererbse reif, Konserve, abgetropft
    "kidneybohnen": (240, 125.9, 8.5, 15.1, 1.0, 11.2),  # Kidneybohne reif, Konserve, abgetropft
    "weisse_bohnen": (240, 125.9, 8.5, 15.1, 1.0, 11.2),  # Kidneybohne reif, Konserve, abgetropft
    "mais": (285, 68.3, 2.6, 10.1, 1.0, 2.4),  # Zuckermais gesäuert, abgetropft
    "tomaten_passiert": (500, 28.6, 1.2, 3.9, 0.1, 1.8),  # Tomaten passiert/Tomatenpüree
    "tomaten_gehackt": (400, 19.3, 1.1, 2.5, 0.2, 0.9),  # Tomate Konserve
    "kokosmilch": (400, 226.6, 2.8, 2.1, 21.9, 5.0),  # Kokosmilch/Kokosnussmilch
    "apfelmus": (700, 89.0, 0.2, 20.3, 0.1, 1.8),  # Apfelkompott/Apfelmus, gezuckert, Konserve
    "sauerkirschen": (350, 55.8, 0.8, 11.1, 0.2, 1.1),  # Sauerkirsche gezuckert, Konserve, abgetropft
    "rosinen": (1, 291.7, 2.7, 61.8, 1.0, 5.4),  # Rosine/Sultanine (Weinbeere getrocknet)
    "roestzwiebeln": (100, 575.0, 5.9, 34.4, 44.5, 5.6),  # Röstzwiebeln (Fertigprodukt)
    "broesel": (1, 363.6, 11.6, 67.5, 4.0, 5.3),  # Paniermehl/Semmelbrösel/Semmelmehl
    "hefe": (7, 333.9, 40.4, 14.3, 7.6, 23.3),  # Backhefe getrocknet (Trockenbackhefe)
    "thunfisch": (140, 95.2, 22.9, 0.0, 0.4, 0.0),  # Thunfisch im eigenen Saft, Konserve, abgetropft
    "haferflocken": (1, 347.9, 13.2, 53.3, 6.7, 11.0),  # Hafer Flocken
    "nussmus": (250, 559.2, 25.3, 4.5, 46.6, 10.3),  # Mandelmus
    "saft": (1, 40.7, 0.8, 8.5, 0.0, 0.3),  # Orangensaft
    "mehl": (1, 347.9, 10.5, 71.8, 0.9, 5.3),  # Weizen Mehl, Type 405
    "oel": (0.92, 900.0, 0.0, 0.0, 100.0, 0.0),  # Rapsöl/Rüböl
    "zucker": (1, 400.0, 0.0, 100.0, 0.0, 0.0),  # Zucker weiß (Raffinadezucker/Weißzucker)
    "senf": (1, 110.7, 5.5, 2.9, 7.0, 4.5),  # Senf mittelscharf
    "milch_lf": (1, 45.7, 3.2, 4.6, 1.4, 0.0),  # H-Milch fettarm, 1,5 % Fett, laktosefrei, ultrahocherhitzt
    "joghurt_lf": (1, 67.7, 4.0, 4.4, 3.5, 0.0),  # Joghurt mind. 3,5 % Fett, laktosefrei
    "quark_lf": (1, 109.8, 12.2, 3.0, 5.1, 0.0),  # Speisequark Halbfettstufe, 20 % Fett i. Tr.
    "butter_lf": (1, 747.3, 0.6, 0.6, 82.5, 0.0),  # Süßrahmbutter
    "sahne_lf": (1, 170.0, 2.9, 3.9, 15.8, 0.0),  # 75% Kaffeesahne mind. 10 % Fett + 25% Schlagsahne mind. 30 % Fett
    "schmand_lf": (1, 205.9, 2.8, 3.0, 20.0, 0.0),  # Sauerrahm/Schmand, mind. 20 % Fett
    "mozzarella_lf": (125, 258.6, 17.1, 0.0, 21.0, 0.0),  # Mozzarella mind. 45 % Fett i. Tr.
    "feta_lf": (1, 258.8, 16.4, 0.0, 21.0, 0.0),  # Salzlakenkäse aus Kuhmilch, Hirtenkäse, mind. 45 % Fett i. Tr.
    "haferdrink": (1, 28.9, 0.7, 4.0, 1.0, 0.5),  # Haferdrink ungesüßt, angereichert mit Vitaminen, Calcium und Jod
    "sojajoghurt": (1, 44.0, 4.2, 0.3, 2.7, 0.0),  # Soja-Joghurtalternative ungesüßt, angereichert mit Vitaminen und Calcium
    "sojaquark": (1, 44.0, 4.2, 0.3, 2.7, 0.0),  # Soja-Joghurtalternative ungesüßt, angereichert mit Vitaminen und Calcium
    "margarine": (1, 717.7, 0.1, 0.2, 79.6, 0.0),  # Pflanzenmargarine Vollfett, angereichert mit Vitaminen
    "pflanzensahne": (1, 156.7, 2.2, 1.4, 15.7, 0.5),  # Sojakochcreme
    "vegane_scheiben": (1, 293.2, 0.2, 21.2, 23.0, 0.3),  # Käsealternative, Basis Pflanzenfett, vegan, angereichert mit Vitamin B12 und Calcium
    "veganer_reibekaese": (1, 293.2, 0.2, 21.2, 23.0, 0.3),  # Käsealternative, Basis Pflanzenfett, vegan, angereichert mit Vitamin B12 und Calcium
    "veganer_feta": (1, 293.2, 0.2, 21.2, 23.0, 0.3),  # Käsealternative, Basis Pflanzenfett, vegan, angereichert mit Vitamin B12 und Calcium
    "knaecke": (250, 327.4, 9.4, 59.3, 1.4, 19.9),  # Roggenvollkornknäckebrot
    "salami": (1, 374.0, 23.5, 0.0, 30.9, 0.0),  # Salami
    "maiswaffeln": (110, 389.3, 8.0, 79.4, 3.9, 2.2),  # Maiswaffeln gesalzen
    "brezeln": (250, 388.7, 11.5, 73.7, 4.3, 4.2),  # Salzbrezeln/Salzstangen (Laugendauergebäck)
    "cracker": (200, 495.2, 8.8, 58.5, 24.1, 4.3),  # Cracker
    "suesskartoffeln": (0.85, 119.6, 1.6, 25.2, 0.6, 3.1),  # Batate/Süßkartoffel, roh
    "fladenbrot": (400, 248.2, 8.2, 47.0, 2.3, 3.3),  # Weizenfladenbrot
    "bulgur": (1, 353.0, 12.4, 68.0, 2.0, 6.7),  # Bulgur (Hartweizen) roh
    "polenta": (1, 330.2, 8.7, 62.8, 2.8, 9.4),  # Mais Grieß
    "bruehe": (1, 0, 0, 0, 0, 0),  # in den üblichen Mengen vernachlässigbar
    "essig": (1, 0, 0, 0, 0, 0),
    "gewuerze": (0, 0, 0, 0, 0, 0),
}

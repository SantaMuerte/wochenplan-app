"""Marktpreise vom 26.12.2026. Erzeugt mit werkzeug/marktpreise_erzeugen.py, nicht von Hand ändern.

source "aldi": Sortiment auf aldi-sued.de. source "open": Auszug aus Open Prices (https://prices.openfoodfacts.org),
© Open Food Facts und Mitwirkende, Lizenz ODbL 1.0 (https://opendatacommons.org/licenses/odbl/1-0/).
"""

QUOTES = {
    "zwiebeln": {
        "aldi": {'price': 1.39, 'pack': 1500.0, 'name': 'Speisezwiebel', 'date': '2026-05-27', 'source': 'open'},
        "rewe": {'price': 1.15, 'pack': 1000, 'name': 'Zwiebeln, lose', 'date': '2026-06-12', 'source': 'open'},
        "edeka": {'price': 1.69, 'pack': 2000.0, 'name': 'Zwiebeln', 'date': '2026-02-07', 'source': 'open'},
    },
    "moehren": {
        "aldi": {'price': 1.79, 'pack': 1000, 'name': 'Möhren, lose', 'date': '2026-07-22', 'source': 'open'},
        "lidl": {'price': 1.69, 'pack': 1000.0, 'name': 'Möhren Deutsche Klasse 1', 'date': '2026-08-22', 'source': 'open'},
        "rewe": {'price': 1.89, 'pack': 1000.0, 'name': 'Möhren', 'date': '2026-06-27', 'source': 'open'},
        "edeka": {'price': 1.49, 'pack': 750.0, 'name': 'Karotten', 'date': '2026-06-20', 'source': 'open'},
    },
    "paprika": {
        "penny": {'price': 1.39, 'pack': 3.0, 'name': 'Paprika-Mix', 'date': '2026-08-06', 'source': 'open'},
    },
    "gurke": {
        "aldi": {'price': 0.79, 'pack': 1, 'name': 'Salatgurke, lose', 'date': '2026-08-14', 'source': 'open'},
        "lidl": {'price': 0.79, 'pack': 1, 'name': 'Salatgurke, lose', 'date': '2026-10-05', 'source': 'open'},
        "penny": {'price': 0.66, 'pack': 1, 'name': 'Salatgurke, lose', 'date': '2026-06-11', 'source': 'open'},
        "rewe": {'price': 0.95, 'pack': 1, 'name': 'Salatgurke, lose', 'date': '2026-08-17', 'source': 'open'},
    },
    "tomaten": {
        "aldi": {'price': 3.49, 'pack': 1000.0, 'name': 'Rispentomaten', 'date': '2026-04-18', 'source': 'open'},
        "rewe": {'price': 2.49, 'pack': 1000, 'name': 'Tomaten, lose', 'date': '2026-10-24', 'source': 'open'},
    },
    "blumenkohl": {
        "edeka": {'price': 1.99, 'pack': 1, 'name': 'Blumenkohl, lose', 'date': '2026-05-29', 'source': 'open'},
    },
    "weisskohl": {
        "edeka": {'price': 0.89, 'pack': 1, 'name': 'Weißkohl, lose', 'date': '2026-06-10', 'source': 'open'},
    },
    "salat": {
        "aldi": {'price': 0.88, 'pack': 1, 'name': 'Kopfsalat, lose', 'date': '2026-08-14', 'source': 'open'},
    },
    "bananen": {
        "aldi": {'price': 1.69, 'pack': 1000, 'name': 'Bananen, lose', 'date': '2026-08-01', 'source': 'open'},
        "lidl": {'price': 1.29, 'pack': 1000, 'name': 'Bananen, lose', 'date': '2026-11-14', 'source': 'open'},
        "penny": {'price': 1.0, 'pack': 1000, 'name': 'Bananen, lose', 'date': '2026-08-31', 'source': 'open'},
        "rewe": {'price': 1.99, 'pack': 1000, 'name': 'Bananen, lose', 'date': '2026-08-17', 'source': 'open'},
        "edeka": {'price': 2.49, 'pack': 1000, 'name': 'Bananen, lose', 'date': '2026-09-23', 'source': 'open'},
    },
    "aepfel": {
        "lidl": {'price': 1.99, 'pack': 1000, 'name': 'Äpfel, lose', 'date': '2026-08-25', 'source': 'open'},
        "edeka": {'price': 2.99, 'pack': 1000, 'name': 'Äpfel, lose', 'date': '2026-05-04', 'source': 'open'},
    },
    "vollkornbrot": {
        "aldi": {'price': 1.19, 'pack': 1.0, 'name': 'Mehrkornschnitten', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 0.89, 'pack': 1.0, 'name': 'Roggenvollkornbrot', 'date': '2026-07-08', 'source': 'open'},
        "edeka": {'price': 1.25, 'pack': 1.0, 'name': 'Dinkelvollkornbrot', 'date': '2026-02-05', 'source': 'open'},
    },
    "toast": {
        "aldi": {'price': 0.89, 'pack': 1.0, 'name': 'Buttertoast', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 0.79, 'pack': 1.0, 'name': 'Vollkorn Toast', 'date': '2026-01-13', 'source': 'open'},
    },
    "burgerbroetchen": {
        "aldi": {'price': 0.99, 'pack': 1.0, 'name': 'Hamburger-Brötchen', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "wraps": {
        "aldi": {'price': 1.69, 'pack': 1.0, 'name': 'Weizen-Wraps', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 1.19, 'pack': 1.0, 'name': 'Tortilla Wraps', 'date': '2026-07-25', 'source': 'open'},
    },
    "milch": {
        "aldi": {'price': 0.85, 'pack': 1000.0, 'name': 'H-Milch 1,5 % haltbare fettarme Milch', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 0.85, 'pack': 1000.0, 'name': 'Fettarme Milch', 'date': '2026-06-04', 'source': 'open'},
        "penny": {'price': 0.95, 'pack': 1000.0, 'name': 'Frische Vollmilch', 'date': '2026-10-01', 'source': 'open'},
        "rewe": {'price': 0.85, 'pack': 1000.0, 'name': 'Milch', 'date': '2026-06-03', 'source': 'open'},
        "edeka": {'price': 0.85, 'pack': 1000.0, 'name': 'Frische fettarme Milch, 1,5 % Fett', 'date': '2026-01-03', 'source': 'open'},
    },
    "joghurt": {
        "aldi": {'price': 0.89, 'pack': 600.0, 'name': 'Joghurt 3,5 % Fett, milder Naturjoghurt', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 1.39, 'pack': 500.0, 'name': 'Joghurt Mild 3,8%', 'date': '2026-01-10', 'source': 'open'},
        "edeka": {'price': 1.29, 'pack': 500.0, 'name': 'Stichfester Naturjoghurt', 'date': '2026-10-28', 'source': 'open'},
    },
    "quark": {
        "aldi": {'price': 1.19, 'pack': 500.0, 'name': 'Speisequark Magerstufe, 0,3 %', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 0.99, 'pack': 250.0, 'name': 'Speisequark Magerstufe', 'date': '2026-08-29', 'source': 'open'},
        "edeka": {'price': 0.69, 'pack': 250.0, 'name': 'Speisequark, 40% Fett i.Tr.', 'date': '2026-01-24', 'source': 'open'},
    },
    "butter": {
        "aldi": {'price': 0.99, 'pack': 250.0, 'name': 'Deutsche Markenbutter', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 1.05, 'pack': 250.0, 'name': 'Süßrahmbutter', 'date': '2026-09-07', 'source': 'open'},
        "penny": {'price': 0.99, 'pack': 250.0, 'name': 'Butter', 'date': '2026-12-03', 'source': 'open'},
        "edeka": {'price': 1.15, 'pack': 250.0, 'name': 'Deutsche Markenbutter  -  mildgesäuert', 'date': '2026-11-03', 'source': 'open'},
    },
    "gouda": {
        "aldi": {'price': 3.49, 'pack': 600.0, 'name': 'Gouda in Scheiben', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 3.59, 'pack': 600.0, 'name': 'Gouda Jung', 'date': '2025-12-29', 'source': 'open'},
        "edeka": {'price': 2.45, 'pack': 400.0, 'name': 'Junger Gouda', 'date': '2026-08-15', 'source': 'open'},
    },
    "kaesescheiben": {
        "aldi": {'price': 0.99, 'pack': 1.0, 'name': 'Käsescheiben, Butterkäse', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 2.69, 'pack': 1.0, 'name': 'Hochland Sandwichscheiben mit Gouda', 'date': '2026-06-10', 'source': 'open'},
    },
    "reibekaese": {
        "aldi": {'price': 1.79, 'pack': 250.0, 'name': 'Gouda, gerieben', 'date': '2026-12-26', 'source': 'aldi'},
        "penny": {'price': 1.79, 'pack': 250.0, 'name': 'Gratinkäse', 'date': '2026-03-09', 'source': 'open'},
    },
    "emmentaler": {
        "aldi": {'price': 1.79, 'pack': 250.0, 'name': 'Emmentaler, gebrieben', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "hartkaese": {
        "aldi": {'price': 2.99, 'pack': 200.0, 'name': 'Gran Moravia', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 4.95, 'pack': 200.0, 'name': 'Parmigiano Reggiani DOP', 'date': '2026-11-25', 'source': 'open'},
        "penny": {'price': 2.79, 'pack': 150.0, 'name': 'Grana Padano gerieben', 'date': '2026-12-03', 'source': 'open'},
        "rewe": {'price': 3.29, 'pack': 150.0, 'name': 'Grana Padano gerieben (10 Monate gereift)', 'date': '2026-08-21', 'source': 'open'},
    },
    "mozzarella": {
        "aldi": {'price': 0.89, 'pack': 1.0, 'name': 'Mozzarella, Classic', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "feta": {
        "aldi": {'price': 1.59, 'pack': 250.0, 'name': 'Hirtenkäse', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 2.89, 'pack': 200.0, 'name': 'Feta', 'date': '2026-11-19', 'source': 'open'},
        "edeka": {'price': 1.89, 'pack': 250.0, 'name': 'Hirtenkäse', 'date': '2025-12-29', 'source': 'open'},
    },
    "aufschnitt": {
        "aldi": {'price': 1.59, 'pack': 1.0, 'name': 'QS Koch-Hinterschinken', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 1.59, 'pack': 1.0, 'name': 'Kochschinken', 'date': '2025-12-29', 'source': 'open'},
    },
    "aufstrich": {
        "aldi": {'price': 0.79, 'pack': 1.0, 'name': 'Hummus, Natur', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 1.49, 'pack': 1.0, 'name': 'Bio Hummus', 'date': '2026-03-10', 'source': 'open'},
        "rewe": {'price': 0.79, 'pack': 1.0, 'name': 'Hummus Natur', 'date': '2026-11-30', 'source': 'open'},
    },
    "eier": {
        "aldi": {'price': 2.99, 'pack': 10.0, 'name': 'Eier aus Freilandhaltung, -Packung', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 2.69, 'pack': 10.0, 'name': 'Eier', 'date': '2026-02-24', 'source': 'open'},
        "rewe": {'price': 2.29, 'pack': 10.0, 'name': 'frische Eier aus Freilandhaltung', 'date': '2026-03-14', 'source': 'open'},
        "edeka": {'price': 3.99, 'pack': 10.0, 'name': 'Eier', 'date': '2026-06-05', 'source': 'open'},
    },
    "sahne": {
        "aldi": {'price': 0.79, 'pack': 250.0, 'name': 'Cremefine zum Kochen, 7 % Fett', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 0.89, 'pack': 250.0, 'name': 'leichte Kochcreme', 'date': '2026-08-21', 'source': 'open'},
    },
    "schmand": {
        "aldi": {'price': 0.59, 'pack': 200.0, 'name': 'Saure Sahne', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "spaetzle": {
        "aldi": {'price': 1.69, 'pack': 500.0, 'name': 'Eierspätzle', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 2.79, 'pack': 1000.0, 'name': 'Schwäbische Knöpfle', 'date': '2026-10-05', 'source': 'open'},
        "penny": {'price': 1.89, 'pack': 500.0, 'name': 'Knöpfle', 'date': '2026-09-17', 'source': 'open'},
        "rewe": {'price': 1.69, 'pack': 500.0, 'name': 'eierspätzle', 'date': '2026-12-17', 'source': 'open'},
        "edeka": {'price': 1.14, 'pack': 400.0, 'name': 'Schwäbische Eierknöpfle', 'date': '2026-01-20', 'source': 'open'},
    },
    "gnocchi": {
        "aldi": {'price': 0.99, 'pack': 500.0, 'name': 'Gnocchi', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "haehnchenbrust": {
        "aldi": {'price': 6.79, 'pack': 600.0, 'name': 'Hähnchen-Brustfilet', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 5.99, 'pack': 400.0, 'name': 'Hähnchen-Geschnetzeltes aus dem Brustfilet, frisch', 'date': '2026-11-30', 'source': 'open'},
    },
    "haehnchenschenkel": {
        "aldi": {'price': 8.49, 'pack': 2000.0, 'name': 'Hähnchen-Schenkel mit Rückenstück XXL', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "putenschnitzel": {
        "aldi": {'price': 7.99, 'pack': 1000.0, 'name': 'Puten-Schnitzel XXL', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "hackfleisch": {
        "aldi": {'price': 4.99, 'pack': 500.0, 'name': 'Hackfleisch gemischt', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "wiener": {
        "aldi": {'price': 2.89, 'pack': 1.0, 'name': 'Wiener Würstchen', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "fischstaebchen": {
        "aldi": {'price': 2.99, 'pack': 1.0, 'name': 'Fischstäbchen', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "seelachs": {
        "aldi": {'price': 6.59, 'pack': 1000.0, 'name': 'Alaska Seelachsfilets', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "tk_brokkoli": {
        "aldi": {'price': 1.79, 'pack': 500.0, 'name': 'Brokkoli', 'date': '2026-04-18', 'source': 'open'},
        "rewe": {'price': 1.49, 'pack': 500.0, 'name': 'Broccoli', 'date': '2026-08-17', 'source': 'open'},
        "edeka": {'price': 1.39, 'pack': 500.0, 'name': 'Broccoli, Kl. I', 'date': '2026-01-17', 'source': 'open'},
    },
    "tk_rahmspinat": {
        "aldi": {'price': 1.85, 'pack': 800.0, 'name': 'Rahmspinat-Minis', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "tk_mischgemuese": {
        "aldi": {'price': 2.39, 'pack': 1000.0, 'name': 'Gemüsesortiment, Kaisergemüse', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 2.22, 'pack': 600.0, 'name': 'Gemüse Mix italienische Küche', 'date': '2026-12-10', 'source': 'open'},
    },
    "tk_bratlinge": {
        "aldi": {'price': 1.79, 'pack': 1.0, 'name': 'Vegane Gemüsebällchen', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "nudeln": {
        "lidl": {'price': 0.85, 'pack': 500.0, 'name': 'bio vollkorn penne', 'date': '2026-09-16', 'source': 'open'},
    },
    "spaghetti": {
        "aldi": {'price': 0.85, 'pack': 500.0, 'name': 'Bio-Spaghetti, Vollkorn', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "lasagneplatten": {
        "aldi": {'price': 1.19, 'pack': 500.0, 'name': 'Lasagneblätter', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "reis": {
        "aldi": {'price': 1.39, 'pack': 1000.0, 'name': 'Parboiled Reis', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "milchreis": {
        "aldi": {'price': 0.99, 'pack': 500.0, 'name': 'Milchreis', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "rote_linsen": {
        "aldi": {'price': 1.45, 'pack': 500.0, 'name': 'Bio-Hülsenfrüchte, Rote Linsen', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "tellerlinsen": {
        "aldi": {'price': 1.45, 'pack': 500.0, 'name': 'Bio-Hülsenfrüchte, Berglinsen', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 1.45, 'pack': 500.0, 'name': 'Bio Berglinsen', 'date': '2026-10-05', 'source': 'open'},
    },
    "kichererbsen": {
        "aldi": {'price': 0.59, 'pack': 1.0, 'name': 'Kichererbsen', 'date': '2026-05-27', 'source': 'open'},
        "rewe": {'price': 0.59, 'pack': 1.0, 'name': 'Kichererbsen', 'date': '2026-11-13', 'source': 'open'},
    },
    "kidneybohnen": {
        "aldi": {'price': 0.69, 'pack': 1.0, 'name': 'Rote Kidney Bohnen', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 1.19, 'pack': 1.0, 'name': 'Kidney-Bohnen', 'date': '2026-03-07', 'source': 'open'},
    },
    "weisse_bohnen": {
        "aldi": {'price': 0.99, 'pack': 1.0, 'name': 'Weiße Riesenbohnen im Glas, im Aufguss', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 1.49, 'pack': 1.0, 'name': 'Weiße Riesenbohnen', 'date': '2026-12-21', 'source': 'open'},
    },
    "mais": {
        "aldi": {'price': 0.89, 'pack': 1.0, 'name': 'Sonnenmais', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 1.49, 'pack': 1.0, 'name': 'Sonnenmais', 'date': '2026-04-17', 'source': 'open'},
    },
    "tomaten_passiert": {
        "aldi": {'price': 0.65, 'pack': 1.0, 'name': 'Passierte Tomaten', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "tomaten_gehackt": {
        "aldi": {'price': 0.65, 'pack': 1.0, 'name': 'Bio-Tomaten gehackt, Natur', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 0.65, 'pack': 1.0, 'name': 'Bio Basilikum gehackte Tomaten', 'date': '2026-05-15', 'source': 'open'},
        "rewe": {'price': 0.59, 'pack': 1.0, 'name': 'Gehackte Tomaten', 'date': '2026-04-17', 'source': 'open'},
        "edeka": {'price': 0.65, 'pack': 1.0, 'name': 'Tomaten in Stücken', 'date': '2026-03-07', 'source': 'open'},
    },
    "kokosmilch": {
        "aldi": {'price': 1.19, 'pack': 1.0, 'name': 'Kokosnussmilch', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 1.19, 'pack': 1.0, 'name': 'Kokosmilch', 'date': '2026-10-23', 'source': 'open'},
        "edeka": {'price': 1.49, 'pack': 1.0, 'name': 'Kokosnussmilch', 'date': '2026-09-19', 'source': 'open'},
    },
    "rosinen": {
        "aldi": {'price': 2.49, 'pack': 500.0, 'name': 'Sultaninen', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "roestzwiebeln": {
        "rewe": {'price': 1.19, 'pack': 1.0, 'name': 'Röstzwiebeln', 'date': '2026-01-13', 'source': 'open'},
    },
    "hefe": {
        "aldi": {'price': 0.49, 'pack': 1.0, 'name': 'Trockenbackhefe', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "thunfisch": {
        "aldi": {'price': 1.29, 'pack': 1.0, 'name': 'Thunfischfilet in eigenem Saft', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 1.29, 'pack': 1.0, 'name': 'Thunfisch im eigenen Saft', 'date': '2026-01-08', 'source': 'open'},
        "rewe": {'price': 1.29, 'pack': 1.0, 'name': 'Thunfisch Filets in eigenem Saft', 'date': '2026-12-05', 'source': 'open'},
        "edeka": {'price': 1.29, 'pack': 1.0, 'name': 'Thunfisch in Sonnenblumenöl', 'date': '2026-01-24', 'source': 'open'},
    },
    "haferflocken": {
        "aldi": {'price': 0.85, 'pack': 500.0, 'name': 'Bio-Haferflocken zart', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 0.85, 'pack': 500.0, 'name': 'Bio Haferflocken zart', 'date': '2026-09-26', 'source': 'open'},
        "rewe": {'price': 0.85, 'pack': 500.0, 'name': 'Rewe Bio Haferflocken zart', 'date': '2026-07-31', 'source': 'open'},
        "edeka": {'price': 0.69, 'pack': 500.0, 'name': 'Haferflocken extra zart', 'date': '2026-11-25', 'source': 'open'},
    },
    "muesli": {
        "aldi": {'price': 1.69, 'pack': 1.0, 'name': 'Bio-Basis Müsli, 5-Kornmix', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 3.29, 'pack': 1.0, 'name': 'Dinkel Hafer Müsli Früchte-Feige', 'date': '2026-10-08', 'source': 'open'},
        "rewe": {'price': 2.79, 'pack': 1.0, 'name': 'Beeren Müsli', 'date': '2026-10-01', 'source': 'open'},
        "edeka": {'price': 2.79, 'pack': 1.0, 'name': 'Basis Müsli', 'date': '2026-02-19', 'source': 'open'},
    },
    "marmelade": {
        "aldi": {'price': 1.29, 'pack': 1.0, 'name': 'Fruchtaufstrich Fein & Fruchtig, Aprikose', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 1.79, 'pack': 1.0, 'name': 'Konfitüre Schwarze Johannisbeere', 'date': '2026-10-23', 'source': 'open'},
        "edeka": {'price': 1.79, 'pack': 1.0, 'name': 'Konfitüre Extra Aprikose', 'date': '2026-02-24', 'source': 'open'},
    },
    "knaecke": {
        "aldi": {'price': 1.29, 'pack': 1.0, 'name': 'Knäckebrot, Vollkorn', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 1.49, 'pack': 1.0, 'name': 'Brandt Markenzwieback', 'date': '2026-11-30', 'source': 'open'},
        "edeka": {'price': 1.29, 'pack': 1.0, 'name': 'Roggenvollkorn-Knäckebrot mit Sesamsamen', 'date': '2026-02-24', 'source': 'open'},
    },
    "nussmus": {
        "aldi": {'price': 1.7, 'pack': 1.0, 'name': 'Erdnusscreme, Creamy', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 1.75, 'pack': 1.0, 'name': 'Bio Erdnussmus Crunchy', 'date': '2026-09-17', 'source': 'open'},
        "rewe": {'price': 1.99, 'pack': 1.0, 'name': 'Rewe Bio Erdnussbutter Creamy', 'date': '2026-12-17', 'source': 'open'},
        "edeka": {'price': 1.75, 'pack': 1.0, 'name': 'Erdnusscreme creamy', 'date': '2026-11-11', 'source': 'open'},
    },
    "saft": {
        "aldi": {'price': 1.29, 'pack': 1000.0, 'name': 'Apfelsaft', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "milch_lf": {
        "aldi": {'price': 1.09, 'pack': 1000.0, 'name': 'Laktosefreie H-Milch 1,5 %', 'date': '2026-12-26', 'source': 'aldi'},
        "edeka": {'price': 1.14, 'pack': 1000.0, 'name': 'H-Vollmilch laktosefrei 3,5%', 'date': '2026-02-09', 'source': 'open'},
    },
    "joghurt_lf": {
        "aldi": {'price': 0.89, 'pack': 500.0, 'name': 'Joghurt laktosefrei mild 3,8 % Fett', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "sahne_lf": {
        "aldi": {'price': 0.99, 'pack': 200.0, 'name': 'Laktosefreie H-Sahne', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "schmand_lf": {
        "aldi": {'price': 0.99, 'pack': 200.0, 'name': 'Schmand laktosefrei', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "haferdrink": {
        "aldi": {'price': 0.9, 'pack': 1000.0, 'name': 'Bio-Haferdrink Natur', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 0.85, 'pack': 1000.0, 'name': 'No Milk Hafer 1,8% Fett', 'date': '2026-10-24', 'source': 'open'},
        "penny": {'price': 0.9, 'pack': 1000.0, 'name': 'Bio Haferdrink', 'date': '2026-04-25', 'source': 'open'},
        "rewe": {'price': 0.9, 'pack': 1000.0, 'name': 'Hafer Drink Ohne zucker', 'date': '2026-07-21', 'source': 'open'},
    },
    "sojajoghurt": {
        "aldi": {'price': 0.99, 'pack': 500.0, 'name': 'Sojaghurt, Natur ungesüßt', 'date': '2026-12-26', 'source': 'aldi'},
        "penny": {'price': 0.99, 'pack': 500.0, 'name': 'Soja Natur Joghurt', 'date': '2026-11-23', 'source': 'open'},
        "rewe": {'price': 0.99, 'pack': 500.0, 'name': 'Soja Natur', 'date': '2026-12-05', 'source': 'open'},
    },
    "margarine": {
        "aldi": {'price': 0.79, 'pack': 250.0, 'name': 'Margarine', 'date': '2026-12-26', 'source': 'aldi'},
        "edeka": {'price': 1.79, 'pack': 250.0, 'name': 'Alsan Bio-Margarine (gold)', 'date': '2026-04-05', 'source': 'open'},
    },
    "pflanzensahne": {
        "lidl": {'price': 0.85, 'pack': 250.0, 'name': 'Bio Hafer Creme Cuisine', 'date': '2026-09-25', 'source': 'open'},
        "rewe": {'price': 0.75, 'pack': 200.0, 'name': 'Hafercreme Cuisine', 'date': '2026-09-04', 'source': 'open'},
    },
    "vegane_scheiben": {
        "aldi": {'price': 0.99, 'pack': 150.0, 'name': 'Vegane Scheiben, Mild', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 0.99, 'pack': 150.0, 'name': 'Vegane Genießer Scheiben mediterrane Art', 'date': '2026-09-25', 'source': 'open'},
    },
    "veganer_reibekaese": {
        "aldi": {'price': 0.99, 'pack': 150.0, 'name': 'Veganer Reibegenuss', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "mehl": {
        "aldi": {'price': 0.59, 'pack': 1000.0, 'name': 'Qualitäts-Weizenmehl Type 405', 'date': '2026-12-26', 'source': 'aldi'},
        "rewe": {'price': 0.85, 'pack': 1000.0, 'name': 'Weizenmehl Type 405', 'date': '2026-12-10', 'source': 'open'},
    },
    "zucker": {
        "rewe": {'price': 0.99, 'pack': 1000.0, 'name': 'Raffinade Zucker', 'date': '2026-12-22', 'source': 'open'},
    },
    "bruehe": {
        "aldi": {'price': 2.85, 'pack': 290.0, 'name': 'Premium Bio-Gemüsebrühe', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "broesel": {
        "aldi": {'price': 1.49, 'pack': 1000.0, 'name': 'Paniermehl', 'date': '2026-12-26', 'source': 'aldi'},
    },
    "senf": {
        "aldi": {'price': 0.59, 'pack': 250.0, 'name': 'Senf mittelscharf', 'date': '2026-12-26', 'source': 'aldi'},
        "lidl": {'price': 0.55, 'pack': 200.0, 'name': 'Senf mittelscharf', 'date': '2026-06-20', 'source': 'open'},
    },
}

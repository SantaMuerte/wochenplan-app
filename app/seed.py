"""Mitgelieferte Artikel, Rezepte und Grundeinkauf.

Wird nur beim allerersten Start in die Datendatei übernommen. Danach zählt,
was in der App geändert wurde. Mengen: Abendessen für 4,2 Erwachsenenportionen
plus Reste fürs Mittagessen am nächsten Tag. Preise: geschätzte Discounterpreise, Dez. 2026.
Darüber legen sich die Marktpreise aus marktpreise.py.
"""

import copy
import datetime as dt
import hashlib
import json

import preise
from marktpreise import QUOTES
from naehrwerte import NUTRITION

CATEGORIES = [
    "Obst & Gemüse", "Brot & Backwaren", "Kühlregal", "Fleisch & Fisch",
    "Tiefkühl", "Vorratsregal", "Getränke & Kaffee", "Sonstiges",
]

# id | Name | Einheit | Packungsgröße | Preis je Packung | Abteilung (Nummer)
_ARTICLES = """
kartoffeln|Kartoffeln|g|2500|3.00|0
zwiebeln|Zwiebeln|g|1000|1.20|0
knoblauch|Knoblauch|Stk|3|0.90|0
moehren|Möhren|g|1000|1.00|0
suppengruen|Suppengrün|Stk|1|1.50|0
zucchini|Zucchini|Stk|1|0.70|0
kuerbis|Hokkaido-Kürbis|Stk|1|2.30|0
paprika|Paprika|Stk|3|2.20|0
gurke|Salatgurke|Stk|1|0.80|0
tomaten|Tomaten|g|500|1.60|0
champignons|Champignons|g|500|2.00|0
lauch|Lauch|Stk|1|0.90|0
blumenkohl|Blumenkohl|Stk|1|2.20|0
weisskohl|Weißkohl|Stk|1|1.80|0
spargel|Spargel|g|500|4.50|0
salat|Kopfsalat|Stk|1|1.20|0
zitrone|Zitronen|Stk|1|0.40|0
bananen|Bananen|g|1000|1.70|0
aepfel|Äpfel|g|1000|2.00|0
clementinen|Clementinen|g|1000|2.00|0
obst|Obst der Saison|g|1000|2.50|0
gemuese_angebot|Salat und Gemüse nach Angebot|Stk|1|5.00|0
vollkornbrot|Vollkornbrot|Stk|1|2.00|1
toast|Toast oder Aufbackbrötchen|Stk|1|1.30|1
burgerbroetchen|Burgerbrötchen (6er)|Stk|1|1.30|1
wraps|Weizen-Wraps (8er)|Stk|1|1.50|1
milch|Milch 1,5 %|ml|1000|1.00|2
joghurt|Naturjoghurt 3,5 %|g|500|0.80|2
quark|Speisequark|g|500|1.20|2
butter|Butter|g|250|1.20|2
gouda|Gouda|g|400|3.20|2
kaesescheiben|Käsescheiben (10er)|Stk|1|1.70|2
reibekaese|Reibekäse|g|200|1.70|2
emmentaler|Emmentaler gerieben|g|200|1.70|2
hartkaese|Hartkäse am Stück|g|200|2.50|2
mozzarella|Mozzarella|Stk|1|0.90|2
feta|Hirtenkäse|g|200|1.30|2
aufschnitt|Aufschnitt (Putenbrust, Kochschinken)|Stk|1|1.50|2
aufstrich|Hummus|Stk|1|1.20|2
eier|Eier (10er)|Stk|10|3.20|2
sahne|Kochsahne|ml|200|0.80|2
schmand|Schmand|g|200|0.70|2
spaetzle|Spätzle (Kühlregal)|g|500|1.60|2
gnocchi|Gnocchi|g|500|0.90|2
haehnchenbrust|Hähnchenbrust|g|500|4.80|3
haehnchenschenkel|Hähnchenschenkel|g|2000|8.50|3
putenschnitzel|Putenschnitzel|g|1000|8.00|3
hackfleisch|Hackfleisch gemischt|g|500|4.70|3
wiener|Wiener Würstchen|Stk|1|2.80|3
fischstaebchen|Fischstäbchen (450 g)|Stk|1|2.80|4
seelachs|TK-Seelachsfilet|g|1000|7.50|4
tk_erbsen|TK-Erbsen|g|1000|1.80|4
tk_erbsen_moehren|TK-Erbsen und Möhren|g|1000|1.60|4
tk_brokkoli|TK-Brokkoli|g|1000|2.00|4
tk_rahmspinat|TK-Rahmspinat|g|1000|2.20|4
tk_blattspinat|TK-Blattspinat|g|1000|2.00|4
tk_mischgemuese|TK-Gemüsemischung|g|1000|2.00|4
tk_kraeuter|TK-Kräuter|Stk|1|0.90|4
tk_bratlinge|TK-Gemüsebratlinge|Stk|1|2.30|4
nudeln|Vollkornnudeln|g|500|0.95|5
spaghetti|Vollkorn-Spaghetti|g|500|0.95|5
lasagneplatten|Lasagneplatten|g|500|1.20|5
reis|Reis|g|1000|1.80|5
milchreis|Milchreis|g|500|0.90|5
couscous|Couscous|g|500|1.20|5
griess|Weichweizengrieß|g|500|0.70|5
rote_linsen|Rote Linsen|g|500|1.70|5
tellerlinsen|Tellerlinsen|g|500|1.30|5
kichererbsen|Kichererbsen (Dose)|Stk|1|0.80|5
kidneybohnen|Kidneybohnen (Dose)|Stk|1|0.70|5
weisse_bohnen|Weiße Bohnen (Dose)|Stk|1|0.70|5
mais|Mais (Dose)|Stk|1|0.80|5
tomaten_passiert|Passierte Tomaten (500 g)|Stk|1|0.70|5
tomaten_gehackt|Gehackte Tomaten (Dose)|Stk|1|0.60|5
kokosmilch|Kokosmilch (Dose)|Stk|1|1.10|5
apfelmus|Apfelmus (Glas)|Stk|1|0.90|5
sauerkirschen|Sauerkirschen (Glas)|Stk|1|1.80|5
rosinen|Rosinen|g|200|0.90|5
roestzwiebeln|Röstzwiebeln|Stk|1|0.90|5
hefe|Trockenhefe|Stk|1|0.50|5
thunfisch|Thunfisch (Dose)|Stk|1|1.20|5
haferflocken|Haferflocken|g|500|0.70|5
muesli|Müsli ohne Zuckerzusatz|Stk|1|2.00|5
marmelade|Marmelade oder Honig|Stk|1|1.80|5
knaecke|Knäckebrot oder Zwieback|Stk|1|0.90|5
nussmus|Nussmus oder gemahlene Nüsse|Stk|1|2.50|5
kaffee|Kaffee, ganze Bohnen (Wochenanteil)|Stk|1|4.50|6
tee|Tee (Wochenanteil)|Stk|1|1.50|6
saft|Fruchtsaft|ml|1000|1.20|6
milch_lf|Laktosefreie Milch 1,5 %|ml|1000|1.10|2
joghurt_lf|Laktosefreier Naturjoghurt|g|500|0.90|2
quark_lf|Laktosefreier Speisequark|g|250|1.00|2
butter_lf|Laktosefreie Butter|g|250|1.50|2
sahne_lf|Laktosefreie Kochsahne|ml|200|1.00|2
schmand_lf|Laktosefreier Schmand|g|200|1.00|2
mozzarella_lf|Laktosefreier Mozzarella|Stk|1|1.20|2
feta_lf|Laktosefreier Hirtenkäse|g|200|1.80|2
haferdrink|Haferdrink oder Sojadrink|ml|1000|1.00|2
sojajoghurt|Soja-Joghurtalternative natur|g|500|1.00|2
sojaquark|Soja-Quarkalternative|g|400|2.00|2
margarine|Margarine ohne Milch|g|250|0.80|2
pflanzensahne|Pflanzliche Kochcreme|ml|200|0.90|2
vegane_scheiben|Vegane Käsescheiben|g|150|1.00|2
veganer_reibekaese|Veganer Reibekäse|g|150|1.00|2
veganer_feta|Vegane Hirtenkäse-Alternative|g|150|1.80|2
salami|Salami|g|200|1.80|2
maiswaffeln|Maiswaffeln|Stk|1|0.90|5
brezeln|Salzbrezeln oder Salzstangen|Stk|1|0.90|5
cracker|Cracker|Stk|1|1.00|5
suesskartoffeln|Süßkartoffeln|g|1000|2.40|0
fladenbrot|Fladenbrot|Stk|1|1.40|1
bulgur|Bulgur|g|500|1.40|5
polenta|Polenta (Maisgrieß)|g|500|1.20|5
"""

# Milch: kuh = Milcheiweiß und Laktose, laktosefrei = nur Milcheiweiß, pruefen = je nach Marke steckt Milch drin.
# Gereifter Käse enthält von Natur aus kaum Laktose.
_MILK = {
    "kuh": "milch joghurt quark butter mozzarella feta sahne schmand tk_rahmspinat",
    "laktosefrei": "gouda kaesescheiben reibekaese emmentaler hartkaese milch_lf joghurt_lf quark_lf butter_lf sahne_lf "
                   "schmand_lf mozzarella_lf feta_lf",
    "pruefen": "vollkornbrot toast burgerbroetchen wraps aufschnitt aufstrich gnocchi wiener fischstaebchen tk_bratlinge "
               "salami maiswaffeln brezeln cracker fladenbrot "
               "tk_mischgemuese roestzwiebeln muesli knaecke nussmus broesel bruehe gewuerze margarine",
}
# Artikel: (pflanzlicher Ersatz, Menge des Ersatzes je Einheit)
_PLANT = {
    "milch": ("haferdrink", 1), "joghurt": ("sojajoghurt", 1), "quark": ("sojaquark", 1), "butter": ("margarine", 1),
    "sahne": ("pflanzensahne", 1), "schmand": ("pflanzensahne", 1), "gouda": ("vegane_scheiben", 1),
    "kaesescheiben": ("vegane_scheiben", 200), "reibekaese": ("veganer_reibekaese", 1),
    "emmentaler": ("veganer_reibekaese", 1), "hartkaese": ("veganer_reibekaese", 1),
    "mozzarella": ("veganer_reibekaese", 100), "feta": ("veganer_feta", 1), "tk_rahmspinat": ("tk_blattspinat", 1),
}


# Grundzutaten: Eine Packung hält mehrere Wochen. Auf der Liste stehen sie mit der Menge, die ihr diese
# Woche braucht, und nur dieser Anteil zählt beim Preis.
_STAPLES = """
mehl|Mehl|g|1000|0.80|5
oel|Rapsöl|ml|1000|1.80|5
zucker|Zucker|g|1000|1.00|5
bruehe|Gemüsebrühe (Pulver)|g|250|1.60|5
broesel|Paniermehl|g|400|0.60|5
senf|Senf, mild|g|200|0.60|5
essig|Essig|ml|750|0.70|5
gewuerze|Salz, Pfeffer und Gewürze (Wochenanteil)|Stk|1|2.00|5
"""

# Grundeinkauf: Artikel, Menge. "mitte" = Nachkauf zur Wochenmitte.
_BASE = """
milch 8000|joghurt 3000|quark 1000|butter 750|gouda 800|aufschnitt 2|aufstrich 2|eier 10
vollkornbrot 3|toast 2|haferflocken 1000|muesli 1|marmelade 1|bananen 2000|aepfel 3000
clementinen 2000|moehren 2000|gurke 2|paprika 3|tomaten 500|knaecke 2|nussmus 1|kaffee 1|tee 1
saft 2000|gewuerze 1|oel 100|zucker 100|gemuese_angebot 1
"""
_BASE_MID = "vollkornbrot 2|milch 4000|bananen 1000|obst 2000"

# Mengen in geschweiften Klammern in der Zubereitung rechnen sich auf die Zahl der Esser um.
# Name | Art | Beilage | Minuten | Monate ("" = immer) | Zutaten | Zubereitung | Hinweis Kleinkinder
_RECIPES = """
Spaghetti mit Linsen-Bolognese|veg|nudeln|35||spaghetti 1000, rote_linsen 400, tomaten_passiert 3, zwiebeln 200, moehren? 300, hartkaese 100, oel 30, bruehe 10|Zwiebeln und fein gewürfelte Möhren anbraten. Linsen und passierte Tomaten dazu, mit etwas Wasser 20 Minuten köcheln. Mit Spaghetti und geriebenem Käse servieren.|Portion vor dem Salzen abnehmen, Nudeln klein schneiden.
Ofengemüse mit Kartoffeln und Kräuterquark|veg|kartoffeln|55|9,10,11,12,1,2|kartoffeln 2000, zucchini? 2, kuerbis? 1, moehren? 300, quark 1000, milch 100, tk_kraeuter 1, oel 50|Alles in Spalten schneiden, mit Öl und Salz mischen und bei 200 °C 40 Minuten backen. Quark mit Milch und Kräutern glatt rühren.|Gemüse weich garen und in handliche Stücke schneiden.
Hähnchen-Reis-Pfanne mit Erbsen und Möhren|fleisch|reis|35||haehnchenbrust 500, reis 600, tk_erbsen_moehren 1000, sahne 200, zwiebeln 100, oel 30, bruehe 5|Reis kochen. Fleisch in kleinen Stücken anbraten, Zwiebeln und Gemüse dazu, mit Sahne und etwas Brühe 10 Minuten garen. Reis unterheben.|Fleisch sehr klein schneiden.
Linseneintopf mit Brot|veg|brot|50||tellerlinsen 500, suppengruen 1, kartoffeln 800, schmand 200, vollkornbrot 1, oel 20, bruehe 40|Suppengrün und Kartoffeln würfeln, anbraten. Linsen und {2000 ml} Brühe dazu und 40 Minuten kochen. Mit Schmand und Brot servieren.|Portion leicht zerdrücken.
Fischstäbchen mit Kartoffelpüree und Rahmspinat|fisch|kartoffeln|40||fischstaebchen 2, kartoffeln 2000, milch 400, butter 50, tk_rahmspinat 1000, oel 20|Kartoffeln weich kochen und mit warmer Milch und Butter stampfen. Fischstäbchen im Ofen backen, Spinat erwärmen.|Fischstäbchen auf Gräten prüfen und zerteilen.
Gemüsepizza vom Blech|veg|brot|50||hefe 1, mozzarella 3, mais? 1, paprika? 2, champignons? 250, tomaten_passiert 1, mehl 800, oel 50|Aus {800 g} Mehl, Hefe, Wasser, Öl und Salz einen Teig kneten und 45 Minuten gehen lassen. Zwei Bleche belegen und bei 220 °C 18 Minuten backen.|In Streifen schneiden, Rand weglassen, wenn er hart ist.
Tomatensuppe, danach Pfannkuchen mit Apfelmus|suess|mehl|50||eier 6, milch 750, apfelmus 1, tomaten_gehackt 2, zwiebeln 100, sahne 200, mehl 375, oel 50, bruehe 10|Zwiebeln anbraten, Tomaten und Brühe dazu, 15 Minuten kochen und mit Sahne pürieren. Aus {375 g} Mehl, Eiern und Milch Pfannkuchen backen.|Pfannkuchen gut durchbacken und einrollen.
Chili sin Carne (mild) mit Reis|veg|reis|40||kidneybohnen 2, mais? 1, tomaten_gehackt 2, rote_linsen 250, reis 600, paprika? 2, zwiebeln 200, oel 30|Zwiebeln und Paprika anbraten. Linsen, Tomaten und Wasser dazu, 20 Minuten kochen. Bohnen und Mais zugeben. Mit Reis servieren.|Bohnen zerdrücken, Schärfe erst am Tisch.
Kartoffelsuppe mit Würstchen als Einlage|fleisch|kartoffeln|45||kartoffeln 2000, suppengruen 1, schmand 200, wiener 1, oel 20, bruehe 40|Kartoffeln und Suppengrün würfeln, in {2000 ml} Brühe 25 Minuten kochen und grob pürieren. Schmand einrühren, Würstchen darin erwärmen.|Würstchen längs vierteln und klein schneiden, nie in Scheiben.
Nudeln mit Brokkoli-Käse-Soße|veg|nudeln|30||nudeln 1000, tk_brokkoli 1000, sahne 400, reibekaese 200|Nudeln kochen, Brokkoli die letzten 6 Minuten mitkochen. Sahne erhitzen, Käse darin schmelzen und alles mischen.|Brokkoliröschen eignen sich gut als Fingerfood.
Hähnchenschenkel mit Möhren und Kartoffeln|fleisch|kartoffeln|70||haehnchenschenkel 1500, kartoffeln 1800, moehren 1000, zwiebeln 200, oel 40|Gemüse mit Öl und Salz auf ein Blech geben, gewürzte Schenkel darauflegen und bei 190 °C 55 Minuten backen.|Fleisch vom Knochen lösen und auf kleine Knochen prüfen.
Kartoffelpuffer mit Apfelmus|veg|kartoffeln|50||kartoffeln 2500, eier 4, zwiebeln 200, apfelmus 2, mehl 80, oel 120|Kartoffeln und Zwiebeln reiben und gut ausdrücken. Mit Eiern und {80 g} Mehl mischen, salzen und portionsweise ausbacken.|Nicht zu knusprig backen.
Gemüse-Lasagne mit Spinat und Zucchini|veg|nudeln|75||lasagneplatten 500, tk_blattspinat 750, tomaten_passiert 2, reibekaese 200, zucchini 2, milch 750, butter 60, mehl 60, oel 20|Aus Butter, {60 g} Mehl und Milch eine helle Soße kochen. Spinat, Zucchini, Tomaten und Platten schichten, mit Käse bei 180 °C 40 Minuten backen.|Gut abkühlen lassen und klein schneiden.
Käsespätzle mit Röstzwiebeln und Salat|veg|nudeln|30||spaetzle 1000, emmentaler 400, roestzwiebeln 1, salat 1|Spätzle nach Packung garen und mit Käse in der Pfanne schmelzen. Mit Röstzwiebeln und Salat servieren.|Ohne Röstzwiebeln anbieten.
Mildes Gemüse-Curry mit Kichererbsen und Reis|veg|reis|35||kokosmilch 2, kichererbsen 2, tk_mischgemuese 1000, reis 600, zwiebeln 200, oel 30|Zwiebeln anbraten, etwas mildes Currypulver dazu. Gemüse, Kichererbsen und Kokosmilch 15 Minuten köcheln. Mit Reis servieren.|Kichererbsen zerdrücken.
Pellkartoffeln mit Kräuterquark und Rohkost|veg|kartoffeln|35||kartoffeln 2500, quark 1000, milch 100, tk_kraeuter 1, gurke? 1, moehren? 300|Kartoffeln in der Schale kochen. Quark mit Milch und Kräutern verrühren. Gurke und Möhren dazu schneiden.|Möhren fein reiben oder dünsten.
Spaghetti mit Tomaten-Gemüse-Soße|veg|nudeln|30||spaghetti 1000, tomaten_passiert 3, zucchini? 2, zwiebeln 200, moehren? 200, hartkaese 100, oel 30|Gemüse fein würfeln und anbraten, Tomaten dazu und 15 Minuten köcheln. Nach Wunsch pürieren. Mit Käse servieren.|Nudeln klein schneiden.
Seelachs aus dem Ofen mit Reis und Brokkoli|fisch|reis|40||seelachs 1000, tk_brokkoli 1000, reis 600, zitrone 1, butter 40|Aufgetauten Fisch mit Butter und Zitrone bei 180 °C 20 Minuten backen. Reis und Brokkoli garen.|Fisch sorgfältig auf Gräten prüfen.
Milchreis mit Zimt und Kirschen|suess|reis|45||milchreis 500, milch 2000, sauerkirschen 1, zucker 50|Milch aufkochen, Milchreis einrühren und bei kleiner Hitze 35 Minuten quellen lassen. Mit Zimt, Zucker und Kirschen servieren.|Kirschen auf Kerne prüfen und halbieren.
Wraps mit Bohnen, Mais, Käse und Salat|veg|brot|25||wraps 2, kidneybohnen 2, mais 1, reibekaese 200, salat 1, schmand? 200, tomaten? 250|Bohnen und Mais erwärmen und mild würzen. Wraps kurz anwärmen, alles auf den Tisch stellen und selbst füllen.|Bohnenmus in Wrapstreifen rollen.
Putenschnitzel mit Kartoffel-Gurken-Salat|fleisch|kartoffeln|55||putenschnitzel 600, eier 2, kartoffeln 2000, gurke 1, broesel 120, mehl 50, oel 120, bruehe 5, essig 40|Kartoffeln kochen und in Scheiben mit Gurke, Brühe, Essig und Öl mischen. Schnitzel panieren und durchbraten.|Schnitzel klein schneiden, Kartoffeln vor dem Anmachen abnehmen.
Nudelauflauf mit Erbsen und Käse|veg|nudeln|50||nudeln 750, tk_erbsen 500, sahne 400, eier 3, reibekaese 200|Nudeln knapp garen, mit Erbsen in eine Form geben. Sahne und Eier verrühren und darübergießen, mit Käse 30 Minuten bei 180 °C backen.|Erbsen leicht zerdrücken.
Kürbis-Kartoffel-Suppe mit Brot|veg|kartoffeln|40|9,10,11,12,1,2|kuerbis 2, kartoffeln 1000, sahne 200, zwiebeln 200, moehren? 300, vollkornbrot 1, oel 20, bruehe 30|Alles würfeln, in {1500 ml} Brühe 20 Minuten weich kochen, pürieren und Sahne einrühren.|Brot in Streifen zum Tunken.
Hähnchen-Geschnetzeltes mit Champignons und Reis|fleisch|reis|35||haehnchenbrust 500, champignons 500, sahne 400, reis 600, zwiebeln 200, oel 30|Fleisch in Streifen anbraten und herausnehmen. Zwiebeln und Pilze braten, Sahne dazu, Fleisch darin fertig garen. Mit Reis servieren.|Fleisch und Pilze klein schneiden.
Eier in milder Senfsoße mit Kartoffeln und Spinat|veg|kartoffeln|40||eier 10, kartoffeln 2000, tk_rahmspinat 1000, milch 500, butter 50, mehl 50, bruehe 5, senf 60|Eier hart kochen. Aus Butter, {50 g} Mehl, Milch und Brühe eine Soße kochen und mit mildem Senf abschmecken. Mit Kartoffeln und Spinat servieren.|Eier ganz durchgaren und zerdrücken.
Fischstäbchen mit Erbsen und Kartoffelpüree|fisch|kartoffeln|40||fischstaebchen 2, tk_erbsen 750, kartoffeln 2000, milch 400, butter 50, oel 20|Kartoffeln weich kochen und mit Milch und Butter stampfen. Fischstäbchen im Ofen backen, Erbsen garen.|Erbsen unter das Püree drücken.
Burger mit Gemüse-Bratlingen und Ofenkartoffeln|veg|brot|45||tk_bratlinge 2, burgerbroetchen 2, salat? 1, tomaten? 500, kaesescheiben? 1, kartoffeln 1200, oel 60|Kartoffelspalten bei 200 °C 35 Minuten backen, Bratlinge braten. Brötchen rösten und selbst belegen.|Bratling und weiche Kartoffeln einzeln anbieten.
Kaiserschmarrn mit Apfelmus|suess|mehl|35||eier 8, milch 600, apfelmus 1, rosinen 50, butter 50, mehl 320, zucker 30|Eier trennen, Eiweiß steif schlagen. Eigelb, Milch und {320 g} Mehl verrühren, Eischnee unterheben. In Butter backen und zerreißen.|Gut durchbacken, Rosinen weglassen oder einweichen.
Gemüsesuppe mit weißen Bohnen und Nudeln|veg|nudeln|40||suppengruen 1, weisse_bohnen 2, tomaten_gehackt 2, nudeln 400, zucchini? 1, hartkaese 100, oel 30, bruehe 40|Gemüse würfeln und anbraten, Tomaten und {2000 ml} Brühe dazu und 15 Minuten kochen. Nudeln und Bohnen 10 Minuten mitgaren.|Mit wenig Brühe als Eintopf anbieten.
Gnocchi-Pfanne mit Spinat und Hirtenkäse|veg|kartoffeln|25||gnocchi 1500, tk_blattspinat 750, tomaten? 500, feta 200, sahne 200, oel 40|Gnocchi goldbraun braten. Aufgetauten Spinat, Tomaten und Sahne dazu, 5 Minuten garen, Käse darüberbröseln.|Gnocchi vierteln.
Couscous mit Ofengemüse und Joghurtdip|veg|couscous|40||couscous 500, zucchini? 2, paprika? 3, kichererbsen 2, moehren? 400, joghurt 500, feta? 200, oel 50, bruehe 15|Gemüse und Kichererbsen mit Öl 30 Minuten bei 200 °C backen. Couscous mit Brühe quellen lassen. Joghurt mit Kräutern verrühren.|Couscous mit Joghurt mischen, Kichererbsen zerdrücken.
Rote-Linsen-Suppe mit Möhren und Brot|veg|brot|35||rote_linsen 500, moehren 700, zwiebeln 200, kokosmilch 1, zitrone 1, vollkornbrot 1, oel 30, bruehe 36|Zwiebeln und Möhren anbraten, Linsen und {1800 ml} Brühe dazu, 20 Minuten kochen. Kokosmilch zugeben und pürieren.|Dicker lassen, dann klappt es mit dem Löffel.
Blumenkohl mit Kartoffeln und Käsesoße|veg|kartoffeln|40||blumenkohl 2, kartoffeln 2000, milch 750, butter 60, reibekaese 200, mehl 60|Blumenkohl und Kartoffeln garen. Aus Butter, {60 g} Mehl und Milch eine Soße kochen und den Käse darin schmelzen.|Weiche Röschen als Fingerfood.
Gebratener Gemüsereis mit Ei|veg|reis|30||reis 750, eier 8, tk_mischgemuese 1000, lauch? 1, zwiebeln 100, oel 50|Reis kochen und abkühlen lassen. Eier als Rührei fest braten und herausnehmen. Lauch, Gemüse und Reis braten, Ei unterheben.|Ei ganz durchgaren, Sojasoße erst am Tisch.
Weißkohl-Nudel-Pfanne|veg|nudeln|40|9,10,11,12,1,2,3|nudeln 750, weisskohl 1, zwiebeln 300, moehren? 300, schmand 200, oel 40|Kohl in feine Streifen schneiden und mit Zwiebeln und Möhren 20 Minuten weich schmoren. Nudeln und Schmand unterheben.|Kohl sehr weich garen, kleine Portion.
Spaghetti Bolognese|fleisch|nudeln|45||hackfleisch 500, spaghetti 1000, tomaten_passiert 3, zwiebeln 200, moehren? 400, hartkaese 100, oel 20|Hackfleisch krümelig braten. Zwiebeln und Möhren fein gewürfelt mitbraten, Tomaten dazu und 25 Minuten köcheln.|Nudeln klein schneiden.
Kartoffel-Lauch-Auflauf mit Käse|veg|kartoffeln|70||kartoffeln 2000, lauch 3, sahne 400, reibekaese 200, eier 2|Kartoffeln in dünne Scheiben hobeln, mit Lauch schichten. Sahne und Eier darübergießen, mit Käse 50 Minuten bei 180 °C backen.|Auf weiche Kartoffeln achten.
Grießbrei mit Obst, vorher Gemüsesticks|suess|mehl|25||griess 350, milch 2500, obst 1000, gurke? 1, paprika? 1, zucker 60|Milch aufkochen, Grieß einrühren und unter Rühren 5 Minuten quellen lassen. Mit klein geschnittenem Obst servieren.|Harte Rohkost für die Kleinen dünsten.
Thunfisch-Nudeln mit Tomaten und Mais|fisch|nudeln|25||nudeln 1000, thunfisch 3, tomaten_passiert 2, mais? 1, zwiebeln 200, schmand 200, oel 30|Zwiebeln anbraten, Tomaten dazu und 10 Minuten köcheln. Thunfisch, Mais und Schmand unterrühren und mit Nudeln mischen.|Soße gut mit den Nudeln mischen.
Fisch-Gemüse-Topf mit Kartoffeln|fisch|kartoffeln|40||seelachs 750, kartoffeln 1500, suppengruen 1, sahne 200, tk_kraeuter 1, vollkornbrot 1, oel 20, bruehe 30|Kartoffeln und Suppengrün in {1500 ml} Brühe 20 Minuten garen. Fisch in Stücken 8 Minuten darin ziehen lassen, Sahne und Kräuter dazu. Mit Brot servieren.|Fisch sorgfältig auf Gräten prüfen.
Shakshuka mild mit Brot|veg|brot|30||eier 10, tomaten_gehackt 3, paprika? 3, zwiebeln 200, feta? 200, vollkornbrot 1, oel 40|Zwiebeln und Paprika weich braten, Tomaten 10 Minuten einkochen. Mulden formen, Eier hineinschlagen und zugedeckt ganz stocken lassen.|Eigelb muss fest sein.
Spargel mit Kartoffeln und Rührei|veg|kartoffeln|50|4,5,6|spargel 1500, kartoffeln 2000, eier 10, butter 100|Spargel schälen und 15 Minuten kochen, Kartoffeln garen. Eier fest stocken lassen, zerlassene Butter dazu.|Spargel weich kochen und in kurze Stücke schneiden.
Hackbällchen mit Möhrengemüse und Püree|fleisch|kartoffeln|55||hackfleisch 500, eier 1, moehren 1000, kartoffeln 2000, milch 400, butter 50, broesel 60, oel 40, bruehe 5|Hackfleisch mit Ei und Paniermehl zu Bällchen formen und durchbraten. Möhren in etwas Brühe dünsten. Kartoffeln mit Milch und Butter stampfen.|Bällchen zerteilen.
Kartoffelgulasch mit Paprika und Brot|veg|kartoffeln|45||kartoffeln 2500, zwiebeln 400, paprika? 3, tomaten_passiert 1, vollkornbrot 1, oel 40, bruehe 20|Zwiebeln und Paprika anbraten, Kartoffelwürfel dazu. Mit Tomaten und {1000 ml} Brühe 25 Minuten schmoren, mild mit Paprikapulver würzen. Mit Brot servieren.|Kartoffeln zerdrücken, Paprika sehr weich garen.
Mildes Linsen-Kartoffel-Curry mit Erbsen|veg|kartoffeln|35||rote_linsen 300, kartoffeln 1800, tk_erbsen 500, kokosmilch 1, zwiebeln 200, oel 30, bruehe 20|Zwiebeln anbraten, etwas mildes Currypulver dazu. Kartoffelwürfel, Linsen und {1000 ml} Brühe 20 Minuten kochen. Erbsen und Kokosmilch 5 Minuten mitgaren.|Erbsen und Kartoffeln zerdrücken.
Nudeln mit Erbsen-Zitronen-Soße|veg|nudeln|25||nudeln 1000, tk_erbsen 750, zitrone 1, hartkaese 100, zwiebeln 100, oel 60, bruehe 5|Zwiebeln anbraten, Erbsen mit etwas Brühe 8 Minuten garen. Die Hälfte mit Öl und Zitronensaft pürieren und alles mit den Nudeln mischen. Mit Käse servieren.|Alle Erbsen pürieren.
Weiße-Bohnen-Eintopf mit Möhren und Kartoffeln|veg|brot|40||weisse_bohnen 3, moehren 600, kartoffeln 1200, zwiebeln 200, vollkornbrot 1, oel 30, bruehe 30|Zwiebeln, Möhren und Kartoffeln würfeln und anbraten. Mit {1500 ml} Brühe 20 Minuten kochen, Bohnen 5 Minuten mitgaren. Mit Brot servieren.|Bohnen und Gemüse zerdrücken.
Couscous-Pfanne mit Erbsen, Möhren und Kichererbsen|veg|couscous|25||couscous 600, tk_erbsen_moehren 1000, kichererbsen 2, zwiebeln 200, oel 40, bruehe 15|Zwiebeln und Gemüse anbraten, Kichererbsen dazu. Couscous mit heißer Brühe quellen lassen und unterheben.|Kichererbsen zerdrücken, Couscous etwas feuchter lassen.
Weißkohleintopf mit Kartoffeln und Tomaten|veg|kartoffeln|50|9,10,11,12,1,2,3|weisskohl 1, kartoffeln 1500, moehren? 400, tomaten_gehackt 2, zwiebeln 200, vollkornbrot 1, oel 30, bruehe 30|Kohl in feine Streifen schneiden und mit Zwiebeln und Möhren anbraten. Kartoffeln, Tomaten und {1500 ml} Brühe dazu und 35 Minuten kochen. Mit Brot servieren.|Kohl sehr weich garen, kleine Portion.
Möhren-Kartoffel-Stampf mit gebratenen Eiern|veg|kartoffeln|40||kartoffeln 2000, moehren 1200, eier 10, milch 300, butter 40, oel 20|Kartoffeln und Möhren weich kochen und mit Milch und Butter stampfen. Eier von beiden Seiten durchbraten.|Eigelb muss fest sein, Ei klein schneiden.
Linsenreis mit Möhren und Röstzwiebeln|veg|reis|45||reis 500, tellerlinsen 300, moehren 600, zwiebeln 200, roestzwiebeln? 1, oel 40, bruehe 15|Linsen 15 Minuten vorkochen. Zwiebeln und Möhren anbraten, Reis, Linsen und {1200 ml} Brühe dazu und 20 Minuten garen. Mit Röstzwiebeln bestreuen.|Ohne Röstzwiebeln anbieten, Linsen zerdrücken.
Seelachs mit Kartoffeln und Tomaten vom Blech|fisch|kartoffeln|55||seelachs 750, kartoffeln 2200, tomaten_gehackt 2, zwiebeln 200, oel 50|Kartoffelscheiben mit Öl bei 200 °C 25 Minuten backen. Aufgetauten Fisch, Zwiebeln und Tomaten darauf verteilen und 20 Minuten weiterbacken.|Fisch sorgfältig auf Gräten prüfen.
Nudeln mit Seelachs in Tomatensoße|fisch|nudeln|35||nudeln 1000, seelachs 750, tomaten_passiert 2, moehren? 300, zwiebeln 200, oel 30|Zwiebeln und fein geriebene Möhren anbraten, Tomaten dazu und 10 Minuten köcheln. Fischstücke 8 Minuten darin garen und mit Nudeln mischen.|Fisch sorgfältig auf Gräten prüfen.
Fischfrikadellen mit Erbsen und Reis|fisch|reis|40||seelachs 750, eier 2, broesel 100, tk_erbsen 750, reis 600, oel 60, zitrone 1|Aufgetauten Fisch gut ausdrücken, fein hacken und mit Eiern und Paniermehl zu Frikadellen formen. Durchbraten, dazu Reis und Erbsen garen.|Fisch vor dem Hacken auf Gräten prüfen, Erbsen zerdrücken.
Gemüse-Kartoffel-Omelett aus dem Ofen|veg|kartoffeln|50||kartoffeln 1800, eier 10, tk_mischgemuese 750, zwiebeln 100, oel 40|Kartoffeln vorkochen, in Scheiben schneiden und mit Gemüse und Zwiebeln anbraten. Verquirlte Eier darübergießen und bei 180 °C 25 Minuten fest stocken lassen.|In Streifen schneiden, Ei ganz durchgaren.
Blumenkohl-Kichererbsen-Curry mit Reis|veg|reis|40||blumenkohl 1, kichererbsen 2, kokosmilch 1, tomaten_gehackt 1, reis 600, zwiebeln 200, oel 30|Zwiebeln anbraten, etwas mildes Currypulver dazu. Blumenkohlröschen, Tomaten und Kokosmilch 15 Minuten köcheln, Kichererbsen erwärmen. Mit Reis servieren.|Röschen weich garen, Kichererbsen zerdrücken.
Reispfanne mit Hackfleisch und Weißkohl|fleisch|reis|45|9,10,11,12,1,2,3|hackfleisch 500, weisskohl 1, reis 600, moehren? 300, zwiebeln 200, oel 20, bruehe 10|Hackfleisch krümelig durchbraten. Zwiebeln, Möhren und feine Kohlstreifen dazu und mit etwas Brühe 20 Minuten schmoren. Gekochten Reis unterheben.|Kohl sehr weich garen, kleine Portion.
Apfel-Hafer-Auflauf, vorher Möhrensticks|suess|hafer|50||haferflocken 500, aepfel 1200, milch 1000, eier 4, zucker 40, moehren? 400|Apfelwürfel, Haferflocken, Milch, Eier, Zucker und Zimt mischen und bei 180 °C 35 Minuten backen.|Möhren dünsten statt roh geben.
Zucchini-Reis-Auflauf mit Tomaten|veg|reis|55|6,7,8,9|zucchini 4, reis 500, tomaten_gehackt 2, eier 4, reibekaese 200, zwiebeln 200, oel 30|Reis knapp garen. Zucchini und Zwiebeln anbraten, mit Reis, Tomaten und Eiern mischen, Käse darüber und bei 180 °C 30 Minuten backen.|Zucchini weich garen.
Nudeln mit Tomaten-Kichererbsen-Soße|veg|nudeln|30||nudeln 1000, kichererbsen 2, tomaten_passiert 3, moehren? 300, zwiebeln 200, oel 40|Zwiebeln und fein gewürfelte Möhren anbraten, Tomaten dazu und 15 Minuten köcheln. Kichererbsen zur Hälfte zerdrücken und unterrühren.|Alle Kichererbsen zerdrücken, Nudeln klein schneiden.
Kartoffelpfanne mit Ei und Erbsen|veg|kartoffeln|30||kartoffeln 2200, eier 8, tk_erbsen 750, zwiebeln 200, oel 50|Kartoffeln in kleine Würfel schneiden und in Öl 15 Minuten goldbraun braten. Zwiebeln und Erbsen dazu und 5 Minuten mitbraten. Verquirlte Eier darübergeben und fest stocken lassen.|
Hähnchen mit Brokkoli und Reis|fleisch|reis|30||haehnchenbrust 500, tk_brokkoli 1000, reis 600, zwiebeln 100, oel 40, bruehe 10|Reis kochen. Fleisch in Streifen durchbraten und herausnehmen. Zwiebeln und Brokkoli mit etwas Brühe 8 Minuten dünsten, Fleisch wieder dazugeben und mit Reis servieren.|
Nudeln mit Hackfleisch und Erbsen|fleisch|nudeln|25||nudeln 900, hackfleisch 500, tk_erbsen 750, tomaten_passiert 1, zwiebeln 200, oel 10|Hackfleisch mit Zwiebeln krümelig durchbraten. Tomaten und Erbsen dazu und 8 Minuten köcheln. Mit den gekochten Nudeln mischen.|
Reispfanne mit Bohnen und Mais|veg|reis|25||reis 600, kidneybohnen 2, mais 1, tomaten_gehackt 1, paprika? 2, zwiebeln 200, oel 40|Reis kochen. Zwiebeln und Paprika anbraten, Tomaten, Bohnen und Mais dazu und 8 Minuten köcheln. Reis unterheben und mild würzen.|
Rührei mit Spinat und Kartoffeln|veg|kartoffeln|30||eier 12, tk_rahmspinat 1000, kartoffeln 2000, oel 30|Kartoffeln kochen und Spinat erwärmen. Eier verquirlen, salzen und in Öl ganz stocken lassen.|
Bohnenpfanne mit Tomaten und Kartoffeln|veg|kartoffeln|30||kartoffeln 2000, weisse_bohnen 3, tomaten_gehackt 2, zwiebeln 200, oel 50|Kartoffelwürfel in Öl 15 Minuten braten. Zwiebeln kurz mitbraten, Tomaten und Bohnen dazu und 8 Minuten köcheln.|
Fischstäbchen mit Ofenkartoffeln und Gurkensalat|fisch|kartoffeln|40||fischstaebchen 2, kartoffeln 2000, gurke 2, oel 50, essig 30|Kartoffelspalten mit Öl bei 200 °C 30 Minuten backen, Fischstäbchen die letzten 15 Minuten mitbacken. Gurke in Scheiben mit Essig und Öl anmachen.|
Hafer-Pfannkuchen mit Apfelmus|suess|hafer|30||haferflocken 300, mehl 150, eier 5, milch 750, apfelmus 2, oel 40|Haferflocken in der Milch 10 Minuten quellen lassen. {150 g} Mehl und Eier unterrühren und kleine Pfannkuchen backen. Mit Apfelmus servieren.|
Couscous-Salat mit Kichererbsen und Gurke|veg|couscous|20||couscous 600, kichererbsen 2, gurke 1, tomaten? 500, paprika? 2, zitrone 1, oel 60, bruehe 15|Couscous mit heißer Brühe quellen lassen. Gemüse klein schneiden, mit Kichererbsen, Öl und Zitronensaft untermischen.|
Nudelsuppe mit Gemüse und Ei|veg|nudeln|30||nudeln 500, suppengruen 1, tk_erbsen_moehren 750, eier 8, vollkornbrot 1, oel 20, bruehe 40|Suppengrün würfeln und anbraten, {2000 ml} Brühe dazu und 10 Minuten kochen. Nudeln und Gemüse 10 Minuten mitgaren. Hartgekochte Eier und Brot dazu.|
Ofenkartoffeln mit Kräuterquark und Gurkensalat|veg|kartoffeln|40||kartoffeln 2500, quark 1000, milch 100, tk_kraeuter 1, gurke 2, oel 50, essig 30|Kartoffeln halbieren, mit Öl und Salz auf ein Blech setzen und bei 200 °C 30 Minuten backen. Quark mit Milch und Kräutern verrühren. Gurken in Scheiben mit Essig und Öl anmachen.|
Nudeln mit Brokkoli-Tomaten-Soße|veg|nudeln|25||nudeln 1000, tk_brokkoli 1000, tomaten_passiert 2, zwiebeln 200, hartkaese 100, oel 40|Zwiebeln anbraten, Tomaten dazu und 10 Minuten köcheln. Brokkoli die letzten 5 Minuten mit den Nudeln kochen, abgießen und mit der Soße mischen. Mit Käse servieren.|
Wraps mit Hähnchen und Gemüse|fleisch|wraps|25||wraps 2, haehnchenbrust 500, paprika 3, mais? 1, salat 1, joghurt? 500, oel 30|Hähnchen in Streifen durchbraten und mild würzen. Paprika in Streifen kurz mitbraten. Joghurt salzen, alles auf den Tisch stellen und selbst füllen.|
Seelachs mit Zitronenreis und Erbsen|fisch|reis|30||seelachs 750, reis 600, tk_erbsen 750, zitrone 1, butter 40, mehl 40, oel 40|Reis kochen und Erbsen garen. Aufgetauten Fisch salzen, in {40 g} Mehl wenden und in Öl von beiden Seiten durchbraten. Reis mit Butter und Zitronensaft abschmecken.|
Schneller Linseneintopf mit Gemüse und Brot|veg|brot|30||rote_linsen 500, suppengruen 1, kartoffeln 800, vollkornbrot 1, oel 30, bruehe 40, essig 20|Suppengrün und Kartoffeln klein würfeln und anbraten. Linsen und {2000 ml} Brühe dazu und 18 Minuten kochen. Mit Essig abschmecken und mit Brot servieren.|
Süßkartoffelpfanne mit Spinat und Hirtenkäse|veg|suesskartoffeln|30||suesskartoffeln 2000, tk_blattspinat 750, feta 200, zwiebeln 200, fladenbrot? 1, oel 50|Süßkartoffeln klein würfeln und in Öl 12 Minuten braten. Zwiebeln und aufgetauten Spinat dazu und 6 Minuten garen. Käse darüberbröseln, dazu Fladenbrot.|
Bulgurpfanne mit Paprika und Hirtenkäse|veg|bulgur|25||bulgur 600, paprika 3, zucchini? 2, tomaten_gehackt 1, feta 200, zwiebeln 200, oel 40, bruehe 15|Zwiebeln und Gemüse anbraten. Bulgur, Tomaten und {1000 ml} Brühe dazu und zugedeckt 12 Minuten quellen lassen. Käse darüberbröseln.|
Bulgursalat mit Gurke, Tomaten und Ei|veg|bulgur|25||bulgur 600, gurke 2, tomaten 750, eier 8, zitrone 1, tk_kraeuter? 1, oel 60, bruehe 15|Bulgur in {1200 ml} Brühe 10 Minuten garen und abkühlen lassen. Gurken und Tomaten würfeln und mit Kräutern, Öl und Zitronensaft untermischen. Mit hartgekochten Eiern servieren.|
Cremige Polenta mit Champignons und Spinat|veg|polenta|25||polenta 500, milch 1000, champignons 750, tk_blattspinat 500, zwiebeln 200, hartkaese 100, oel 40, bruehe 20|Milch und {1200 ml} Brühe aufkochen, Polenta einrühren und bei kleiner Hitze 8 Minuten quellen lassen. Pilze und Zwiebeln anbraten, Spinat dazu und 6 Minuten garen. Mit Käse servieren.|
Polenta mit Tomaten-Zucchini-Gemüse|veg|polenta|30||polenta 500, zucchini 4, tomaten_gehackt 2, weisse_bohnen? 1, reibekaese 200, zwiebeln 200, oel 40, bruehe 30|Zwiebeln und Zucchini anbraten, Tomaten und Bohnen dazu und 12 Minuten schmoren. Polenta in {2200 ml} Brühe einrühren, 8 Minuten quellen lassen und den Käse unterrühren.|
Schnelle Fladenbrot-Pizza mit Champignons und Paprika|veg|fladenbrot|25||fladenbrot 3, tomaten_passiert 1, reibekaese 200, champignons 500, paprika? 2, mais? 1, oel 20|Fladenbrote waagerecht halbieren und mit gewürzten Tomaten bestreichen. Mit Gemüse und Käse belegen und bei 220 °C 12 Minuten backen.|
Gefülltes Fladenbrot mit Hähnchen und Krautsalat|fleisch|fladenbrot|30||fladenbrot 3, haehnchenbrust 500, weisskohl 1, gurke? 1, joghurt? 500, oel 50, essig 40|Kohl sehr fein hobeln, mit Salz, Essig und Öl kräftig durchkneten. Hähnchen in Streifen durchbraten. Fladenbrote anwärmen und mit Fleisch, Krautsalat, Gurke und Joghurt füllen.|
Gnocchi mit Tomaten und Zucchini|veg|gnocchi|20||gnocchi 1500, zucchini 3, tomaten_gehackt 2, zwiebeln 200, mozzarella? 2, oel 40|Gnocchi goldbraun braten und herausnehmen. Zwiebeln und Zucchini anbraten, Tomaten dazu und 8 Minuten köcheln. Gnocchi und Mozzarella unterheben.|
Gnocchi mit Brokkoli und Käsesoße|veg|gnocchi|20||gnocchi 1500, tk_brokkoli 1000, sahne 400, reibekaese 150, zwiebeln 100, oel 40|Brokkoli in wenig Wasser 6 Minuten garen. Zwiebeln und Gnocchi anbraten, Sahne dazu und den Käse darin schmelzen. Brokkoli unterheben.|
Ofen-Süßkartoffeln mit Bohnen und Mais|veg|suesskartoffeln|40||suesskartoffeln 2200, kidneybohnen 2, mais 1, tomaten_gehackt 1, schmand? 200, salat? 1, oel 40|Süßkartoffeln in Spalten mit Öl und Salz bei 200 °C 30 Minuten backen. Bohnen, Mais und Tomaten mild gewürzt 8 Minuten köcheln. Mit Schmand und Salat servieren.|
Bratkartoffeln mit Spiegelei und Gurkensalat|veg|kartoffeln|35||kartoffeln 2200, eier 10, gurke 2, zwiebeln 200, oel 70, essig 30|Kartoffeln in dünne Scheiben schneiden und in Öl zugedeckt 10 Minuten, dann offen 10 Minuten braten, Zwiebeln zum Schluss dazu. Eier durchbraten. Gurken mit Essig und Öl anmachen.|
Lauch-Kartoffel-Suppe mit Hackfleisch|fleisch|kartoffeln|35||hackfleisch 500, lauch 3, kartoffeln 1200, schmand 200, vollkornbrot? 1, oel 10, bruehe 30|Hackfleisch krümelig durchbraten. Lauch und Kartoffelwürfel dazu, mit {1500 ml} Brühe 18 Minuten kochen. Schmand einrühren und mit Brot servieren.|
Blumenkohlcremesuppe mit Kräutern und Brot|veg|brot|30||blumenkohl 2, kartoffeln 600, sahne 200, tk_kraeuter 1, vollkornbrot 1, zwiebeln 200, oel 30, bruehe 40|Zwiebeln anbraten, Blumenkohl und Kartoffelwürfel dazu und in {2000 ml} Brühe 18 Minuten weich kochen. Mit Sahne pürieren, Kräuter darüber und mit Brot servieren.|
Tomatensuppe mit Bulgur und weißen Bohnen|veg|bulgur|25||tomaten_passiert 3, weisse_bohnen 2, bulgur 300, zwiebeln 200, moehren? 300, oel 40, bruehe 30|Zwiebeln und fein gewürfelte Möhren anbraten. Tomaten, Bulgur und {1500 ml} Brühe dazu und 15 Minuten köcheln. Bohnen darin erwärmen.|
Spätzle mit Champignonrahm und Salat|veg|nudeln|25||spaetzle 1000, champignons 1000, sahne 400, zwiebeln 200, salat 1, oel 40, essig 20|Pilze und Zwiebeln kräftig anbraten, Sahne dazu und 5 Minuten köcheln. Spätzle nach Packung garen und untermischen. Salat mit Essig und Öl anmachen.|
Wraps mit Rührei, Spinat und Käse|veg|wraps|20||wraps 2, eier 10, tk_blattspinat 500, reibekaese 150, tomaten? 500, oel 30|Aufgetauten Spinat dünsten, verquirlte Eier dazugeben und ganz stocken lassen. Mit Käse und Tomaten in die Wraps füllen, einrollen und kurz anbraten.|
Fisch-Wraps mit Krautsalat|fisch|wraps|25||seelachs 750, wraps 2, weisskohl 1, joghurt? 500, zitrone 1, oel 60, essig 40|Kohl sehr fein hobeln, mit Salz, Essig und Öl durchkneten. Aufgetauten Fisch in Streifen durchbraten. Joghurt mit Zitronensaft verrühren, alles selbst einrollen.|
Linsen-Bulgur mit Möhren und Joghurt|veg|bulgur|30||bulgur 400, rote_linsen 300, moehren 800, joghurt? 500, zwiebeln 200, oel 50, bruehe 20|Zwiebeln und geraspelte Möhren anbraten. Linsen, Bulgur und {1500 ml} Brühe dazu und zugedeckt 14 Minuten quellen lassen. Mit Joghurt servieren.|
Süßkartoffel-Kokos-Suppe mit Fladenbrot|veg|fladenbrot|30||suesskartoffeln 1500, rote_linsen 250, kokosmilch 1, zwiebeln 200, fladenbrot 2, oel 30, bruehe 30|Zwiebeln und Süßkartoffelwürfel anbraten, Linsen und {1500 ml} Brühe dazu und 18 Minuten kochen. Kokosmilch zugeben, pürieren und mit Fladenbrot servieren.|
Couscous mit Hähnchen und Zucchini|fleisch|couscous|25||couscous 600, haehnchenbrust 500, zucchini 3, tomaten_gehackt 1, zwiebeln 200, oel 40, bruehe 15|Hähnchen in Würfeln durchbraten und herausnehmen. Zwiebeln und Zucchini anbraten, Tomaten dazu und 6 Minuten köcheln. Couscous mit heißer Brühe quellen lassen, alles mischen.|
Fischstäbchen-Wraps mit Salat und Gurke|fisch|wraps|20||fischstaebchen 2, wraps 2, salat 1, gurke 1, joghurt? 500, tk_kraeuter? 1, oel 20|Fischstäbchen im Ofen backen. Joghurt mit Kräutern verrühren. Wraps anwärmen und mit Fischstäbchen, Salat, Gurke und Joghurt füllen.|
Quarkkeulchen mit Apfelmus|suess|kartoffeln|35||kartoffeln 1000, quark 500, eier 2, mehl 200, zucker 30, apfelmus 1, oel 60|Kartoffeln weich kochen und zerdrücken. Mit Quark, Eiern, {200 g} Mehl und Zucker verkneten, kleine Fladen formen und in Öl durchbraten. Mit Apfelmus servieren.|
Arme Ritter mit gebratenen Äpfeln|suess|brot|20||toast 1, eier 5, milch 500, aepfel 1200, butter 40, zucker 20, oel 30|Eier mit Milch verquirlen, Brotscheiben darin wenden und in Öl goldbraun durchbraten. Apfelspalten mit Butter, Zucker und Zimt weich dünsten und dazu servieren.|
Polenta mit Linsen-Tomaten-Soße|veg|polenta|25||polenta 500, rote_linsen 300, tomaten_passiert 2, moehren? 200, zwiebeln 200, oel 40, bruehe 30|Zwiebeln und fein geriebene Möhren anbraten. Linsen, Tomaten und etwas Wasser dazu und 15 Minuten köcheln. Polenta in {2200 ml} Brühe einrühren und 8 Minuten quellen lassen.|
Kartoffelsalat mit Ei und Gurke|veg|kartoffeln|35||kartoffeln 2200, eier 8, gurke 2, zwiebeln 100, senf 30, oel 70, essig 50, bruehe 5|Kartoffeln in der Schale kochen, pellen und in Scheiben schneiden. Aus Brühe, Senf, Essig und Öl eine Marinade rühren und mit Gurke und Zwiebeln untermischen. Mit hartgekochten Eiern servieren.|
Bulgur mit Weißkohl und Tomaten|veg|bulgur|30|9,10,11,12,1,2,3|bulgur 500, weisskohl 1, tomaten_gehackt 2, zwiebeln 200, oel 50, bruehe 20|Kohl in feine Streifen schneiden und mit den Zwiebeln 12 Minuten kräftig anbraten. Bulgur, Tomaten und {900 ml} Brühe dazu und zugedeckt 12 Minuten quellen lassen.|
Fladenbrot mit Linsencreme und Gurkensalat|veg|fladenbrot|25||fladenbrot 2, rote_linsen 450, gurke 2, zitrone 1, tk_kraeuter? 1, oel 70, essig 20|Linsen in wenig Wasser 12 Minuten weich kochen und mit Öl, Zitronensaft und mildem Paprikapulver pürieren. Gurken mit Essig und Kräutern anmachen. Mit warmem Fladenbrot servieren.|
Wraps mit Linsen, Möhren und Krautsalat|veg|wraps|25|9,10,11,12,1,2,3|wraps 2, rote_linsen 350, moehren 400, weisskohl 1, joghurt? 250, oel 60, essig 40|Kohl fein hobeln und mit Salz, Essig und Öl durchkneten. Geriebene Möhren anbraten, Linsen mit etwas Wasser dazu und 12 Minuten garen, mild würzen. Alles in die Wraps füllen.|
Gnocchi-Pfanne mit Erbsen und Zitrone|veg|gnocchi|20||gnocchi 1500, tk_erbsen 750, zitrone 1, zwiebeln 200, hartkaese 100, oel 50|Gnocchi goldbraun braten. Zwiebeln und Erbsen dazu und 6 Minuten garen. Mit Zitronensaft abschmecken und mit Käse servieren.|
Blumenkohl-Couscous mit Zitrone und Ei|veg|couscous|25||couscous 600, blumenkohl 1, eier 8, zitrone 1, zwiebeln 200, tk_kraeuter? 1, oel 60, bruehe 15|Blumenkohl in kleinen Röschen mit Zwiebeln in Öl 10 Minuten braten. Couscous mit heißer Brühe quellen lassen und mit Zitronensaft und Kräutern untermischen. Mit hartgekochten Eiern servieren.|
"""


# Zutaten mit "opt" dürfen wegfallen, wenn sie jemandem nicht schmecken.
# In der Rezeptliste steht dafür ein Fragezeichen, diese hier sind es überall:
ALWAYS_OPTIONAL = {"zwiebeln", "hartkaese", "zitrone", "rosinen"}

LEGUMES = {"rote_linsen", "tellerlinsen", "kichererbsen", "kidneybohnen", "weisse_bohnen", "tk_erbsen"}
READY_MADE = {"fischstaebchen", "wiener", "tk_bratlinge"}

# Obst und Gemüse, das nicht in Gramm gezählt wird oder in anderen Abteilungen liegt: Gramm je Einheit
PRODUCE_GRAMS = {
    "zucchini": 250, "kuerbis": 1000, "paprika": 160, "gurke": 400, "lauch": 200, "blumenkohl": 800,
    "weisskohl": 1200, "salat": 250, "suppengruen": 500, "gemuese_angebot": 2000, "mais": 285,
    "tomaten_passiert": 500, "tomaten_gehackt": 400, "sauerkirschen": 350, "tk_erbsen": 1,
    "tk_erbsen_moehren": 1, "tk_brokkoli": 1, "tk_rahmspinat": 1, "tk_blattspinat": 1, "tk_mischgemuese": 1,
}
NOT_PRODUCE = {"kartoffeln"}

# Mittagessen, wenn es keine passenden Reste gibt. Dahinter die nötigen Artikel.
LUNCHES = [
    ("Vollkornbrot mit Hummus und Gurke", ["vollkornbrot", "aufstrich", "gurke"]),
    ("Rührei mit Vollkornbrot und Tomaten", ["eier", "vollkornbrot", "tomaten"]),
    ("Käsebrote mit Möhren und Apfelspalten", ["vollkornbrot", "gouda", "moehren", "aepfel"]),
    ("Quark mit Haferflocken, Apfel und Banane", ["quark", "haferflocken", "aepfel", "bananen"]),
    ("Knäckebrot mit Hummus und Paprikastreifen", ["knaecke", "aufstrich", "paprika"]),
    ("Omelett mit Tomaten und Toast", ["eier", "tomaten", "toast"]),
    ("Vollkornbrot mit Nussmus, Banane und Möhrensticks", ["vollkornbrot", "nussmus", "bananen", "moehren"]),
]

# Bausteine einer Brotzeit. Aus ihren Preisen wird der Mittelwert für den Abend berechnet, vorgegeben wird keine.
# Mengen für 4,2 Erwachsenenportionen. Baustein | Sorte | Zutaten | Monate ("" = immer)
# "belag_ohne" springt ein, wenn Käse nicht geht.
_SUPPER = """
brot|Vollkornbrot|vollkornbrot 0.7|
brot|Vollkornbrot|vollkornbrot 0.7|
brot|Brötchen oder Toast|toast 0.7|
belag|Gouda|gouda 140|
belag|Hirtenkäse|feta 150|
belag|Käse und Aufschnitt|gouda 80, aufschnitt 0.5|
belag|Käsescheiben|kaesescheiben 0.7|
belag|Gouda und Hummus|gouda 90, aufstrich 0.4|
belag|Käse und hartgekochten Eiern|gouda 80, eier 4|
belag|Gouda und Salami|gouda 90, salami 80|
belag|Hirtenkäse und Hummus|feta 100, aufstrich 0.4|
belag_ohne|Hummus|aufstrich 0.8|
belag_ohne|hartgekochten Eiern|eier 5|
belag_ohne|Nussmus|nussmus 0.5|
gemuese|Gurke|gurke 1|
gemuese|Möhrensticks|moehren 450|
gemuese|Tomaten|tomaten 400|
gemuese|Paprika|paprika 2|
gemuese|Gurke und Tomaten|gurke 0.5, tomaten 200|
gemuese|Paprika und Möhren|paprika 1, moehren 250|
obst|Äpfel|aepfel 300|
obst|Clementinen|clementinen 300|11,12,1,2
obst|Bananen|bananen 300|
obst|Obst der Saison|obst 300|
knabbern|Maiswaffeln|maiswaffeln 0.5|
knabbern|Salzbrezeln|brezeln 0.25|
knabbern|Knäckebrot|knaecke 0.25|
knabbern|Cracker|cracker 0.25|
"""

# Pausenbox und Snack für Schulkinder
BOXES = [
    ("Vollkornbrot mit Käse, dazu Möhrensticks", ["vollkornbrot", "gouda", "moehren"]),
    ("Haferflocken-Bananen-Taler aus dem Ofen", ["haferflocken", "bananen"]),
    ("Knäckebrot mit Hummus, dazu Apfelspalten", ["knaecke", "aufstrich", "aepfel"]),
    ("Gurkenschiffchen mit Hummus gefüllt", ["gurke", "aufstrich"]),
    ("Naturjoghurt mit Haferflocken und Banane", ["joghurt", "haferflocken", "bananen"]),
    ("Hartgekochtes Ei, Vollkornbrot und Clementine", ["eier", "vollkornbrot", "clementinen"]),
    ("Toastrolle mit Nussmus und Banane", ["toast", "nussmus", "bananen"]),
    ("Paprikastreifen und Möhrensticks mit Hummus zum Dippen", ["paprika", "moehren", "aufstrich"]),
    ("Vollkornbrot mit Aufschnitt und Gurkenscheiben", ["vollkornbrot", "aufschnitt", "gurke"]),
    ("Apfelringe mit Nussmus bestrichen", ["aepfel", "nussmus"]),
    ("Käsewürfel, Knäckebrot und Tomaten", ["gouda", "knaecke", "tomaten"]),
    ("Müsli mit geriebenem Apfel im Schraubglas", ["muesli", "aepfel"]),
    ("Mini-Pfannkuchen aus Banane und Ei", ["bananen", "eier"]),
    ("Vollkornbrot mit Hummus und Paprika", ["vollkornbrot", "aufstrich", "paprika"]),
    ("Quark mit Apfelstücken und Haferflocken", ["quark", "aepfel", "haferflocken"]),
    ("Rührei-Streifen im Toastbrot, dazu Tomaten", ["eier", "toast", "tomaten"]),
    ("Clementinenspalten und Knäckebrot mit Nussmus", ["clementinen", "knaecke", "nussmus"]),
    ("Möhren-Apfel-Rohkost mit Vollkornbrot", ["moehren", "aepfel", "vollkornbrot"]),
    ("Sandwich mit Ei und Gurke", ["toast", "eier", "gurke"]),
    ("Overnight Oats mit Apfel und Zimt", ["haferflocken", "aepfel", "milch"]),
    ("Sternchenbrote, mit Plätzchenform ausgestochen, mit Aufschnitt", ["vollkornbrot", "aufschnitt"]),
    ("Obstspieße mit Banane, Apfel und Clementine", ["bananen", "aepfel", "clementinen"]),
    ("Knäckebrot mit Aufschnitt, dazu Paprikastreifen", ["knaecke", "aufschnitt", "paprika"]),
    ("Vollkornbrot mit Nussmus und Apfelscheiben", ["vollkornbrot", "nussmus", "aepfel"]),
    ("Joghurt mit Müsli und Clementine", ["joghurt", "muesli", "clementinen"]),
    ("Gemüsemuffins mit Möhre, Ei und Haferflocken", ["moehren", "eier", "haferflocken"]),
    ("Toastecken mit Marmelade, dazu Gurkensticks", ["toast", "marmelade", "gurke"]),
    ("Brotspieße mit Käse, Gurke und Tomate", ["vollkornbrot", "gouda", "gurke", "tomaten"]),
    ("Bananenbrot aus Haferflocken und Ei", ["bananen", "haferflocken", "eier"]),
    ("Vollkornbrot mit Butter und Gurkenscheiben", ["vollkornbrot", "butter", "gurke"]),
]


def _items(text, sep):
    out = []
    for part in text.replace("\n", sep).split(sep):
        part = part.strip()
        if part:
            aid, amount = part.split()
            item = {"a": aid.rstrip("?"), "n": float(amount)}
            if aid.endswith("?") or aid in ALWAYS_OPTIONAL:
                item["opt"] = True
            out.append(item)
    return out


def articles():
    out = {}
    lines = [(x, False) for x in _ARTICLES.strip().splitlines()] + [(x, True) for x in _STAPLES.strip().splitlines()]
    for line, staple in lines:
        aid, name, unit, pack, price, cat = line.split("|")
        out[aid] = {"id": aid, "name": name, "unit": unit, "pack": float(pack),
                    "price": float(price), "cat": CATEGORIES[int(cat)], "stock": False,
                    "staple": staple, "nutri": list(NUTRITION[aid]) if aid in NUTRITION else None,
                    "guide": float(price) / float(pack),  # Richtwert je Einheit zum Prüfen abgerufener Preise
                    "auto": True, "quotes": copy.deepcopy(QUOTES.get(aid, {})),
                    "milk": next((k for k, v in _MILK.items() if aid in v.split()), ""), "swap": None, "swap_lf": None}
    for aid, article in out.items():
        source = aid.removesuffix("_lf")
        if source in _PLANT:
            target, ratio = _PLANT[source]
            article["swap"] = {"a": target, "ratio": ratio}
        if aid + "_lf" in out:
            article["swap_lf"] = {"a": aid + "_lf", "ratio": 1}
        preise.apply(article, preise.MARKETS, dt.date.today())
    return out


def recipes():
    out = {}
    for i, line in enumerate(_RECIPES.strip().splitlines(), 1):
        name, kind, side, minutes, months, ingredients, steps, hint = line.split("|")
        rid = f"r{i:02d}"
        out[rid] = {"id": rid, "name": name, "kind": kind, "side": side,
                    "minutes": int(minutes),
                    "months": [int(m) for m in months.split(",") if m],
                    "items": _items(ingredients, ","), "steps": steps, "hint": hint,
                    "active": True}
    return out


def supper_parts():
    out = {}
    for line in _SUPPER.strip().splitlines():
        part, name, ingredients, months = line.split("|")
        out.setdefault(part, []).append({"name": name, "items": _items(ingredients, ","),
                                         "months": [int(m) for m in months.split(",") if m]})
    return out


def fixed():
    """Feste Posten, die jede Woche ins Budget zählen. Die Beträge sind Schätzungen."""
    return [{"id": "f1", "name": "Windeln", "price": 12.5, "on": False},
            {"id": "f2", "name": "Drogerie und Putzmittel", "price": 8.0, "on": True},
            {"id": "f3", "name": "Getränke", "price": 6.0, "on": False}]


def fingerprint(recipe):
    parts = [recipe[k] for k in ("name", "kind", "side", "minutes", "months", "items", "steps", "hint")]
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:10]


# Prüfsummen der Rezepte aus Version 1. Nur unveränderte Rezepte werden beim Update ersetzt.
V1_RECIPES = {
    "r01": "01cf8ef1a3",
    "r02": "5ef53f0ee6",
    "r03": "118f29df36",
    "r04": "ba16731b9a",
    "r05": "30d2d097c0",
    "r06": "6b409d7e08",
    "r07": "cb7bf1507a",
    "r08": "bbd5d7bf67",
    "r09": "ce362bad25",
    "r10": "2a6365d313",
    "r11": "f9abce77a4",
    "r12": "89a30fcbb1",
    "r13": "0d79da4b24",
    "r14": "03144045ed",
    "r15": "09529ba7ff",
    "r16": "9a5caf34fe",
    "r17": "64c8c3e17a",
    "r18": "c41d58c06d",
    "r19": "6989a21ed6",
    "r20": "17da04dad7",
    "r21": "34d84564ca",
    "r22": "6198afefee",
    "r23": "a49c046c13",
    "r24": "574bfc20ce",
    "r25": "db60000bc4",
    "r26": "f25c709d8a",
    "r27": "f87028908f",
    "r28": "93ffd6bec1",
    "r29": "cc882e144e",
    "r30": "10b3eafdb9",
    "r31": "13554046b0",
    "r32": "5f3024d065",
    "r33": "adca0bfc09",
    "r34": "516f0b47ee",
    "r35": "aa4259132e",
    "r36": "227887ddb6",
    "r37": "067e1d3d93",
    "r38": "e08d679df4",
    "r39": "e7ee41cf5d",
    "r40": "586a673ad1",
    "r41": "4f161168a9",
    "r42": "d8fc136a8e",
    "r43": "37faba3431",
}
# In Version 3 geänderte Rezepte mit ihrer Prüfsumme aus Version 2.
V2_RECIPES = {"r40": "f28d270b40"}


# Mit Datenversion 6 dazugekommene Artikel und Rezepte.
V6_ARTICLES = ["salami", "maiswaffeln", "brezeln", "cracker"]
V6_RECIPES = [f"r{i}" for i in range(44, 61)]
# Mit Datenversion 7 kamen einfache, schnelle Gerichte dazu.
V7_RECIPES = [f"r{i}" for i in range(61, 71)]
# Mit Datenversion 8 kamen weitere Beilagen und Gerichte für mehr Abwechslung dazu.
V8_ARTICLES = ["suesskartoffeln", "fladenbrot", "bulgur", "polenta"]
V8_RECIPES = [f"r{i}" for i in range(71, 106)]


# Brotzeiten aus Version 0.3.3. Hat jemand für eine Woche schon eingekauft, bleiben sie dort stehen.
_V5_SUPPERS = """
Vollkornbrot mit Gouda, Gurke und Tomaten|vollkornbrot 1, gouda 160, gurke 1, tomaten 250
Vollkornbrot mit Hummus und Möhrensticks|vollkornbrot 1, aufstrich 1, moehren 500
Käsetoast aus dem Ofen mit Tomaten|toast 1, reibekaese 200, tomaten 500
Vollkornbrot mit hartgekochten Eiern, Gurke und Tomaten|vollkornbrot 1, eier 5, gurke 1, tomaten 250
Wraps mit Hummus, Salat und Paprika|wraps 1, aufstrich 1, salat 1, paprika 2
Vollkornbrot mit Kräuterquark, Paprika und Gurke|vollkornbrot 1, quark 500, tk_kraeuter 1, paprika 1, gurke 1
Vollkornbrot mit Aufschnitt, Gurke und Paprika|vollkornbrot 1, aufschnitt 1, gurke 1, paprika 1
Bohnen-Mais-Salat mit Toast|kidneybohnen 2, mais 1, paprika 2, oel 30, essig 20, toast 1
Vollkornbrot mit Hirtenkäse und Tomatensalat|vollkornbrot 1, feta 200, tomaten 500, oel 20, essig 10
Vollkornbrot mit weißem Bohnenaufstrich und Möhrensticks|vollkornbrot 1, weisse_bohnen 2, oel 40, essig 10, moehren 500
Rührei mit Vollkornbrot und Tomaten|vollkornbrot 1, eier 7, tomaten 500, oel 20
Toast mit Nussmus und Apfelspalten, dazu Möhren|toast 1, nussmus 0.5, aepfel 600, moehren 300
Kichererbsensalat mit Gurke und Paprika, dazu Vollkornbrot|vollkornbrot 1, kichererbsen 2, gurke 1, paprika 1, oel 30, essig 20
Vollkornbrot mit Rote-Linsen-Aufstrich und Gurke|vollkornbrot 1, rote_linsen 200, oel 30, essig 10, gurke 1
Ei-Sandwich mit Salat und Gurke|toast 1, eier 5, salat 1, gurke 1
"""


def old_suppers(week):
    rows = [line.split("|") for line in _V5_SUPPERS.strip().splitlines()]
    start = dt.date.fromisoformat(week).toordinal() // 7 * 7
    return [{"name": name, "items": _items(items, ",")} for name, items in (rows[(start + i) % len(rows)] for i in range(7))]


# Richtpreise aus Version 3. Steht dieser Preis noch da, hat ihn niemand geändert.
V3_PRICES = {
    "kartoffeln": 3, "zwiebeln": 1.2, "knoblauch": 0.9, "moehren": 1, "suppengruen": 1.5, "zucchini": 0.7,
    "kuerbis": 2.3, "paprika": 2.2, "gurke": 0.8, "tomaten": 1.6, "champignons": 2, "lauch": 0.9, "blumenkohl": 2.2,
    "weisskohl": 1.8, "spargel": 4.5, "salat": 1.2, "zitrone": 0.4, "bananen": 1.7, "aepfel": 2, "clementinen": 2,
    "obst": 2.5, "gemuese_angebot": 5, "vollkornbrot": 2, "toast": 1.3, "burgerbroetchen": 1.3, "wraps": 1.5,
    "milch": 1, "joghurt": 0.8, "quark": 1.2, "butter": 1.2, "gouda": 3.2, "kaesescheiben": 1.7, "reibekaese": 1.7,
    "emmentaler": 1.7, "hartkaese": 2.5, "mozzarella": 0.9, "feta": 1.3, "aufschnitt": 1.5, "aufstrich": 1.2,
    "eier": 3.2, "sahne": 0.8, "schmand": 0.7, "spaetzle": 1.6, "gnocchi": 0.9, "haehnchenbrust": 4.8,
    "haehnchenschenkel": 5.3, "putenschnitzel": 6, "hackfleisch": 4.7, "wiener": 2.8, "fischstaebchen": 2.8,
    "seelachs": 7.5, "tk_erbsen": 1.8, "tk_erbsen_moehren": 1.6, "tk_brokkoli": 2, "tk_rahmspinat": 2.2,
    "tk_blattspinat": 2, "tk_mischgemuese": 2, "tk_kraeuter": 0.9, "tk_bratlinge": 2.3, "nudeln": 0.95,
    "spaghetti": 0.95, "lasagneplatten": 1.2, "reis": 1.8, "milchreis": 0.9, "couscous": 1.2, "griess": 0.7,
    "rote_linsen": 1.7, "tellerlinsen": 1.3, "kichererbsen": 0.8, "kidneybohnen": 0.7, "weisse_bohnen": 0.7,
    "mais": 0.8, "tomaten_passiert": 0.7, "tomaten_gehackt": 0.6, "kokosmilch": 1.1, "apfelmus": 0.9,
    "sauerkirschen": 1.8, "rosinen": 0.9, "roestzwiebeln": 0.9, "hefe": 0.5, "thunfisch": 1.2, "haferflocken": 0.7,
    "muesli": 2, "marmelade": 1.8, "knaecke": 0.9, "nussmus": 2.5, "kaffee": 4.5, "tee": 1.5, "saft": 1.2,
    "mehl": 0.8, "oel": 1.8, "zucker": 1, "bruehe": 1.6, "broesel": 0.6, "senf": 0.6, "essig": 0.7, "gewuerze": 2,
}
V3_PACKS = {"haehnchenschenkel": 1500, "putenschnitzel": 600}


def base():
    return {"main": _items(_BASE, "|"), "mid": _items(_BASE_MID, "|")}

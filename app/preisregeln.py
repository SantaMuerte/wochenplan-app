"""Welches Produkt im Markt zu welchem Artikel gehört. Verglichen wird mit dem Produktnamen."""

# Abteilungen im Sortiment von Aldi Süd, die Lebensmittel für den Plan enthalten.
# Obst und Gemüse steht dort nicht mit Preisen.
CATEGORIES = {
    "Backwaren, Aufstriche & Cerealien": "1588161425467101", "Backzutaten, Mehl & Zucker": "1588161425467155",
    "Fleisch & Fisch": "1588161425467052", "Käse": "1588161425467083", "Milchprodukte & Eier": "1588161425467093",
    "Nudeln, Reis & Hülsenfrüchte": "1588161425467115", "Saucen, Öle & Gewürze": "1588161425467121",
    "Konserven & Fertiggerichte": "1588161425467133", "Tiefkühlung": "1588161425467141",
    "Wurst & Aufschnitt": "1588161425467075", "Vegetarisch & Vegan": "1588161425467039",
    "Saft, Nektar & Smoothies": "1588161425467196", "Nüsse & Trockenfrüchte": "1588161425467168",
}

# Artikel ;; muss vorkommen ;; darf nicht vorkommen ;; kleinste bis größte Packung in g oder ml (0-0 = egal)
_RULES = r"""
kartoffeln ;; ^(speise|früh|speisefrüh)?kartoffeln?\b ;; süß|bio|salat|püree|suppe ;; 1000-5000
zwiebeln ;; ^(speise)?zwiebeln?\b ;; bio|rot|röst ;; 500-3000
moehren ;; ^(speise)?(möhren?|karotten?)\b ;; bio|saft|salat ;; 500-3000
paprika ;; ^paprika([ -]?mix| rot| tricolore)?$ ;; bio ;; 400-600
tomaten ;; ^(rispen|roma|strauch)?-?tomaten?$ ;; bio ;; 250-1000
champignons ;; ^champignons? ?(weiß|braun)?$ ;; bio ;; 250-600
vollkornbrot ;; vollkornbrot|vollkornschnitten|mehrkornschnitten ;; eiweiß|glutenfrei|protein ;; 400-1000
toast ;; toast ;; vegan|glutenfrei|brötchen|zwieback|schmelz|käse ;; 480-760
burgerbroetchen ;; (burger|hamburger).*(brötchen|buns?) ;; mini|vegan ;; 200-400
wraps ;; (weizen|tortilla).*wraps?|wraps?.*(weizen|natur) ;; protein|glutenfrei|hähnchen|falafel|chips ;; 300-600
milch ;; ^(frische |haltbare |fettarme |h-)*(milch|vollmilch|landmilch)\b ;; lakto|minus ?l|reis|schoko|kokos|kakao|hafer|schnitte|butter ;; 900-1100
milch_lf ;; (lakto|minus ?l).*milch|milch.*(lakto|minus ?l) ;; schoko|kakao|butter|joghurt|eis ;; 900-1100
haferdrink ;; (hafer|soja)[ -]?drink|no ?milk ;; mandel|schoko|vanille|barista|kakao ;; 900-1100
joghurt ;; (natur|milder?|fettarmer)[ -]?joghurt|joghurt.*(natur|3,[58] ?%|1,5 ?%) ;; lakto|minus ?l|soja|kokos|griech|türk|bergbauern|bio|frucht|vanille|erdbeer|drink ;; 400-1100
joghurt_lf ;; (lakto|minus ?l).*joghurt|joghurt.*(lakto|minus ?l) ;; pfirsich|erdbeer|frucht|vanille|kirsch|drink ;; 400-1100
sojajoghurt ;; soja.*(natur|joghurt)|sojaghurt ;; vanille|mango|erdbeer|frucht|heidelbeer|drink|sauce|mince ;; 350-600
quark ;; ^speisequark|^magerquark ;; lakto|minus ?l|frucht|kräuter|vanille ;; 200-600
quark_lf ;; (lakto|minus ?l).*quark|quark.*(lakto|minus ?l) ;; frucht|kräuter|vanille ;; 200-600
sojaquark ;; (soja|vegan|pflanz).*(quark|skyr)|(quark|skyr).*(soja|vegan|alternative) ;; frucht|vanille|mango|kräuter|beer|pfirsich|kirsch ;; 300-500
butter ;; ^(deutsche |milde? |süßrahm ?)*(marken)?butter$|butter.*(süßrahm|mildgesäuert) ;; lakto|minus ?l|keks|erdnuss|milch ;; 240-260
butter_lf ;; (lakto|minus ?l).*butter|butter.*(lakto|minus ?l) ;; milch|keks ;; 150-260
margarine ;; margarine|vegane? (block|butter) ;; halbfett ;; 200-600
gouda ;; gouda ;; gerieben|ziege|light|leicht|vegan|mildessa|mix|fettreduziert ;; 230-1000
kaesescheiben ;; (gouda|edamer|butterkäse).*scheiben|scheiben.*(gouda|edamer|butterkäse)|käsescheiben ;; vegan|ziege|leicht|light|schmelz ;; 150-450
vegane_scheiben ;; vegane? .*(scheiben|gouda|cheddar)|(scheiben).*vegan ;; wurst|aufschnitt|schinken|salami ;; 140-250
reibekaese ;; (gerieben|reibe|pizzak|gratink).*(käse|gouda|mozzarella)|(käse|gouda|mozzarella).*gerieben|gratinkäse|pizzakäse ;; vegan|emmentaler|parm|grana|gewürz ;; 150-500
veganer_reibekaese ;; vegan.*(reibe|gerieben|streu)|(reibe|gerieben).*vegan ;; ^$ ;; 140-250
emmentaler ;; emmentaler.*(geb?rieben|reibe)|geriebener emmentaler ;; vegan ;; 150-500
hartkaese ;; grana padano|parmigiano|gran moravia|montello|hartkäse ;; vegan|chips|sauce|pesto|mayo ;; 100-400
mozzarella ;; ^mozzarella ;; mini|büffel|gerieben|light|vegan|rolle|lakto|minus ?l|stick ;; 120-130
mozzarella_lf ;; (lakto|minus ?l).*mozzarella|mozzarella.*(lakto|minus ?l) ;; ^$ ;; 120-130
feta ;; ^hirtenkäse|^feta|weißkäse|^salatkäse ;; vegan|kräuter|creme|leicht|lakto|minus ?l ;; 150-300
feta_lf ;; (lakto|minus ?l).*(hirten|feta|salatk)|(hirten|feta|salatk).*(lakto|minus ?l) ;; vegan ;; 150-300
veganer_feta ;; (vegan|pflanz|alternative).*(hirte|feta|greek|griech)|(hirte|feta|greek).*(vegan|pflanz|alternative) ;; falafel|joghurt|creme ;; 130-250
aufschnitt ;; putenbrust|kochschinken|kochhinterschinken|koch-hinterschinken|hähnchenbrust(filet)? 150|hähnchen-kochschinken ;; vegan|finesse|handgelegt|bio ;; 100-300
aufstrich ;; hummus ;; wrap|falafel|chips|pikant ;; 150-300
eier ;; ^(frische |\d+ )*eier\b|freilandeier|bodenhaltung ;; gekocht|bio|bunt|salat|spätzle|nudel|stich ;; 0-0
sahne ;; koch(sahne|creme)|cremefine|creme? .*cuisine|zum kochen ;; vegan|hafer|soja|lakto|minus ?l|kräuter|kokos ;; 180-300
sahne_lf ;; (lakto|minus ?l).*sahne|sahne.*(lakto|minus ?l) ;; saure|sprüh|schmand ;; 180-300
pflanzensahne ;; (hafer|soja|pflanz|vegan).*(cuisine|kochcreme|creme zum kochen|sahne)|(cuisine|kochcreme).*(hafer|soja|vegan|pflanz) ;; schlag|sprüh|aufstrich ;; 180-300
schmand ;; schmand|saure sahne ;; lakto|minus ?l|vegan|kuchen ;; 150-250
schmand_lf ;; (lakto|minus ?l).*(schmand|saure sahne)|(schmand|saure sahne).*(lakto|minus ?l) ;; ^$ ;; 150-250
spaetzle ;; spätzle|knöpfle ;; käse|pfanne|linsen ;; 400-1000
gnocchi ;; gnocchi ;; gefüllt|pfanne|süßkartoffel|mini|sauce ;; 400-1000
salami ;; salami ;; pizza|vegan|snack|mini|stick|baguette|pute|geflügel|cabanossi ;; 80-300
haehnchenbrust ;; hähnchen[ -]?(brust|geschnetzel) ;; innen|paniert|gewürz|marin|bio|schnitzel|fertig|sauce|gegart|curry|gebacken|paprika|scheiben|aufschnitt|geräuchert ;; 390-1500
haehnchenschenkel ;; hähnchen[ -]?schenkel ;; steak|bio|gewürz|marin|bbq|gegart ;; 900-2500
putenschnitzel ;; puten[ -]?(schnitzel|brustfilet) ;; wiener|paniert|bio|150 g|geräuchert ;; 390-1200
hackfleisch ;; hackfleisch.*gemischt|gemischtes hack ;; bio|vegan|zubereitung ;; 400-1000
wiener ;; ^(geflügel-?)?wiener( würstchen)?\b ;; vegan|veggie|schnitzel|mini|bio|melange|dog|walzer ;; 300-650
fischstaebchen ;; fischstäbchen ;; vegan|backfisch ;; 400-500
seelachs ;; seelachs ;; panier|schlemmer|ersatz|geräuchert|schnitzel|salat|sauce|scheiben ;; 380-1200
tk_erbsen ;; ^(junge |feine |sehr feine |zarte |tk[ -])*(garten)?erbsen\b ;; möhren|karotten|suppe|dose|wasabi|geschält|eintopf ;; 450-1500
tk_erbsen_moehren ;; erbsen.*(möhren|karotten) ;; dose|eintopf|glas ;; 450-1500
tk_brokkoli ;; ^(gemüsesortiment, )?br[ou]+[ck]+oli ;; mix|suppe|auflauf|creme|gratin ;; 450-1500
tk_rahmspinat ;; rahm[ -]?spinat ;; pizza ;; 400-1500
tk_blattspinat ;; ^(gemüsesortiment, |junger |tk )*blattspinat ;; pizza|feta|rahm|baby ;; 400-1500
tk_mischgemuese ;; kaisergemüse|buttergemüse|gemüse[ -]?(mix|mischung|pfanne) ;; suppe|chips|antipasti|bio ;; 300-1500
tk_bratlinge ;; gemüse[ -]?(bratling|frikadelle|burger|bällchen|puffer|schnitzel) ;; ^$ ;; 180-600
nudeln ;; vollkorn.*(nudel|penne|fusilli|spirelli|pasta)|(nudel|penne|fusilli|spirelli|pasta).*vollkorn ;; dinkel|glutenfrei ;; 400-1000
spaghetti ;; vollkorn.*spaghetti|spaghetti.*vollkorn ;; dinkel|glutenfrei ;; 400-1000
lasagneplatten ;; lasagne[ -]?(platten|blätter) ;; dinkel|frisch|vollkorn ;; 400-600
reis ;; (parboiled|langkorn|spitzen)[ -]?(langkorn)?[ -]?reis ;; express|minuten|kochbeutel ;; 900-2000
milchreis ;; ^milchreis( 500 g)?$|milchreis.*(rundkorn|korn) ;; vanille|schoko|zimt|kirsch|natur ;; 400-1000
couscous ;; ^(bio[ -])?couscous$ ;; salat ;; 400-1000
griess ;; weichweizen[ -]?grie(ß|ss) ;; dessert|pudding ;; 400-1000
rote_linsen ;; rote linsen ;; nudel|pasta|suppe|chips|strozz|curry ;; 400-1000
tellerlinsen ;; tellerlinsen|berglinsen|braune linsen ;; suppe|eintopf|dose ;; 400-1000
kichererbsen ;; ^(bio[ -])?kichererbsen?$ ;; chips|snack|pasta|sauce|soße|mehl ;; 240-450
kidneybohnen ;; kidney[ -]?bohnen ;; sauce|chili ;; 240-450
weisse_bohnen ;; ^(bio[ -])?weiße (riesen)?bohnen ;; tomaten|vinaigrette|pikant ;; 200-450
mais ;; sonnenmais|gemüsemais|goldmais|^mais$ ;; baby|chips|waffel|mini|kolben ;; 280-430
tomaten_passiert ;; passierte tomaten|^passata ;; kräuter|basilikum|knoblauch|datterini|kirsch|dattel ;; 480-720
tomaten_gehackt ;; (gehackte|stückige) tomaten|tomaten.*(gehackt|stückig|in stücken) ;; kräuter|knoblauch|chili ;; 380-450
kokosmilch ;; kokos(nuss)?milch ;; light|fettred|drink|schoko|joghurt ;; 380-450
apfelmus ;; ^apfel(mus|mark)\b ;; mango|erdbeer|banane|birne|quetsch ;; 600-750
sauerkirschen ;; sauerkirschen|schattenmorellen ;; konfitüre|joghurt|saft ;; 600-750
rosinen ;; ^(rosinen|sultaninen)\b ;; schoko|brot ;; 200-600
roestzwiebeln ;; röstzwiebeln? ;; brot|brötchen|grill|mini|leberwurst|chips ;; 90-250
hefe ;; trocken(back)?hefe|backhefe ;; ^$ ;; 6-50
thunfisch ;; ^thunfisch(filets?)?\b ;; salat|aufstrich|creme|pizza|mini|steak ;; 140-200
haferflocken ;; haferflocken ;; schoko|riegel|keks|knusper ;; 400-1000
muesli ;; (früchte|vollkorn|basis|beeren)[ -]?müsli|müsli.*(früchte|nuss) ;; schoko|crunch|knusper|riegel|joghurt ;; 500-1000
marmelade ;; konfitüre|fruchtaufstrich|blütenhonig ;; bio ;; 300-510
knaecke ;; knäckebrot|zwieback ;; schoko|mini|kokos ;; 200-300
nussmus ;; (gemahlen|mus|creme).*(erdnuss|mandel|haselnuss)|(erdnuss|mandel|haselnuss).*(gemahlen|mus|creme|butter) ;; schoko|nougat|eis|riegel|joghurt|drink|flip ;; 180-500
saft ;; ^(milder |100 ?% )*(apfel|multivitamin)[ -]?saft ;; schorle|direkt|nektar|eis ;; 900-1100
mehl ;; weizenmehl ;; vollkorn|dinkel|roggen ;; 900-1100
oel ;; rapsöl ;; kaltgepresst|butter|nativ ;; 900-1100
zucker ;; ^(fein|kristall|raffinade|feiner? )*[ -]?zucker$ ;; ^$ ;; 900-1100
bruehe ;; gemüse(brühe|bouillon) ;; suppe|würfel|fond ;; 100-500
broesel ;; paniermehl|semmelbrösel ;; glutenfrei|panko ;; 350-1000
senf ;; senf\b.*mittelscharf|mittelscharfer senf|^delikatess[ -]?senf ;; dijon|honig|grob|sauce ;; 190-300
essig ;; (branntwein|tafel|kräuter|weißwein|apfel)[ -]?essig ;; balsam|gurke|premium ;; 700-1000
"""

# Loses Obst und Gemüse: Stichwort in Open Prices, Artikel
FRESH = {
    "en:potatoes": "kartoffeln", "en:onions": "zwiebeln", "en:carrots": "moehren", "en:zucchini": "zucchini",
    "en:cucumbers": "gurke", "en:tomatoes": "tomaten", "en:mushrooms": "champignons", "en:leeks": "lauch",
    "en:cauliflowers": "blumenkohl", "en:cabbages": "weisskohl", "en:white-cabbages": "weisskohl", "en:asparagus": "spargel",
    "en:lettuces": "salat", "en:lemons": "zitrone", "en:bananas": "bananen", "en:apples": "aepfel",
    "en:clementines": "clementinen", "en:mandarin-oranges": "clementinen",
}


def _parse():
    rules = {}
    for line in _RULES.strip().splitlines():
        aid, yes, no, span = (x.strip() for x in line.split(";;"))
        low, high = map(float, span.split("-"))
        rules[aid] = {"yes": yes, "no": no, "range": (low, high)}
    return rules


RULES = _parse()

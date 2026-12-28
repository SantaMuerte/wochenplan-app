"""Plan zusammenstellen und Einkaufsliste berechnen. Reine Funktionen ohne Dateizugriff."""

import copy
import datetime as dt
import math
import random
from collections import Counter

from seed import (BOXES, CATEGORIES, LEGUMES, LUNCHES, NOT_PRODUCE, PRODUCE_GRAMS,
                  READY_MADE, supper_parts)

REPEAT_WEEKS = 3  # so lange kommt ein Gericht möglichst nicht wieder
MEMORY_WEEKS = 12  # so weit schaut die Auswahl zurück, damit alle Gerichte drankommen
RARE, RARE_WEEKS = "thunfisch", 8  # höchstens alle paar Wochen
WEIGHTS = {"erwachsen": 1.0, "schulkind": 0.7, "kleinkind": 0.4}  # Portionsgrößen
FULL_WEIGHT = 4.2  # Erwachsenenportionen, für die alle Mengen angegeben sind
DINNER_SHARE = 2 / 3  # Rest eines Gerichts ist das Mittagessen am nächsten Tag
ROUNDING = 0.03  # so viel darf fehlen, bevor eine weitere Packung auf die Liste kommt
MIN_LEGUMES, MAX_SWEET, MAX_READY = 2, 1, 1
UMLAUTS = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss"})
MEALS = ("noon", "evening")
SUPPER_PARTS = supper_parts()
MID_WEEK = 3  # ab Donnerstag kommt das Brot aus dem Nachkauf
OPENED = 1.15  # Zuschlag bei der Brotzeit für Reste in angebrochenen Packungen
EASY_MINUTES, EASY_ITEMS = 30, 8  # was darüber liegt, gilt als aufwendig und kommt seltener dran
TASTE = {"gut": -14, "ok": 14, "schlecht": 200}  # gemeinsame Bewertung: so viel Strafe oder Bonus beim Aussuchen
# Abwechslung: So oft darf eine Hauptzutat pro Woche vorkommen, sonst einmal. Verwandtes zählt zusammen.
OFTEN = {"kartoffeln": 2, "brot": 2, "tomatensosse": 2, "eier": 2, "moehren": 2}
SAME = {aid: name for name, parts in {
    "nudeln": "nudeln spaghetti lasagneplatten spaetzle", "reis": "reis milchreis", "couscous": "couscous bulgur",
    "gnocchi": "gnocchi", "polenta": "polenta griess", "brot": "vollkornbrot toast burgerbroetchen", "wraps": "wraps", "fladenbrot": "fladenbrot",
    "linsen": "rote_linsen tellerlinsen", "bohnen": "kidneybohnen weisse_bohnen", "kichererbsen": "kichererbsen",
    "erbsen": "tk_erbsen tk_erbsen_moehren", "spinat": "tk_blattspinat tk_rahmspinat", "hähnchen": "haehnchenbrust haehnchenschenkel",
    "tomatensosse": "tomaten_passiert tomaten_gehackt", "eier": "eier", "mais": "mais", "kokosmilch": "kokosmilch", "apfelmus": "apfelmus",
    "haferflocken": "haferflocken", "quark": "quark sojaquark",
}.items() for aid in parts.split()}
# Kleine Mengen sind keine Hauptzutat, und diese hier sind es nie.
AT_LEAST = {"kartoffeln": 1000, "moehren": 500, "eier": 6, "tomaten": 500}
MINOR = {"zwiebeln", "knoblauch", "zitrone", "suppengruen", "tk_kraeuter"}
STYLES = [("suppe", "eintopf", "-topf"), ("pfanne", "gebraten"), ("auflauf", "lasagne", "vom blech"), ("curry",), ("salat mit",)]
BULK_MONTH = 30.4 / 7  # Wochen pro Monat
# So viele Monate darf eine Großpackung reichen, bevor sie zu groß ist, nach Abteilung.
BULK_LASTS = (0.5, 0.5, 1, 1, 3, 6, 6, 6)
FRESH = {CATEGORIES[0], CATEGORIES[3], CATEGORIES[4]}  # in diesen Abteilungen ist jeder Artikel eine Hauptzutat
DAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def monday_of(day):
    return day - dt.timedelta(days=day.weekday())


def target_week(today):
    """Montag der Woche, für die als Nächstes geplant wird (montags: die laufende)."""
    return today if today.weekday() == 0 else monday_of(today) + dt.timedelta(days=7)


def avoided(data):
    """Was im Haushalt jemand nicht verträgt: "laktose" und/oder "milcheiweiss"."""
    return set(data["avoid"]) | {m["avoid"] for m in data["members"] if m.get("avoid")}


def cooked(data, item, avoid=None):
    """(Artikel, Menge) einer Rezeptzutat. Gemeinsame Gerichte müssen für alle passen, deshalb wird
    ersetzt, was jemand nicht verträgt. None: Dafür fehlt ein Ersatz."""
    article = data["articles"].get(item["a"]) or {}
    avoid, milk = avoided(data) if avoid is None else avoid, article.get("milk")
    if "milcheiweiss" in avoid and milk in ("kuh", "laktosefrei"):
        swap = replacement(data, article, "swap")
    elif "laktose" in avoid and milk == "kuh":
        swap = replacement(data, article, "swap_lf") or replacement(data, article, "swap")
    else:
        return item["a"], item["n"]
    return swap and (swap["a"], item["n"] * swap["ratio"])


def replacement(data, article, kind):
    """Der Ersatz, falls es ihn gibt und er nicht selbst enthält, was er ersetzen soll."""
    swap = article.get(kind)
    target = data["articles"].get(swap["a"]) if swap else None
    unfit = ("kuh", "laktosefrei") if kind == "swap" else ("kuh",)
    return swap if target and target.get("milk") not in unfit else None


def skipped(data, item, avoid=None):
    """Fällt die Zutat weg, weil sie oder ihr Ersatz nicht schmeckt oder nicht vertragen wird?"""
    use = cooked(data, item, avoid)
    return use is None or item["a"] in data["dislikes"] or use[0] in data["dislikes"]


def usable(data, recipe, avoid=None):
    """Passt das Gericht? Weglassbare Zutaten stören nicht."""
    avoid = avoided(data) if avoid is None else avoid
    return recipe["active"] and not any(not i.get("opt") and skipped(data, i, avoid) for i in recipe["items"])


def split_base(data, items):
    """Grundeinkauf als (Artikel, Menge). Hier greift jeder zu dem, was er verträgt: Milchprodukte kommen
    teils als pflanzlicher Ersatz auf die Liste, der Rest laktosefrei, falls das jemand braucht."""
    avoid, dislikes = avoided(data), data["dislikes"]
    share = data["settings"]["plant_share"] / 100 if "milcheiweiss" in avoid else 0
    for item in items:
        if item["a"] in dislikes:
            continue
        article, rest = data["articles"].get(item["a"]) or {}, item["n"]
        plant, free = replacement(data, article, "swap"), replacement(data, article, "swap_lf")
        if share and plant and plant["a"] not in dislikes:
            yield plant["a"], rest * share * plant["ratio"]
            rest *= 1 - share
        if rest and "laktose" in avoid and article.get("milk") == "kuh" and free and free["a"] not in dislikes:
            yield free["a"], rest * free["ratio"]
        elif rest:
            yield item["a"], rest


def presence(data, week):
    """Wer fehlt wann? {"noon"/"evening": 7 Listen fehlender Personen, "noon_guests"/...: 7 Zahlen}."""
    return data["presence"].get(week) or data["standard"]


def headcount(data, week, meal, day):
    """(Portionsgewicht, Anzahl Personen) an einem Tag, meal ist noon oder evening."""
    table = presence(data, week)
    here = [m for m in data["members"] if m["id"] not in table[meal][day]]
    guests = table[meal + "_guests"][day]
    return sum(WEIGHTS[m["kind"]] for m in here) + guests, len(here) + guests


def at(data, week):
    """Die Daten, mit denen eine Woche gerechnet wird. Nach „Einkauf erledigt“ gilt weiter, was damals galt."""
    done = (data["plans"].get(week) or {}).get("done")
    if not done:
        return data
    prices, home = done["prices"], set(done["home"])
    articles = {aid: {**a, "price": prices.get(aid, a["price"]), "stock": aid in home} for aid, a in data["articles"].items()}
    return {**data, **{k: done[k] for k in ("base", "fixed", "dislikes", "avoid", "members", "standard")},
            "articles": articles, "settings": {**data["settings"], **done["settings"]}}


def snapshot(data, now):
    """Was sich nach „Einkauf erledigt“ für die Woche nicht mehr von allein ändern soll."""
    keep = {k: data[k] for k in ("base", "fixed", "dislikes", "avoid", "members", "standard")}
    return copy.deepcopy({**keep, "at": now, "prices": {aid: a["price"] for aid, a in data["articles"].items()},
                          "home": [aid for aid, a in data["articles"].items() if a["stock"]],
                          "settings": {k: data["settings"][k] for k in ("plant_share", "warm", "supper_own")}})


def warm_meal(data, week):
    """Wann es in dieser Woche warm gibt. Vergangene Wochen behalten, was damals galt."""
    return (data["plans"].get(week) or {}).get("warm") or data["settings"]["warm"]


def portions(data, week):
    """Mengenfaktoren einer Woche, dazu Vorrat und schon bezahlte Anteile von Großeinkäufen."""
    return {**eaters(data, week), "stock": available(data, week), "shares": shares(data, week)}


def eaters(data, week):
    """Mengenfaktoren einer Woche, 1.0 heißt: alle sind da.

    full: für süße Gerichte ohne Reste, with_rest: für alle anderen, supper: für die Brotzeit am Abend."""
    after = (dt.date.fromisoformat(week) + dt.timedelta(days=7)).isoformat()
    noon = [headcount(data, week, "noon", d) for d in range(7)]
    evening = [headcount(data, week, "evening", d) for d in range(7)]
    noon_next = [n[0] for n in noon[1:]] + [headcount(data, after, "noon", 0)[0]]
    share = [(noon[d][0] + evening[d][0]) / 2 / FULL_WEIGHT for d in range(7)]
    if warm_meal(data, week) == "noon":  # Das Gericht wird mittags ganz gegessen, abends gibt es Brotzeit.
        # Wurde mitten in der Woche umgestellt, braucht es für die Abende davor nichts mehr.
        first = (data["plans"].get(week) or {}).get("supper_from", 0)
        warm = {
            "full": [n[0] / FULL_WEIGHT for n in noon], "with_rest": [DINNER_SHARE * n[0] / FULL_WEIGHT for n in noon],
            "rest_people": [0] * 7, "warm_people": [n[1] for n in noon],
            "suppers": (data["plans"].get(week) or {}).get("suppers") or [None] * 7,
            "supper": [e[0] / FULL_WEIGHT if d >= first else 0 for d, e in enumerate(evening)],
        }
        # Wochen aus der Zeit vor 0.4 haben feste Brotzeiten, für alle anderen zählt ein Mittelwert.
        warm["supper_cost"] = 0 if any(warm["suppers"]) else supper_cost(data, week, warm["supper"])
    else:
        warm = {
            "full": [e[0] / FULL_WEIGHT for e in evening],
            "with_rest": [(DINNER_SHARE * e[0] + (1 - DINNER_SHARE) * n) / FULL_WEIGHT if e[0] else 0
                          for e, n in zip(evening, noon_next)],
            "rest_people": [n[1] for n in noon[1:]] + [headcount(data, after, "noon", 0)[1]],
            "warm_people": [e[1] for e in evening], "suppers": [None] * 7, "supper": [0] * 7, "supper_cost": 0,
        }
    return {
        **warm,
        "main": sum(share) / 7, "mid": sum(share[3:]) / 4,
        "noon_people": [n[1] for n in noon], "evening_people": [e[1] for e in evening],
        "person_days": sum(n[1] + e[1] for n, e in zip(noon, evening)) / 2,
    }


def supper_items(data, option, month, avoid):
    """Zutaten einer Sorte als (Artikel, Menge) oder None, wenn sie nicht passt.

    Bei der Brotzeit nimmt sich jeder, was er verträgt. Käse kommt deshalb wie im Grundeinkauf teils als
    pflanzlicher Ersatz auf den Tisch, der Rest laktosefrei, falls das jemand braucht."""
    if option["months"] and month not in option["months"]:
        return None
    out = []
    for item in option["items"]:
        article = data["articles"].get(item["a"])
        if not article or item["a"] in data["dislikes"]:
            return None
        use = list(split_base(data, [item]))
        milk = [data["articles"][aid]["milk"] for aid, _ in use]
        dairy = article["milk"] in ("kuh", "laktosefrei")
        if dairy and ("milcheiweiss" in avoid and all(m in ("kuh", "laktosefrei") for m in milk)
                      or "laktose" in avoid and "kuh" in milk):
            return None
        out += use
    return out


def supper_mean(data, month):
    """Was eine Brotzeit für alle (4,2 Portionen) im Mittel kostet: Brot, Belag, Gemüse und Knabberei zu heutigen
    Preisen, gemittelt über alle Sorten, die gehen. Obst kommt aus dem Grundeinkauf."""
    avoid, articles, means = avoided(data), data["articles"], {}
    for part, options in SUPPER_PARTS.items():
        costs = [sum(n / articles[a]["pack"] * articles[a]["price"] for a, n in use)
                 for o in options if (use := supper_items(data, o, month, avoid)) is not None]
        means[part] = sum(costs) / len(costs) if costs else 0
    total = means["brot"] + (means["belag"] or means["belag_ohne"]) + means["gemuese"] + means["knabbern"]
    return total * OPENED


def supper_cost(data, week, factors):
    """Betrag für die Brotzeiten einer Woche, passend zu den Personen, die abends da sind."""
    own = data["settings"].get("supper_own")
    if own is None:
        return round(supper_mean(data, dt.date.fromisoformat(week).month) * sum(factors), 2)
    home = sum(WEIGHTS[m["kind"]] for m in data["members"]) / FULL_WEIGHT
    return round(own * sum(factors) / 7 / home, 2)


# ---------- Vorrat aus dem Großmarkt ----------

def available(data, week):
    """Was in dieser Woche vom Vorrat da ist: {Artikel: Menge}. Frühere Wochen nehmen sich ihren Teil zuerst."""
    plan = data["plans"].get(week) or {}
    if plan.get("settled"):
        return dict(plan.get("used") or {})
    if plan.get("done"):  # nach „Einkauf erledigt“ bleibt es bei dem, was damals da war
        return dict(plan["done"].get("stock") or {})
    lots = data.get("stock") or []
    if not lots:
        return {}
    left, begin = {}, min(lot["from"] for lot in lots)
    before = [w for w in sorted(data["plans"]) if begin <= w < week and not data["plans"][w].get("settled")]
    start = ""
    for step in [*before, week]:
        for lot in lots:
            if start < lot["from"] <= step:
                left[lot["a"]] = left.get(lot["a"], 0) + lot["n"]
        start = step
        if step != week:
            then = at(data, step)
            done = data["plans"][step].get("done")
            here = {aid: min(n, (done.get("stock") or {}).get(aid, 0)) for aid, n in left.items()} if done else left
            shop = shopping(then, data["plans"][step]["days"], {**eaters(then, step), "stock": here, "shares": []})
            left = {aid: n - shop["used"].get(aid, 0) for aid, n in left.items()}
    return {aid: n for aid, n in left.items() if n > 1e-6}


def shares(data, week):
    """Großeinkäufe, die sich auf mehrere Wochen verteilen: der Anteil dieser Woche."""
    out = []
    for buy in data.get("buys") or []:
        if buy["kind"] != "vorrat":
            continue
        index = (dt.date.fromisoformat(week) - dt.date.fromisoformat(buy["from"])).days // 7
        if 0 <= index < buy["weeks"]:
            day = dt.date.fromisoformat(buy["date"])
            out.append({"key": f"b:{buy['id']}", "name": f"{buy['shop']} vom {day.day}.{day.month}., Anteil {index + 1} von {buy['weeks']}",
                        "price": round(buy["total"] / buy["weeks"], 2)})
    return out


def monthly_need(data, today):
    """Was der Haushalt im Monat braucht, geschätzt aus den letzten Wochenplänen: {Artikel: Menge}."""
    last = target_week(today).isoformat()
    weeks = [w for w in sorted(data["plans"]) if w <= last][-5:]
    out = {}
    for week in weeks:
        then = at(data, week)
        for part in needed(then, then["plans"][week]["days"], eaters(then, week))[:2]:
            for aid, n in part.items():
                out[aid] = out.get(aid, 0) + n / len(weeks) * BULK_MONTH
    return out


def compare_bulk(data, today):
    """Großpackung gegen normale Märkte, für alle Artikel mit eingetragenem Großmarktpreis."""
    need, rows = monthly_need(data, today), []
    for aid, article in data["articles"].items():
        offer = article.get("bulk")
        if not offer:
            continue
        n, unit, big = need.get(aid, 0), article["price"] / article["pack"], offer["price"] / offer["pack"]
        lasts = offer["pack"] / n if n else None
        limit = BULK_LASTS[CATEGORIES.index(article["cat"])] if article["cat"] in CATEGORIES else 6
        if not n:
            verdict = "unbenutzt"
        elif big >= unit:
            verdict = "teurer"
        else:
            verdict = "lohnt" if lasts <= limit else "zu_gross"
        rows.append({"a": aid, "need": round(n, 2), "qty": rough(article, n) if n else "", "normal": round(n * unit, 2),
                     "bulk": round(n * big, 2), "lasts": lasts and round(lasts, 1), "verdict": verdict,
                     "packs": max(1, math.ceil(n * (1 - ROUNDING) / offer["pack"])) if n else 0})
    return sorted(rows, key=lambda r: r["bulk"] - r["normal"])


def needed(data, days, factors):
    """Tatsächlich gebrauchte Mengen: (Haupteinkauf, Nachkauf, wofür)."""
    recipes, avoid = data["recipes"], avoided(data)
    need, sources, mid = {}, {}, {}
    for aid, n in split_base(data, data["base"]["main"]):
        need[aid] = need.get(aid, 0) + n * factors["main"]
        sources.setdefault(aid, []).append("Grundeinkauf")
    base_amount = dict(need)
    for index, rid in enumerate(days):
        recipe = recipes.get(rid)
        if not recipe:
            continue
        factor = factors["full" if recipe["kind"] == "suess" else "with_rest"][index]
        for item in recipe["items"]:
            use = cooked(data, item, avoid)
            # Was jemand nicht verträgt, kommt nie auf die Liste, auch nicht bei selbst gewählten Gerichten.
            if not factor or use is None or item.get("opt") and skipped(data, item, avoid):
                continue
            aid, n = use
            need[aid] = need.get(aid, 0) + n * factor
            label = DAYS[index][:2]
            if label not in sources.setdefault(aid, []):
                sources[aid].append(label)
    for aid, n in split_base(data, data["base"]["mid"]):
        mid[aid] = mid.get(aid, 0) + n * factors["mid"]
        base_amount[aid] = base_amount.get(aid, 0) + n * factors["mid"]
    # Obst für die Brotzeit kommt aus dem Grundeinkauf. Nur was dort fehlt, wird zusätzlich gekauft.
    fruit = {}
    for index, supper in enumerate(factors["suppers"]):
        factor = factors["supper"][index]
        for item in supper["items"] if supper and factor else []:
            aid, n = item["a"], item["n"]
            if item.get("fruit"):
                fruit[aid] = fruit.get(aid, 0) + n * factor
                continue
            if index >= MID_WEEK and mid and (data["articles"].get(aid) or {}).get("cat") == CATEGORIES[1]:
                mid[aid] = mid.get(aid, 0) + n * factor
                continue
            need[aid] = need.get(aid, 0) + n * factor
            if DAYS[index][:2] not in sources.setdefault(aid, []):
                sources[aid].append(DAYS[index][:2])
    for aid, n in fruit.items():
        missing = n - base_amount.get(aid, 0)
        if missing > 0:
            need[aid] = need.get(aid, 0) + missing
            sources.setdefault(aid, []).append("Brotzeit")
    return need, mid, sources


def nutrition(data, recipe, avoid=None):
    """Nährwerte einer Erwachsenenportion: kcal, Eiweiß, Kohlenhydrate, Fett, Ballaststoffe in g.

    Süße Gerichte und Brotzeiten reichen für eine Mahlzeit, alle anderen auch für Reste."""
    total, missing, avoid = [0.0] * 5, [], avoided(data) if avoid is None else avoid
    for item in recipe["items"]:
        aid, n = cooked(data, item, avoid) or (None, 0)
        article = data["articles"].get(aid)
        if not article or item.get("opt") and skipped(data, item, avoid):
            continue
        if not article.get("nutri"):
            missing.append(article["name"])
            continue
        grams, *per_100g = article["nutri"]
        total = [t + n * grams * x / 100 for t, x in zip(total, per_100g)]
    share = (1 if recipe["kind"] == "suess" else DINNER_SHARE) / FULL_WEIGHT
    return {"adult": [round(t * share, 1) for t in total], "missing": missing}


def shopping(data, days, factors, extra_items=()):
    """Einkaufsliste mit auf ganze Packungen aufgerundeten Mengen."""
    articles = data["articles"]
    need, mid, sources = needed(data, days, factors)
    careful = bool(avoided(data))
    left, used, stocked = dict(factors.get("stock") or {}), {}, {}

    def from_stock(aid, article, amount):
        """Vom Vorrat nehmen, was da ist. Liefert die Menge, die noch fehlt."""
        take = 0 if article["stock"] else min(left.get(aid, 0), amount)
        if take > 0:
            left[aid] -= take
            used[aid] = used.get(aid, 0) + take
            stocked[aid] = {"a": aid, "name": article["name"], "qty": rough(article, used[aid])}
        return 0 if amount - take <= amount * ROUNDING else amount - take

    def check(article):
        return careful and article.get("milk") == "pruefen"

    def rows(amounts, part):
        out = []
        for aid, amount in amounts.items():
            article = articles.get(aid)
            amount = from_stock(aid, article, amount) if article and amount > 0 else 0
            if amount <= 0:
                continue
            if article.get("staple"):
                # Nur der Wochenanteil zählt, denn eine Packung reicht für mehrere Wochen.
                share = round(amount, 3)
                out.append({
                    "key": f"{part}:{aid}", "a": aid, "name": article["name"], "cat": article["cat"],
                    "qty": rough(article, amount), "amount": share, "stock": article["stock"], "staple": True,
                    "price": 0 if article["stock"] else round(amount / article["pack"] * article["price"], 2),
                    "check": check(article), "for": sources.get(aid, []) if part == "main" else []})
                continue
            packs = math.ceil(amount * (1 - ROUNDING) / article["pack"])
            out.append({
                "key": f"{part}:{aid}", "a": aid, "name": article["name"], "cat": article["cat"],
                "qty": quantity(article, packs), "amount": round(packs * article["pack"], 3), "stock": article["stock"],
                "price": 0 if article["stock"] else round(packs * article["price"], 2),
                "check": check(article), "for": sources.get(aid, []) if part == "main" else [],
            })
        order = {c: i for i, c in enumerate(CATEGORIES)}
        return sorted(out, key=lambda r: (order.get(r["cat"], 99), r["name"].lower().translate(UMLAUTS)))

    main, late = rows(need, "main"), rows(mid, "mid")
    extras = [{"key": f"x:{e['id']}", "id": e["id"], "name": e["name"], "price": e["price"]}
              for e in extra_items]
    fixed = [{"key": f"f:{e['id']}", "name": e["name"], "price": e["price"]} for e in data["fixed"] if e["on"]]
    paid, cost = factors.get("shares") or [], factors.get("supper_cost")
    supper = [{"key": "s:brotzeit", "name": "Brotzeit für die Woche", "price": cost}] if cost else []
    total = sum(r["price"] for r in main + late + extras + fixed + supper + paid)
    return {"fixed": fixed, "supper": supper, "shares": paid, "stocked": list(stocked.values()), "used": used, "main": main, "mid": late, "extras": extras, "total": round(total, 2)}


def tick_off(data, rows, got):
    """Häkchen mit der Liste abgleichen: Wird inzwischen mehr gebraucht, ist der Artikel wieder offen.

    got merkt sich je Artikel, welche Menge beim Abhaken gekauft war. Liefert die erledigten Schlüssel
    und trägt bei den anderen die Fehlmenge ein."""
    done = []
    for row in rows:
        bought = got.get(row["key"], 0)
        # Von Grundzutaten kauft man mindestens eine ganze Packung.
        reach = max(bought, data["articles"][row["a"]]["pack"]) if row.get("staple") else bought
        if row["key"] in got and reach >= row["amount"] - 1e-6:
            done.append(row["key"])
        elif row.get("staple"):
            continue
        elif bought:
            article = data["articles"][row["a"]]
            row["missing"] = quantity(article, math.ceil((row["amount"] - bought) / article["pack"] - 1e-6))
    return done


def rough(article, amount):
    """Gerundete Menge einer Grundzutat, zum Beispiel "ca. 860 g"."""
    if article["unit"] == "Stk":
        return f"{math.ceil(amount)} ×"
    if amount >= 1000:
        big = f"{amount / 1000:.1f}".removesuffix(".0").replace(".", ",")
        return f"ca. {big} " + {"g": "kg", "ml": "l"}[article["unit"]]
    return f"ca. {max(5, round(amount / 5) * 5)} {article['unit']}"


def quantity(article, packs):
    unit, pack = article["unit"], article["pack"]
    total = packs * pack
    if unit == "Stk":
        return f"{total:g}" + (" Stück" if pack > 1 else " ×")
    big = {"g": "kg", "ml": "l"}[unit]
    text = f"{total / 1000:g} {big}" if total >= 1000 else f"{total:g} {unit}"
    text = text.replace(".", ",")
    if packs > 1 and pack not in (1000,):
        size = f"{pack / 1000:g} {big}" if pack >= 1000 else f"{pack:g} {unit}"
        text += f" ({packs} × {size.replace('.', ',')})"
    return text


def has(recipe, group):
    return any(i["a"] in group for i in recipe["items"])


def balance(data, days, factors):
    """Wochenbilanz nach den Empfehlungen der DGE."""
    settings = data["settings"]
    chosen = [r for r in map(data["recipes"].get, days) if r]
    kinds = [r["kind"] for r in chosen]
    need, mid, _ = needed(data, days, factors)
    grams = 0
    for amounts in (need, mid):
        for aid, amount in amounts.items():
            article = data["articles"].get(aid)
            if aid in PRODUCE_GRAMS:
                grams += amount * PRODUCE_GRAMS[aid]
            elif article and article["cat"] == CATEGORIES[0] and article["unit"] == "g" and aid not in NOT_PRODUCE:
                grams += amount
    daily = int(round(grams / max(factors["person_days"], 1), -1))
    legumes = sum(has(r, LEGUMES) for r in chosen)
    ready = sum(has(r, READY_MADE) for r in chosen)
    fish, meat, sweet = (kinds.count(k) for k in ("fisch", "fleisch", "suess"))
    return [
        {"name": "Obst und Gemüse" + (", ohne Brotzeit" if factors.get("supper_cost") else ""), "value": f"ca. {daily} g pro Person und Tag", "ok": daily >= 400},
        {"name": "Hülsenfrüchte", "value": f"{legumes}× (Ziel: mindestens {MIN_LEGUMES}×)", "ok": legumes >= MIN_LEGUMES},
        {"name": "Fisch", "value": f"{fish}× (Ziel: {settings['fish']}×)", "ok": fish == settings["fish"]},
        {"name": "Fleisch", "value": f"{meat}× (höchstens {settings['max_meat']}×)", "ok": meat <= settings["max_meat"]},
        {"name": "Süße Hauptgerichte", "value": f"{sweet}× (höchstens {MAX_SWEET}×)", "ok": sweet <= MAX_SWEET},
        {"name": "Fertigprodukte", "value": f"{ready}× (höchstens {MAX_READY}×)", "ok": ready <= MAX_READY},
    ]


def _ideas(data, ideas, week, count, shared=False):
    """Ideen ohne ungeliebte Zutaten, jede Woche ab einer anderen Stelle. shared: Es essen alle dasselbe,
    deshalb fallen bei Kuhmilcheiweiß-Unverträglichkeit Ideen mit Milchprodukten weg."""
    out = set(data["dislikes"])
    if shared and "milcheiweiss" in avoided(data):
        out |= {aid for aid, a in data["articles"].items() if a.get("milk") in ("kuh", "laktosefrei")}
    good = [text for text, parts in ideas if not set(parts) & out]
    start = dt.date.fromisoformat(week).toordinal() // 7 * count
    return [good[(start + i) % len(good)] for i in range(count)] if good else []


def lunches(data, week):
    """Die zweite Mahlzeit neben dem warmen Gericht.

    Wird abends gekocht, gibt es mittags Reste vom Vorabend, nach süßen Gerichten etwas Kaltes.
    Wird mittags gekocht, gibt es abends Brotzeit."""
    if warm_meal(data, week) == "noon":
        factors = portions(data, week)
        return [(s["name"] if s and n else "Brotzeit") if here else "Niemand da"
                for s, n, here in zip(factors["suppers"], factors["supper"], factors["evening_people"])]
    monday = dt.date.fromisoformat(week)
    before = data["plans"].get((monday - dt.timedelta(days=7)).isoformat())
    evenings = [before["days"][6] if before else ""] + data["plans"][week]["days"][:6]
    here = portions(data, week)["noon_people"]
    ideas, out = _ideas(data, LUNCHES, week, 7, shared=True), []
    for index, rid in enumerate(evenings):
        recipe = data["recipes"].get(rid)
        if not here[index]:
            out.append("Niemand da")
        elif recipe and recipe["kind"] != "suess":
            out.append("Reste vom Vorabend: " + recipe["name"])
        else:
            out.append(ideas[index] if ideas else "Brotzeit")
    return out


def boxes(data, week):
    return _ideas(data, BOXES, week, 5)


def recent_use(data, week):
    """Rezept -> vor wie vielen Wochen es zuletzt dran war (nur die letzten Monate)."""
    monday, used = dt.date.fromisoformat(week), {}
    for back in range(MEMORY_WEEKS, 0, -1):
        plan = data["plans"].get((monday - dt.timedelta(weeks=back)).isoformat())
        for rid in plan["days"] if plan else []:
            used[rid] = back
    return used


def is_staple(data, aid):
    return (data["articles"].get(aid) or {}).get("staple", False)


def mains(data, recipe):
    """Hauptzutaten eines Gerichts, an denen sich Wiederholungen in der Woche zeigen."""
    out = set()
    for item in recipe["items"]:
        aid = item["a"]
        if item.get("opt") or aid in MINOR or item["n"] < AT_LEAST.get(aid, 0):
            continue
        article = data["articles"].get(aid)
        if aid in SAME:
            out.add(SAME[aid])
        elif article and article["cat"] in FRESH and not article.get("staple"):
            out.add(aid)
    return out


def traits(data, recipe, month):
    """Was score von einem Gericht wissen muss. Es ändert sich beim Suchen nicht und wird nur einmal ermittelt."""
    items, name = recipe["items"], recipe["name"].lower()
    extra = 3 * max(0, sum(not is_staple(data, i["a"]) for i in items) - EASY_ITEMS)
    extra += TASTE.get((data["ratings"].get(recipe["id"]) or {}).get("v"), 0)
    extra += 150 if recipe["months"] and month not in recipe["months"] else 0
    return {"id": recipe["id"], "kind": recipe["kind"], "side": recipe["side"], "mains": mains(data, recipe), "points": extra,
            "styles": [k for k, parts in enumerate(STYLES) if any(p in name for p in parts)],
            "long": max(0, recipe["minutes"] - EASY_MINUTES), "legumes": has(recipe, LEGUMES), "ready": has(recipe, READY_MADE),
            "rare": has(recipe, {RARE}), "eggs": any(i["a"] == "eier" and i["n"] >= 8 for i in items)}


def repeats(chosen):
    """Was sich in einer Woche wiederholt: (Hauptzutaten über ihrer Grenze, gleiche Zubereitungsarten)."""
    names = Counter(m for t in chosen for m in t["mains"])
    styles = Counter(k for t in chosen for k in t["styles"])
    return sum(max(0, n - OFTEN.get(m, 1)) for m, n in names.items()), sum(n - 1 for n in styles.values())


def score(data, week, days, used, factors, reserve=0, limit=None, known=None):
    """Strafpunkte eines Plans, kleiner ist besser. Ab limit wird nicht weiter gerechnet.

    known: Zwischenspeicher für traits, wenn viele Pläne einer Woche verglichen werden."""
    settings, recipes, known = data["settings"], data["recipes"], {} if known is None else known
    month = int(week[5:7])
    for rid in days:
        if rid in recipes and rid not in known:
            known[rid] = traits(data, recipes[rid], month)
    slots = [known.get(rid) for rid in days]
    chosen = [t for t in slots if t]
    kinds = [t["kind"] for t in chosen]
    points = 200 * max(0, kinds.count("fleisch") - settings["max_meat"])
    points += 150 * abs(kinds.count("fisch") - settings["fish"])
    points += 60 * max(0, kinds.count("suess") - MAX_SWEET)
    points += 50 * max(0, MIN_LEGUMES - sum(t["legumes"] for t in chosen))
    points += 40 * max(0, sum(t["ready"] for t in chosen) - MAX_READY)
    if any(back < RARE_WEEKS and rid in recipes and has(recipes[rid], {RARE}) for rid, back in used.items()):
        points += 150 * sum(t["rare"] for t in chosen)
    points += 500 * (len(chosen) - len({t["id"] for t in chosen}))
    for index, dish in enumerate(slots):
        if not dish:
            continue
        back = used.get(dish["id"], MEMORY_WEEKS + 1)
        points += 100 * (REPEAT_WEEKS + 1 - back) if back <= REPEAT_WEEKS else 4 * (MEMORY_WEEKS + 1 - back)
        # Schnelle Gerichte bevorzugen, am Wochenende darf es etwas länger dauern.
        points += dish["points"] + dish["long"] * (1.2 if index < 5 else 0.6)
        before = slots[index - 1] if index else None
        if before and before["side"] == dish["side"]:
            points += 10
        if before and before["kind"] == dish["kind"] == "fleisch":
            points += 15
    points += 25 * max(0, sum(t["eggs"] for t in chosen) - 1)
    same, style = repeats(chosen)
    points += 90 * same + 20 * style
    if limit is not None and points >= limit:
        return points
    total = shopping(data, days, factors)["total"]
    over = max(0, total + reserve - settings["budget"])
    points += 25 * over + (50 if over else 0)
    return points + total / 20


def pick_days(data, week, reserve=0, keep=(), rng=random):
    """Gerichte per Zufallssuche mit anschließender Verbesserung wählen. Leer, wo niemand warm isst.

    reserve: Geld, das in dieser Woche schon für anderes auf der Liste verplant ist.
    keep: Gerichte der ersten Tage, die stehen bleiben."""
    avoid = avoided(data)
    pool = [r["id"] for r in data["recipes"].values() if usable(data, r, avoid)]
    factors, used = portions(data, week), recent_use(data, week)
    keep = list(keep)
    open_days = [d for d in range(len(keep), 7) if factors["full"][d]]
    if not pool or not open_days:
        return keep + [""] * (7 - len(keep))
    best, best_points, known = None, None, {}
    for attempt in range(12):
        if attempt >= 4 and tidy(data, best, factors, reserve, known):
            break  # weitere Runden nur, wenn sich noch etwas wiederholt oder zu teuer ist
        days, start = keep + [""] * (7 - len(keep)), rng.sample(pool, min(len(pool), len(open_days)))
        for index, day in enumerate(open_days):
            days[day] = start[index % len(start)]
        if attempt >= 4 and attempt % 2:  # abwechselnd vom besten Plan aus weitersuchen, drei Tage neu gelost
            days = list(best)
            for day in rng.sample(open_days, min(3, len(open_days))):
                days[day] = rng.choice(pool)
        points = score(data, week, days, used, factors, reserve, known=known)
        for _ in range(3000):
            trial = list(days)
            i, j = rng.choice(open_days), rng.choice(open_days)
            if rng.random() < 0.3:
                trial[i], trial[j] = trial[j], trial[i]
            else:
                trial[i] = rng.choice(pool)
            value = score(data, week, trial, used, factors, reserve, points, known)
            if value < points:
                days, points = trial, value
        if best is None or points < best_points:
            best, best_points = days, points
    return best


def tidy(data, days, factors, reserve, known):
    """Nichts wiederholt sich, und die Woche liegt im Budget."""
    same, _ = repeats([known[r] for r in days if r in known])
    return not same and shopping(data, days, factors)["total"] + reserve <= data["settings"]["budget"]


def swap_day(data, week, days, index, reserve=0, rng=random):
    """Ein anderes passendes Gericht für einen Tag, zufällig aus den besten fünf."""
    pool = [r["id"] for r in data["recipes"].values() if usable(data, r) and r["id"] not in days]
    if not pool:
        return days[index]
    used, factors = recent_use(data, week), portions(data, week)
    known = {}
    ranked = sorted(((score(data, week, days[:index] + [r] + days[index + 1:], used, factors, reserve, known=known), r)
                     for r in pool))
    near = [r for points, r in ranked[:5] if points <= ranked[0][0] + 30]
    return rng.choice(near)

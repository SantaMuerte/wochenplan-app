"""Plan zusammenstellen und Einkaufsliste berechnen. Reine Funktionen ohne Dateizugriff."""

import datetime as dt
import math
import random

from seed import (BOXES, CATEGORIES, LEGUMES, LUNCHES, NOT_PRODUCE, PRODUCE_GRAMS,
                  READY_MADE, suppers)

REPEAT_WEEKS = 3
WEIGHTS = {"erwachsen": 1.0, "schulkind": 0.7, "kleinkind": 0.4}  # Portionsgrößen
FULL_WEIGHT = 4.2  # Erwachsenenportionen, für die alle Mengen angegeben sind
DINNER_SHARE = 2 / 3  # Rest eines Gerichts ist das Mittagessen am nächsten Tag
ROUNDING = 0.03  # so viel darf fehlen, bevor eine weitere Packung auf die Liste kommt
MIN_LEGUMES, MAX_SWEET, MAX_READY = 2, 1, 1
UMLAUTS = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss"})
MEALS = ("noon", "evening")
SUPPERS = suppers()
MID_WEEK = 3  # ab Donnerstag kommt das Brot aus dem Nachkauf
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


def warm_meal(data, week):
    """Wann es in dieser Woche warm gibt. Vergangene Wochen behalten, was damals galt."""
    return (data["plans"].get(week) or {}).get("warm") or data["settings"]["warm"]


def portions(data, week):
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
            "suppers": pick_suppers(data, week), "supper": [e[0] / FULL_WEIGHT if d >= first else 0 for d, e in enumerate(evening)],
        }
    else:
        warm = {
            "full": [e[0] / FULL_WEIGHT for e in evening],
            "with_rest": [(DINNER_SHARE * e[0] + (1 - DINNER_SHARE) * n) / FULL_WEIGHT if e[0] else 0
                          for e, n in zip(evening, noon_next)],
            "rest_people": [n[1] for n in noon[1:]] + [headcount(data, after, "noon", 0)[1]],
            "warm_people": [e[1] for e in evening], "suppers": [None] * 7, "supper": [0] * 7,
        }
    return {
        **warm,
        "main": sum(share) / 7, "mid": sum(share[3:]) / 4,
        "noon_people": [n[1] for n in noon], "evening_people": [e[1] for e in evening],
        "person_days": sum(n[1] + e[1] for n, e in zip(noon, evening)) / 2,
    }


def pick_suppers(data, week):
    """Sieben Brotzeiten, jede Woche andere. Alle essen dasselbe, deshalb muss es für alle passen: Bei
    Kuhmilcheiweiß-Unverträglichkeit fallen Ideen mit Milchprodukten weg, Laktose wird ersetzt.
    Passt eine nicht mehr, rückt nur für diesen Tag eine andere nach."""
    avoid, count = avoided(data), len(SUPPERS)
    start = dt.date.fromisoformat(week).toordinal() // 7 * 7

    def fits(supper):
        milk = {(data["articles"].get(i["a"]) or {}).get("milk") for i in supper["items"]}
        return not ("milcheiweiss" in avoid and milk & {"kuh", "laktosefrei"}) and not any(
            i["a"] not in data["articles"] or skipped(data, i, avoid) for i in supper["items"])

    order = [SUPPERS[(start + i) % count] for i in range(count)]
    good = [s for s in order if fits(s)]
    spare = [s for s in order[7:] if fits(s)]
    out = [s if fits(s) else spare.pop(0) if spare else None for s in order[:7]]
    return [s or (good[i % len(good)] if good else None) for i, s in enumerate(out)]


def needed(data, days, factors):
    """Tatsächlich gebrauchte Mengen: (Haupteinkauf, Nachkauf, wofür)."""
    recipes, avoid = data["recipes"], avoided(data)
    need, sources, mid = {}, {}, {}
    for aid, n in split_base(data, data["base"]["main"]):
        need[aid] = need.get(aid, 0) + n * factors["main"]
        sources.setdefault(aid, []).append("Grundeinkauf")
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
    for index, supper in enumerate(factors["suppers"]):
        factor = factors["supper"][index]
        for item in supper["items"] if supper and factor else []:
            aid, n = cooked(data, item, avoid)
            if index >= MID_WEEK and mid and data["articles"][aid]["cat"] == CATEGORIES[1]:
                mid[aid] = mid.get(aid, 0) + n * factor
                continue
            need[aid] = need.get(aid, 0) + n * factor
            if DAYS[index][:2] not in sources.setdefault(aid, []):
                sources[aid].append(DAYS[index][:2])
    return need, mid, sources


def nutrition(data, recipe):
    """Nährwerte einer Erwachsenenportion: kcal, Eiweiß, Kohlenhydrate, Fett, Ballaststoffe in g.

    Süße Gerichte und Brotzeiten reichen für eine Mahlzeit, alle anderen auch für Reste."""
    total, missing, avoid = [0.0] * 5, [], avoided(data)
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

    def check(article):
        return careful and article.get("milk") == "pruefen"

    def rows(amounts, part):
        out = []
        for aid, amount in amounts.items():
            article = articles.get(aid)
            if not article or amount <= 0:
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
    total = sum(r["price"] for r in main + late + extras + fixed)
    return {"fixed": fixed, "main": main, "mid": late, "extras": extras, "total": round(total, 2)}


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


def supper_legumes(factors):
    """An wie vielen Abenden die Brotzeit Hülsenfrüchte enthält."""
    return sum(bool(s and n and has(s, LEGUMES)) for s, n in zip(factors["suppers"], factors["supper"]))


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
    legumes = sum(has(r, LEGUMES) for r in chosen) + supper_legumes(factors)
    ready = sum(has(r, READY_MADE) for r in chosen)
    fish, meat, sweet = (kinds.count(k) for k in ("fisch", "fleisch", "suess"))
    return [
        {"name": "Obst und Gemüse", "value": f"ca. {daily} g pro Person und Tag", "ok": daily >= 400},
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
    """Rezept -> vor wie vielen Wochen es zuletzt dran war (nur die letzten Wochen)."""
    monday, used = dt.date.fromisoformat(week), {}
    for back in range(REPEAT_WEEKS, 0, -1):
        plan = data["plans"].get((monday - dt.timedelta(weeks=back)).isoformat())
        for rid in plan["days"] if plan else []:
            used[rid] = back
    return used


def score(data, week, days, used, factors, reserve=0):
    """Strafpunkte eines Plans, kleiner ist besser."""
    settings, recipes = data["settings"], data["recipes"]
    month = dt.date.fromisoformat(week).month
    chosen = [recipes.get(r) for r in days]
    kinds = [r["kind"] for r in chosen if r]
    points = 200 * max(0, kinds.count("fleisch") - settings["max_meat"])
    points += 150 * abs(kinds.count("fisch") - settings["fish"])
    points += 60 * max(0, kinds.count("suess") - MAX_SWEET)
    points += 50 * max(0, MIN_LEGUMES - supper_legumes(factors) - sum(has(r, LEGUMES) for r in chosen if r))
    points += 40 * max(0, sum(has(r, READY_MADE) for r in chosen if r) - MAX_READY)
    ids = [r for r in days if r]
    points += 500 * (len(ids) - len(set(ids)))
    for index, recipe in enumerate(chosen):
        if not recipe:
            continue
        points += {1: 300, 2: 200, 3: 100}.get(used.get(recipe["id"]), 0)
        if recipe["months"] and month not in recipe["months"]:
            points += 150
        if index < 5 and recipe["minutes"] > 50:
            points += 12
        before = chosen[index - 1] if index else None
        if before and before["side"] == recipe["side"]:
            points += 10
        if before and before["kind"] == recipe["kind"] == "fleisch":
            points += 15
    points += 25 * max(0, sum(i["a"] == "eier" and i["n"] >= 8 for r in chosen if r for i in r["items"]) - 1)
    sides = [r["side"] for r in chosen if r]
    points += sum(8 * max(0, sides.count(s) - 2) for s in set(sides))
    total = shopping(data, days, factors)["total"]
    points += 25 * max(0, total + reserve - settings["budget"])
    return points + total / 20


def pick_days(data, week, reserve=0, rng=random):
    """Gerichte per Zufallssuche mit anschließender Verbesserung wählen. Leer, wo niemand warm isst.

    reserve: Geld, das in dieser Woche schon für anderes auf der Liste verplant ist."""
    avoid = avoided(data)
    pool = [r["id"] for r in data["recipes"].values() if usable(data, r, avoid)]
    factors, used = portions(data, week), recent_use(data, week)
    open_days = [d for d in range(7) if factors["full"][d]]
    if not pool or not open_days:
        return [""] * 7
    best, best_points = None, None
    for _ in range(4):
        days, start = [""] * 7, rng.sample(pool, min(len(pool), len(open_days)))
        for index, day in enumerate(open_days):
            days[day] = start[index % len(start)]
        points = score(data, week, days, used, factors, reserve)
        for _ in range(400):
            trial = list(days)
            i, j = rng.choice(open_days), rng.choice(open_days)
            if rng.random() < 0.3:
                trial[i], trial[j] = trial[j], trial[i]
            else:
                trial[i] = rng.choice(pool)
            value = score(data, week, trial, used, factors, reserve)
            if value < points:
                days, points = trial, value
        if best is None or points < best_points:
            best, best_points = days, points
    return best


def swap_day(data, week, days, index, reserve=0, rng=random):
    """Ein anderes passendes Gericht für einen Tag, zufällig aus den besten fünf."""
    pool = [r["id"] for r in data["recipes"].values() if usable(data, r) and r["id"] not in days]
    if not pool:
        return days[index]
    used, factors = recent_use(data, week), portions(data, week)
    ranked = sorted(((score(data, week, days[:index] + [r] + days[index + 1:], used, factors, reserve), r)
                     for r in pool))
    near = [r for points, r in ranked[:5] if points <= ranked[0][0] + 30]
    return rng.choice(near)

"""Plan zusammenstellen und Einkaufsliste berechnen. Reine Funktionen ohne Dateizugriff."""

import datetime as dt
import math
import random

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
PARTS = ("brot", "belag", "gemuese", "obst", "knabbern")
SAUSAGE, MAX_SAUSAGE = {"Aufschnitt", "Salami"}, 2  # Abende mit Wurst pro Woche
SEARCH_STEPS = 800
PLANT_CHEESE = {"vegane_scheiben", "veganer_reibekaese", "veganer_feta"}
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
            "suppers": pick_suppers(data, week),
            "supper": [e[0] / FULL_WEIGHT if d >= first else 0 for d, e in enumerate(evening)],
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


def fits_all(data, item, avoid):
    """Für die Brotzeiten aus Version 0.3.3: Verträgt und mag jeder diese Zutat?"""
    article = data["articles"].get(item["a"])
    return bool(article) and not skipped(data, item, avoid) and not (
        "milcheiweiss" in avoid and article["milk"] in ("kuh", "laktosefrei"))


def supper_sorts(data, week, day, avoid):
    """Welche Sorten an diesem Abend gehen: {Baustein: {Name: Zutaten}}."""
    month = (dt.date.fromisoformat(week) + dt.timedelta(days=day)).month
    sorts = {part: {o["name"]: use for o in options if (use := supper_items(data, o, month, avoid)) is not None}
             for part, options in SUPPER_PARTS.items()}
    other = sorts.pop("belag_ohne")
    return {**sorts, "belag": sorts["belag"] or other}


def supper_names(week, day, sorts, wanted):
    """{Baustein: Name}. Was gewünscht ist und geht, bleibt. Sonst wechseln die Sorten jeden Tag, und wo eine
    nicht passt, rückt eine andere nach."""
    start, out = dt.date.fromisoformat(week).toordinal() // 7, {}
    for part in PARTS:
        if (wanted or {}).get(part) in sorts[part]:
            out[part] = wanted[part]
            continue
        names = [o["name"] for o in SUPPER_PARTS[part]]
        if part == "belag" and not set(names) & set(sorts[part]):
            names = [o["name"] for o in SUPPER_PARTS["belag_ohne"]]
        good = [n for n in names if n in sorts[part]]
        # Zum Knabbern reichen zwei Sorten pro Woche, sonst liegen viele angebrochene Packungen herum.
        first = names[(start + (day % 2 if part == "knabbern" else day)) % len(names)]
        if good:
            out[part] = first if first in good else good[(start + day) % len(good)]
    return out


def build_supper(data, sorts, names):
    """Name und Zutaten einer Brotzeit, None, wenn gar nichts passt."""
    if not names:
        return None
    label = names.get("belag")
    if label and any(data["articles"][a]["swap"] is None and a in PLANT_CHEESE for a, _ in sorts["belag"][label]):
        cheese, *rest = label.split(" und ")  # Der Käse steht immer vorn, nur für ihn gilt der Zusatz.
        label = " und ".join([cheese + " (auch pflanzlich)", *rest])
    main = " mit ".join(x for x in (names.get("brot"), label) if x)
    extra = [names[p] for p in ("gemuese", "obst", "knabbern") if p in names]
    side = " und ".join(x for x in (", ".join(extra[:-1]), *extra[-1:]) if x)
    return {"name": ", dazu ".join(x for x in (main, side) if x),
            "items": [{"a": a, "n": n, **({"fruit": True} if part == "obst" else {})}
                      for part, name in names.items() for a, n in sorts[part][name]]}


def pick_suppers(data, week):
    """Sieben Brotzeiten aus Brot, Belag, Gemüse, Obst und etwas zum Knabbern.

    plan["supper"] merkt sich je Abend die Sorten, die getauscht oder wegen des Budgets gewählt wurden."""
    avoid, plan, days = avoided(data), data["plans"].get(week) or {}, []
    kept, chosen = plan.get("suppers") or [None] * 7, plan.get("supper") or [None] * 7
    for day in range(7):
        if not chosen[day] and kept[day] and all(fits_all(data, i, avoid) for i in kept[day]["items"]):
            uses = [cooked(data, i, avoid) for i in kept[day]["items"]]
            days.append({"name": kept[day]["name"], "items": [{"a": a, "n": n} for a, n in uses]})
            continue
        sorts = supper_sorts(data, week, day, avoid)
        days.append(build_supper(data, sorts, supper_names(week, day, sorts, chosen[day] and chosen[day]["sorts"])))
    return days


def monotony(week_names):
    """Strafpunkte für zu wenig Abwechslung am Abend."""
    points = 0
    for part, most in (("belag", 2), ("gemuese", 3)):
        names = [n.get(part) for n in week_names if n and n.get(part)]
        points += sum(max(0, names.count(n) - most) for n in set(names))
        points += 3 * sum(bool(a and b and a.get(part) and a.get(part) == b.get(part)) for a, b in zip(week_names, week_names[1:]))
    sausage = sum(bool(n and SAUSAGE & set((n.get("belag") or "").split(" und "))) for n in week_names)
    return points + 5 * max(0, sausage - MAX_SAUSAGE)


def save_money(data, week, first=0, reserve=0):
    """Liegt der Plan über dem Budget, abends günstigere Sorten nehmen. Gerechnet wird mit ganzen Packungen.

    Selbst getauschte Abende und die vor first bleiben. Liefert plan["supper"] neu oder None, wenn nichts zu tun ist."""
    plan, budget = data["plans"][week], data["settings"]["budget"] - reserve
    factors, avoid = portions(data, week), avoided(data)
    chosen, kept = plan.get("supper") or [None] * 7, plan.get("suppers") or [None] * 7
    total = shopping(data, plan["days"], factors)["total"]
    free = [d for d in range(first, 7) if factors["supper"][d] and not (chosen[d] and chosen[d].get("own")) and not kept[d]]
    if total <= budget or not free:
        return None
    sorts = [supper_sorts(data, week, d, avoid) for d in range(7)]
    names = [supper_names(week, d, sorts[d], chosen[d] and chosen[d]["sorts"]) for d in range(7)]
    before_total = total
    points, rng, suppers = 5 * (total - budget) + monotony(names), random.Random(week), list(factors["suppers"])
    before = [dict(n) for n in names]
    for _ in range(SEARCH_STEPS):
        if total <= budget:
            break
        day, part = rng.choice(free), rng.choice(PARTS)
        if len(sorts[day][part]) < 2:
            continue
        trial = {**names[day], part: rng.choice(list(sorts[day][part]))}
        meals = suppers[:day] + [build_supper(data, sorts[day], trial)] + suppers[day + 1:]
        value = shopping(data, plan["days"], {**factors, "suppers": meals})["total"]
        score_now = 5 * max(0, value - budget) + monotony(names[:day] + [trial] + names[day + 1:])
        if score_now <= points:  # gleich gut zählt auch, denn oft spart erst der zweite Tausch eine Packung
            points, total, suppers, names[day] = score_now, value, meals, trial
    if total >= before_total:
        return None  # Ohne Ersparnis bleiben die Abende, wie sie sind.
    return [{"own": False, "sorts": names[d]} if d in free and names[d] != before[d] else chosen[d] for d in range(7)]


def swap_supper(data, week, day, reserve=0, rng=random):
    """Eine andere Brotzeit für einen Abend: anderer Belag und möglichst auch anderes dazu, wenn es geht im Budget."""
    plan, factors, avoid = data["plans"][week], portions(data, week), avoided(data)
    sorts = supper_sorts(data, week, day, avoid)
    chosen = (plan.get("supper") or [None] * 7)[day]
    now = supper_names(week, day, sorts, chosen and chosen["sorts"])
    around = [((plan.get("supper") or [None] * 7)[d] or {}).get("sorts") for d in range(7)]
    around = [supper_names(week, d, supper_sorts(data, week, d, avoid), around[d]) for d in range(7)]
    best, best_points = now, None
    for _ in range(30):
        trial = {part: rng.choice([n for n in sorts[part] if n != now[part]] or [now[part]]) for part in now if part != "brot"}
        trial = {part: trial.get(part, now.get(part)) for part in PARTS if part in now}
        if rng.random() < 0.5 and "brot" in now:
            trial["brot"] = rng.choice(list(sorts["brot"]))
        meals = factors["suppers"][:day] + [build_supper(data, sorts, trial)] + factors["suppers"][day + 1:]
        total = shopping(data, plan["days"], {**factors, "suppers": meals})["total"]
        points = (5 * max(0, total + reserve - data["settings"]["budget"])
                  + monotony(around[:day] + [trial] + around[day + 1:]) + 3 * rng.random())
        if best_points is None or points < best_points:
            best, best_points = trial, points
    return best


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
            if index >= MID_WEEK and mid and data["articles"][aid]["cat"] == CATEGORIES[1]:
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
    """Rezept -> vor wie vielen Wochen es zuletzt dran war (nur die letzten Monate)."""
    monday, used = dt.date.fromisoformat(week), {}
    for back in range(MEMORY_WEEKS, 0, -1):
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
    points += 50 * max(0, MIN_LEGUMES - sum(has(r, LEGUMES) for r in chosen if r))
    points += 40 * max(0, sum(has(r, READY_MADE) for r in chosen if r) - MAX_READY)
    rare = {rid for rid in recipes if has(recipes[rid], {RARE})}
    if any(used.get(rid, RARE_WEEKS) < RARE_WEEKS for rid in rare):
        points += 150 * sum(r in rare for r in days)
    ids = [r for r in days if r]
    points += 500 * (len(ids) - len(set(ids)))
    for index, recipe in enumerate(chosen):
        if not recipe:
            continue
        back = used.get(recipe["id"], MEMORY_WEEKS + 1)
        points += 100 * (REPEAT_WEEKS + 1 - back) if back <= REPEAT_WEEKS else 4 * (MEMORY_WEEKS + 1 - back)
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

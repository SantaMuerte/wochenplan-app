"""Brotzeiten der Versionen 0.3.3 bis 0.3.5.

Seit 0.4 gibt die App abends keine Sorten mehr vor. Für Wochen, in denen beim Update schon eingekauft war oder die
vorbei sind, legt pick_suppers einmalig fest, was damals auf dem Plan stand.
"""

import datetime as dt

from planner import SUPPER_PARTS, avoided, cooked, skipped, supper_items

PARTS = ("brot", "belag", "gemuese", "obst", "knabbern")
PLANT_CHEESE = {"vegane_scheiben", "veganer_reibekaese", "veganer_feta"}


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

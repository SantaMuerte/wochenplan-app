"""Preise der Märkte abrufen, passenden Artikeln zuordnen und mitteln. Nur Python-Standardbibliothek.

Aldi Süd:            Preise aus dem Sortiment auf aldi-sued.de.
Alle anderen Märkte: Open Prices von Open Food Facts (ODbL), Preise von Kassenzetteln und Regalschildern,
                     die Freiwillige eintragen. Deshalb sind dort nicht alle Artikel dabei.
Selbst eingetragene Preise haben Vorrang, bis sie KEEP_HAND Tage alt sind.
"""

import datetime as dt
import http.client
import json
import re
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request

from preisregeln import CATEGORIES, FRESH, RULES

MARKETS = {"aldi": "Aldi Süd", "lidl": "Lidl", "penny": "Penny", "rewe": "Rewe", "edeka": "Edeka"}
BRANDS = {"aldi": r"\baldi s(ü|ue|u)d", "lidl": r"\blidl\b", "penny": r"\bpenny\b", "rewe": r"\brewe\b", "edeka": r"\bedeka\b|\be[ -]?center\b"}
AGENT = "Wochenplan-App (private Haushalts-App)"
ALDI = "https://api.aldi-sued.de/v3/product-search"
OPEN = "https://prices.openfoodfacts.org/api/v1/prices"
KEEP_HAND = 90    # so lange gilt ein selbst eingetragener Preis vor einem abgerufenen
MAX_AGE = 365     # ältere Preise zählen nicht mehr mit
PLAUSIBLE = 2.5   # weiter weg vom bisherigen Richtwert ist es wahrscheinlich ein anderes Produkt
PAUSE = 0.7       # Sekunden zwischen zwei Abfragen


class PriceError(Exception):
    """Fehler, dessen Text dem Benutzer gezeigt wird."""


def fetch(url, query):
    request = urllib.request.Request(url + "?" + urllib.parse.urlencode(query),
                                     headers={"User-Agent": AGENT, "Accept": "application/json"})
    for attempt in (1, 2, 3):
        time.sleep(PAUSE)
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                return json.load(answer)
        except (OSError, http.client.HTTPException, ValueError) as e:
            code = getattr(e, "code", 0)
            if attempt == 3 or 400 <= code < 500 and code != 429:
                raise
            time.sleep(10 * attempt)


# ---------- Namen und Packungsgrößen lesen ----------

SIZE = re.compile(r"(?:(\d+)\s*[x×]\s*)?(\d+(?:[.,]\d+)?)\s*(kg|g|l|ml|cl|stück|stk|er)\b", re.I)
FACTOR = {"kg": 1000, "g": 1, "l": 1000, "ml": 1, "cl": 10}


def size_of(text):
    """(Menge, Art) aus "2 kg", "6 x 0,5 l" oder "10 Stück", Art ist "menge" oder "stueck"."""
    found = SIZE.search(text or "")
    if not found:
        return None
    count, value, unit = int(found[1] or 1), float(found[2].replace(",", ".")), found[3].lower()
    if unit in FACTOR:
        return count * value * FACTOR[unit], "menge"
    return count * value, "stueck"


def clean(name):
    """Produktname ohne Packungsgröße: "Speisequark 250 g, 20 % Fett" wird zu "Speisequark, 20 % Fett"."""
    return re.sub(r"\s+,", ",", SIZE.sub("", name)).strip(" ,")


def money(text):
    found = re.search(r"(\d+)[.,](\d\d)", str(text or ""))
    return int(found[1]) + int(found[2]) / 100 if found else None


def fits(rule, name):
    return re.search(rule["yes"], name, re.I) and not (rule["no"] and re.search(rule["no"], name, re.I))


def quote_for(article, rule, name, size, price):
    """Preis und Packung in der Einheit des Artikels, None, wenn das Produkt nicht passt."""
    if not price or price <= 0 or not fits(rule, name):
        return None
    amount, kind = size or (None, None)
    low, high = rule["range"]
    if article["unit"] == "Stk":
        if kind == "stueck":
            pack = amount if article["pack"] > 1 else 1
        elif low and (kind != "menge" or not low <= amount <= high):
            return None
        else:
            pack = article["pack"]
    elif kind != "menge" or not low <= amount <= high:
        return None
    else:
        pack = amount
    quote = {"price": round(price, 2), "pack": pack, "name": name[:120]}
    ratio = unit_price(quote) / (article["guide"] or unit_price(quote))
    return quote if 1 / PLAUSIBLE <= ratio <= PLAUSIBLE else None


def unit_price(quote):
    return quote["price"] / quote["pack"]


# ---------- Quellen ----------

def from_aldi(articles, today, get=fetch):
    """{Artikel: Preis} aus dem Sortiment von Aldi Süd, je Artikel das günstigste passende Produkt."""
    wanted = {aid: r for aid, r in RULES.items() if aid in articles}
    found = {}
    for category in CATEGORIES.values():
        offset, total = 0, 1
        while offset < total:
            page = get(ALDI, {"currency": "EUR", "serviceType": "walk-in", "categoryKey": category,
                              "limit": 30, "offset": offset, "sort": "relevance"})
            rows, total = page["data"], page["meta"]["pagination"]["totalCount"]
            for row in rows:
                info = row.get("price") or {}
                price = money(info.get("wasPriceDisplay")) or (info.get("amountRelevant") or 0) / 100
                size = size_of(row.get("sellingSize")) or size_of(row["name"])
                for aid, rule in wanted.items():
                    best(found, aid, quote_for(articles[aid], rule, clean(row["name"]), size, price), articles[aid])
            offset += 30
            if not rows:
                break
    return {aid: {**q, "date": today.isoformat(), "source": "aldi"} for aid, q in found.items()}


def rank(quote, article):
    """Kleiner ist besser: erst Packungen in ähnlicher Größe, dann das günstigste Produkt.

    Der Kilopreis einer viel größeren Packung hilft nicht, wenn eine kleine gebraucht wird."""
    return not 0.5 <= quote["pack"] / article["pack"] <= 1.5, unit_price(quote)


def best(found, aid, quote, article):
    if quote and (aid not in found or rank(quote, article) < rank(found[aid], article)):
        found[aid] = quote


def market_of(location):
    name = f"{location.get('osm_brand') or ''} {location.get('osm_name') or ''}"
    return next((m for m, pattern in BRANDS.items() if re.search(pattern, name, re.I)), None)


def from_open_prices(articles, today, get=fetch):
    """{Markt: {Artikel: Preis}} aus Open Prices. Sonderangebote zählen mit ihrem normalen Preis oder gar nicht."""
    found = {m: {} for m in BRANDS}
    page, pages = 1, 1
    since = (today - dt.timedelta(days=MAX_AGE)).isoformat()
    while page <= min(pages, 400):
        answer = get(OPEN, {"currency": "EUR", "location__osm_address_country_code": "DE", "date__gte": since,
                            "size": 100, "page": page, "order_by": "id"})
        pages = answer["pages"]
        for row in answer["items"]:
            market = market_of(row.get("location") or {})
            price = row.get("price_without_discount") if row.get("price_is_discounted") else row.get("price")
            if not market or not price or not row.get("date"):
                continue
            if row.get("type") == "CATEGORY" or not row.get("product_code"):
                hits = fresh(articles, row, price)
            else:
                product = row.get("product") or {}
                name = str(product.get("product_name") or "")
                amount, unit = product.get("product_quantity"), product.get("product_quantity_unit") or "g"
                size = (float(amount), "menge") if amount and unit in ("g", "ml") else size_of(product.get("quantity"))
                hits = [(aid, quote_for(articles[aid], rule, name, size, price))
                        for aid, rule in RULES.items() if aid in articles]
            for aid, quote in hits:
                if quote:
                    found[market].setdefault(aid, []).append({**quote, "date": row["date"], "source": "open"})
        page += 1
    return {m: {aid: choose(rows, articles[aid]) for aid, rows in hits.items()} for m, hits in found.items()}


def fresh(articles, row, price):
    """Loses Obst und Gemüse steht ohne Strichcode in Open Prices, mit Preis je Kilo oder Stück."""
    aid = FRESH.get(row.get("category_tag"))
    article = articles.get(aid)
    if not article or any("organic" in str(t) for t in row.get("labels_tags") or []):
        return []
    per_kilo = row.get("price_per") == "KILOGRAM"
    if per_kilo != (article["unit"] == "g"):
        return []
    quote = {"price": round(price, 2), "pack": 1000 if per_kilo else 1, "name": f"{article['name']}, lose"}
    ratio = unit_price(quote) / (article["guide"] or unit_price(quote))
    return [(aid, quote)] if 1 / PLAUSIBLE <= ratio <= PLAUSIBLE else []


def choose(rows, article):
    """Aus mehreren Meldungen eines Markts: das passende günstigste Produkt, davon die neueste Meldung."""
    newest = {}
    for row in sorted(rows, key=lambda r: r["date"]):
        newest[row["name"], row["pack"]] = row
    return min(newest.values(), key=lambda q: rank(q, article))


# ---------- Übernehmen und mitteln ----------

def age(quote, today):
    return (today - dt.date.fromisoformat(quote["date"])).days


def merge(article, market, quote, today):
    """Einen abgerufenen Preis übernehmen, außer es gibt einen neueren oder einen frischen eigenen."""
    old = article["quotes"].get(market)
    if old and (old["source"] == "hand" and age(old, today) <= KEEP_HAND or old["date"] > quote["date"]):
        return
    article["quotes"][market] = quote


def counting(article, markets, today):
    """Die Marktpreise, die in den Mittelwert eingehen."""
    return {m: q for m, q in article["quotes"].items() if m in markets and age(q, today) <= MAX_AGE}


def apply(article, markets, today):
    """Preis des Artikels auf den Mittelwert der Märkte setzen. Ohne Marktpreise gilt der Richtwert."""
    quotes = counting(article, markets, today)
    if article["auto"] and quotes:
        mean = statistics.fmean(unit_price(q) for q in quotes.values())
        article["price"] = round(mean * article["pack"], 2)
    elif article["auto"] and article["guide"]:
        article["price"] = round(article["guide"] * article["pack"], 2)


REFUSED = "Die Seite lässt die automatische Abfrage gerade nicht zu. Die bisherigen Preise gelten weiter."


def collect(articles, today, get=fetch):
    """Alle Quellen abfragen: ({Markt: {Artikel: Preis}}, [Fehlertexte])."""
    result, errors = {}, []
    for label, work in (("Aldi Süd", lambda: {"aldi": from_aldi(articles, today, get)}),
                        ("Open Prices", lambda: from_open_prices(articles, today, get))):
        try:
            part = work()
            if not any(part.values()):
                raise PriceError("keine passenden Preise gefunden")
            for market, quotes in part.items():
                result[market] = {**quotes, **result.get(market, {})}  # die Preise vom Markt selbst gehen vor
        except PriceError as e:
            errors.append(f"{label}: {e}")
        except urllib.error.HTTPError as e:
            errors.append(f"{label}: " + (REFUSED if e.code in (401, 403) else f"Die Seite antwortet mit Fehler {e.code}."))
        except (OSError, http.client.HTTPException):
            errors.append(f"{label}: Keine Verbindung.")
        except (KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError) as e:
            print(f"{label}: unerwartete Antwort: {e!r}", flush=True)
            errors.append(f"{label}: Die Daten haben ein neues Format.")
    return result, errors

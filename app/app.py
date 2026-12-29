"""Wochenplan: kleine Web-App für Essensplan und Einkaufsliste.

Braucht nur die Standardbibliothek, außer für den KI-Zugang (ki.py)."""

import copy
import datetime as dt
import json
import math
import os
import re
import sys
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import brotzeit
import ki
import mailer
import planner
import preise
import seed

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
PORT = int(os.environ.get("PORT", "8080"))
STATIC = Path(__file__).parent / "static"
VERSION = (Path(__file__).parent / "VERSION").read_text("utf-8").strip()
KINDS = ("veg", "fleisch", "fisch", "suess")
DATA_VERSION = 8
AVOID = ("laktose", "milcheiweiss")
MILK = ("", "pruefen", "laktosefrei", "kuh")
CHECK_DAYS = 7  # so oft werden die Preise abgerufen
CHECK_RETRY_HOURS = 6
RETRY_MINUTES = 15
CATCH_UP_HOURS = 24
# Sicherungen: Dateiname JJJJ-MM-TT_HHMMSS_Art.json. Von den täglichen bleiben 14 und danach eine pro Woche.
BACKUP_KINDS = {"tag": "Automatisch", "hand": "Selbst gesichert", "update": "Vor einem Update", "vorher": "Vor dem Zurückholen"}
BACKUP_RE = re.compile(r"(\d{4}-\d\d-\d\d)_(\d{6})_(" + "|".join(BACKUP_KINDS) + r")\.json")
BACKUP_DAYS, BACKUP_WEEKS, BACKUP_OTHERS = 14, 8, 5
MAX_UPLOAD = 10_000_000
RATINGS = ("gut", "ok", "schlecht")
MIN_RATINGS = 3  # vorher hat eine Monatsauswertung nichts, woraus sie lernen kann
MAX_IMAGES, MAX_CALLS, MAX_BUYS, MAX_NAMES = 4, 500, 2000, 400
MAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


class Problem(Exception):
    """Fehler, dessen Text dem Benutzer gezeigt wird."""


def everyone_home():
    return {"noon": [[] for _ in range(7)], "evening": [[] for _ in range(7)],
            "noon_guests": [0] * 7, "evening_guests": [0] * 7}


def default_members():
    return [{"id": f"p{i}", "name": f"Person {i}", "kind": "erwachsen", "avoid": ""} for i in (1, 2)]


def default_settings():
    return {
        "budget": 100.0, "max_meat": 2, "fish": 1, "plant_share": 50, "warm": "evening",
        "supper_own": None, "bulk": {"on": False, "name": "Selgros"},
        "ai": {"model": "claude-haiku-5-5", "auto": True},
        "markets": list(preise.MARKETS), "price_auto": True,
        "auto": {"on": True, "weekday": 6, "time": "08:30"},
        "mail": {"on": False, "user": "", "to": [], "host": "smtp.mail.me.com", "port": 587, "url": ""},
    }


def new_in_7():
    """Felder, die mit Datenversion 7 dazukamen."""
    return {"ratings": {}, "stock": [], "buys": [], "insights": {"reports": [], "proposals": [], "rejected": []},
            "ai": {"calls": [], "spent": 0, "topups": []}}


def shop_key(data, shop):
    """Geschäft ohne Zusätze wie „City“ oder „Cash & Carry“, damit Gelerntes dazu passt."""
    text = shop.strip().lower()
    for label in [*preise.MARKETS.values(), data["settings"]["bulk"]["name"]]:
        first = (label.lower().split() or [""])[0]
        if first and re.search(rf"\b{re.escape(first)}\b", text):
            return first
    return text


def name_key(text):
    """Text auf dem Bon ohne Satzzeichen, damit kleine Unterschiede beim Lesen nicht stören."""
    return " ".join(re.sub(r"[\W_]+", " ", text.upper()).split())


def learn_names(data, buy, declined=(), old=None):
    """Merken, welcher Artikel hinter einem Text auf dem Bon steckt, für jedes Geschäft einzeln.

    declined: Texte, bei denen bewusst kein Artikel stehen soll. old: der Einkauf vor einer Änderung. Was darin
    gleich geblieben ist, wird nicht noch einmal gelernt, sonst käme ein später berichtigtes Kürzel zurück."""
    def same(row):
        return tuple(row[k] for k in ("name", "a", "count", "n"))

    shop = shop_key(data, buy["shop"])
    known = data["names"].setdefault(shop, {})
    seen = {same(row) for row in old["items"]} if old and shop_key(data, old["shop"]) == shop else set()
    for row in buy["items"]:
        if same(row) in seen and name_key(row["name"]) not in declined:
            continue
        key, article = name_key(row["name"]), data["articles"].get(row["a"])
        if not key or article and key == name_key(article["name"]):  # von Hand eingetragen
            continue
        if article or key in declined:
            known[key] = {"a": row["a"], "text": row["name"], "n": round(row["n"] / row["count"], 3), "date": buy["date"]}
        elif known.get(key, {}).get("a"):
            del known[key]
    newest = sorted(known, key=lambda k: known[k]["date"], reverse=True)[:MAX_NAMES]
    data["names"][shop] = {k: known[k] for k in newest}
    if not newest:
        del data["names"][shop]


class Store:
    """Alle Daten in einer JSON-Datei, das Mailpasswort getrennt daneben."""

    def __init__(self, folder):
        self.lock = threading.RLock()
        self.file, self.secret = folder / "wochenplan.json", folder / "mail-passwort"
        self.ai_key = folder / "ki-schluessel"
        self.backups = folder / "sicherungen"
        self.backups.mkdir(parents=True, exist_ok=True)
        self.data = self._load()
        if self.data.get("version", 1) < DATA_VERSION:
            try:
                self.backup("update")
            except OSError as e:
                print(f"Vor dem Update konnte nichts gesichert werden: {e}", flush=True)
        self._upgrade()

    def _load(self):
        backup = self.file.with_suffix(".bak")
        broken = False
        for path in (self.file, backup):
            if not path.exists():
                continue
            try:
                return json.loads(path.read_text("utf-8"))
            except ValueError:
                broken = True
                print(f"{path} ist beschädigt.", flush=True)
                path.replace(path.with_name(f"{path.name}.defekt-{int(time.time())}"))
        for name in self.backup_names() if broken else []:
            try:
                data = json.loads((self.backups / name).read_text("utf-8"))
                print(f"Es geht mit der Sicherung {name} weiter.", flush=True)
                return data
            except (OSError, ValueError):
                print(f"Die Sicherung {name} ist nicht lesbar.", flush=True)
        return {"settings": default_settings(), "articles": seed.articles(), "recipes": seed.recipes(),
                "base": seed.base(), "fixed": seed.fixed(), "version": DATA_VERSION, "dislikes": [], "members": default_members(),
                "standard": everyone_home(), "presence": {}, "plans": {}, "auto_state": {},
                "avoid": [], "avoid_known": False, "price_state": {}, "names": {}, **new_in_7()}

    def _upgrade(self):
        if self.data.get("version", 1) < 2:
            self._to_version_2()
        if self.data["version"] < 3:
            self._update_recipes(seed.V2_RECIPES)
            self.data["version"] = 3
        if self.data["version"] < 4:
            self._to_version_4()
        if self.data["version"] < 5:
            self.data["settings"].setdefault("warm", "evening")  # so hat die App bisher geplant
            self.data["version"] = 5
        if self.data["version"] < 6:
            fresh = seed.articles()
            for aid in seed.V6_ARTICLES:
                self.data["articles"].setdefault(aid, fresh[aid])
            if "knaecke" in self.data["articles"] and not self.data["articles"]["knaecke"]["nutri"]:
                self.data["articles"]["knaecke"]["nutri"] = fresh["knaecke"]["nutri"]
            for rid, recipe in seed.recipes().items():
                if rid in seed.V6_RECIPES:
                    self.data["recipes"].setdefault(rid, recipe)
            this_week = planner.monday_of(dt.date.today()).isoformat()
            for week, plan in self.data["plans"].items():
                # Wer schon eingekauft hat, behält seine Brotzeiten. Vergangenes bleibt ohnehin, wie es war.
                if planner.warm_meal(self.data, week) == "noon" and (week < this_week or plan.get("got")):
                    plan["suppers"] = seed.old_suppers(week)
            self.data["version"] = 6
        if self.data["version"] < 7:
            self._to_version_7()
        if self.data["version"] < 8:
            self._to_version_8()
        self._upgrade_ticks()

    def _to_version_7(self):
        """Einfache Gerichte, Bewertungen, Vorrat und KI ergänzen. Abends zählt ab jetzt ein Mittelwert."""
        data = self.data
        for key, value in new_in_7().items():
            data.setdefault(key, value)
        for key, value in default_settings().items():
            data["settings"].setdefault(key, value)
        for rid, recipe in seed.recipes().items():
            if rid in seed.V7_RECIPES:
                data["recipes"].setdefault(rid, recipe)
        this_week = planner.monday_of(dt.date.today()).isoformat()
        for week, plan in data["plans"].items():
            if planner.warm_meal(data, week) == "noon" and (week < this_week or plan.get("got")):
                # Schon eingekauft oder vorbei: Die Brotzeiten bleiben, wie sie auf dem Plan standen.
                plan["suppers"] = brotzeit.pick_suppers(data, week)
            else:
                plan.pop("suppers", None)
            plan.pop("supper", None)
        for rid, recipe in data["recipes"].items():
            if not recipe["active"]:  # bisher „Schmeckt uns nicht“
                data["ratings"].setdefault(rid, {"v": "schlecht", "date": dt.date.today().isoformat()})
        data["version"] = 7

    def _to_version_8(self):
        """Weitere Beilagen und Gerichte ergänzen und aus gespeicherten Kassenbons die Kürzel lernen."""
        data, fresh, recipes = self.data, seed.articles(), seed.recipes()
        for aid in seed.V8_ARTICLES:
            data["articles"].setdefault(aid, fresh[aid])
        for rid in seed.V8_RECIPES:
            data["recipes"].setdefault(rid, recipes[rid])
        data.setdefault("names", {})
        for buy in data["buys"]:
            learn_names(data, buy)
        data["version"] = 8

    def _update_recipes(self, known):
        """Mitgelieferte Rezepte erneuern, aber nur, wenn sie noch unverändert sind (Prüfsumme in known)."""
        for rid, recipe in seed.recipes().items():
            old = self.data["recipes"].get(rid)
            if old and seed.fingerprint(old) == known.get(rid):
                self.data["recipes"][rid] = {**recipe, "active": old["active"]}

    def _to_version_2(self):
        """Grundzutaten, feste Posten und Nährwerte ergänzen. Eigene Änderungen bleiben unangetastet."""
        data, fresh = self.data, seed.articles()
        articles, pantry = data["articles"], data["articles"].get("vorrat")
        for aid, article in fresh.items():
            if aid not in articles:
                articles[aid] = article
                if article["staple"] and pantry:
                    article["stock"] = pantry["stock"]
        for aid, article in articles.items():
            article.setdefault("staple", False)
            article.setdefault("nutri", fresh[aid]["nutri"] if aid in fresh else None)
        self._update_recipes(seed.V1_RECIPES)
        main = data["base"]["main"]
        if any(i["a"] == "vorrat" for i in main):
            main[:] = [i for i in main if i["a"] != "vorrat"]
            have = {i["a"] for i in main}
            main += [i for i in seed.base()["main"] if fresh[i["a"]]["staple"] and i["a"] not in have]
        used = {i["a"] for r in data["recipes"].values() for i in r["items"]} | {i["a"] for p in data["base"].values() for i in p}
        for aid in ("vorrat", "paniermehl"):
            if aid not in used:
                articles.pop(aid, None)
                data["dislikes"] = [a for a in data["dislikes"] if a != aid]
        data["fixed"], data["version"] = seed.fixed(), 2
        data["fixed"][0]["on"] = any(m["kind"] == "kleinkind" for m in data["members"])  # Windeln

    def _to_version_4(self):
        """Marktpreise, Milchersatz und Unverträglichkeiten ergänzen. Eigene Preise und Namen bleiben stehen."""
        data, fresh = self.data, seed.articles()
        for key, value in default_settings().items():
            data["settings"].setdefault(key, value)
        data.setdefault("avoid", [])
        data.setdefault("avoid_known", False)
        data.setdefault("price_state", {})
        for aid, article in fresh.items():
            old = data["articles"].setdefault(aid, article)
            price = seed.V3_PRICES.get(aid)
            if aid == "aufstrich" and old["name"] == "Frischkäse oder Hummus":
                old["name"] = article["name"]  # die Preise gelten für Hummus
            if old is not article:
                # Wer einen Preis selbst geändert hat, behält ihn. Der Rest folgt den Märkten.
                old["auto"] = old["price"] == price
                old["quotes"] = {}
                if aid in seed.V3_PACKS and (old["pack"], old["unit"]) == (seed.V3_PACKS[aid], article["unit"]) and old["auto"]:
                    old["pack"] = article["pack"]
                if old["auto"]:
                    old["price"] = round(article["price"] / article["pack"] * old["pack"], 2)
                    if old["unit"] == article["unit"]:
                        old["quotes"] = article["quotes"]
                old.update({k: article[k] for k in ("guide", "milk", "swap", "swap_lf")})
        for article in data["articles"].values():
            # Bei eigenen Artikeln weiß die App nicht, ob Milch drin ist, außer bei Obst und Gemüse.
            milk = "" if article["cat"] == seed.CATEGORIES[0] else "pruefen"
            for key, value in {"auto": False, "quotes": {}, "guide": article["price"] / article["pack"],
                               "milk": milk, "swap": None, "swap_lf": None}.items():
                article.setdefault(key, value)
        data["version"] = 4

    def _upgrade_ticks(self):
        """Häkchen aus der ersten Version hatten keine Menge. Sie gelten für die Menge von heute."""
        for week, plan in self.data["plans"].items():
            if "got" in plan:
                continue
            shop = planner.shopping(self.data, plan["days"], planner.portions(self.data, week))
            amounts = {r["key"]: r["amount"] for r in shop["main"] + shop["mid"]}
            plan["got"] = {key: amounts.get(key, 0) for key in plan.pop("checked", [])}

    def _write(self, path):
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        return tmp

    # ---------- Sicherungen ----------

    def backup_names(self):
        """Dateinamen, die neueste zuerst."""
        return sorted((p.name for p in self.backups.iterdir() if BACKUP_RE.fullmatch(p.name)), reverse=True)

    def backup(self, kind, now=None):
        """Den jetzigen Stand ablegen, ohne Mailpasswort, denn das steht nicht in den Daten."""
        with self.lock:
            path = self.backups / f"{now or dt.datetime.now():%Y-%m-%d_%H%M%S}_{kind}.json"
            os.replace(self._write(path), path)
            self._prune()
            return path.name

    def _prune(self):
        count, weeks = {}, set()
        for name in self.backup_names():
            day, _, kind = BACKUP_RE.fullmatch(name).groups()
            count[kind] = count.get(kind, 0) + 1
            if kind != "tag":
                keep = count[kind] <= BACKUP_OTHERS
            elif count[kind] <= BACKUP_DAYS:
                keep = True
            else:
                week = planner.monday_of(dt.date.fromisoformat(day))
                keep = week not in weeks and len(weeks) < BACKUP_WEEKS
                weeks.add(week)
            if not keep:
                (self.backups / name).unlink(missing_ok=True)

    def read_backup(self, name):
        if not BACKUP_RE.fullmatch(name) or not (self.backups / name).is_file():
            raise Problem("Diese Sicherung gibt es nicht mehr.")
        return (self.backups / name).read_bytes()

    def save(self):
        with self.lock:
            tmp = self._write(self.file)
            if self.file.exists():
                os.replace(self.file, self.file.with_suffix(".bak"))
            os.replace(tmp, self.file)

    def password(self):
        return self._read_secret(self.secret)

    def set_password(self, value):
        self._write_secret(self.secret, value)

    def key(self):
        """API-Schlüssel für die KI. Er steht wie das Mailpasswort nie in Daten oder Sicherungen."""
        return self._read_secret(self.ai_key)

    def set_key(self, value):
        self._write_secret(self.ai_key, value)

    @staticmethod
    def _read_secret(path):
        return path.read_text("utf-8").strip() if path.exists() else ""

    @staticmethod
    def _write_secret(path, value):
        if not value:
            path.unlink(missing_ok=True)
            return
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(value)


# ---------- Eingaben prüfen ----------

def number(value, name, low, high, whole=False):
    try:
        value = float(str(value).replace(",", "."))
    except ValueError:
        raise Problem(f"{name}: Bitte eine Zahl eintragen.") from None
    if not math.isfinite(value) or not low <= value <= high:
        raise Problem(f"{name}: Erlaubt sind Werte von {low:g} bis {high:g}.")
    return int(value) if whole else value


def words(value, name, limit=120, needed=True):
    value = str(value or "").strip()
    if needed and not value:
        raise Problem(f"{name} fehlt.")
    if len(value) > limit:
        raise Problem(f"{name} ist zu lang.")
    return value


def items(data, raw):
    out = {}
    for item in raw or []:
        aid = str(item.get("a", ""))
        if aid not in data["articles"]:
            raise Problem("Eine Zutat gibt es nicht mehr. Bitte neu auswählen.")
        amount = number(item.get("n"), data["articles"][aid]["name"], 0.01, 100000)
        row = out.setdefault(aid, {"a": aid, "n": 0})
        row["n"] += amount
        if item.get("opt"):
            row["opt"] = True
    return list(out.values())


def fill(data, defaults):
    """Fehlende Angaben ergänzen, auch in den Unterpunkten der Einstellungen."""
    for key, value in defaults.items():
        if isinstance(value, dict) and value and isinstance(data.get(key), dict):
            fill(data[key], value)
        else:
            data.setdefault(key, copy.deepcopy(value))


class App:
    def __init__(self, store):
        self.store = store
        self.mail_lock = threading.Lock()
        self.price_lock = threading.Lock()
        self.ai_lock = threading.Lock()

    @property
    def data(self):
        return self.store.data

    # ---------- Pläne ----------

    def plan(self, week):
        try:
            day = dt.date.fromisoformat(str(week))
        except ValueError:
            raise Problem("Diese Woche ist ungültig.") from None
        if day.weekday() != 0:
            raise Problem("Eine Woche beginnt am Montag.")
        return self.data["plans"].get(day.isoformat())

    def need_plan(self, week):
        plan = self.plan(week)
        if not plan:
            raise Problem("Für diese Woche gibt es noch keinen Plan.")
        return plan

    @staticmethod
    def reserve(plan):
        return sum(e["price"] for e in plan["extras"]) if plan else 0

    def create(self, week, replace=False):
        with self.store.lock:
            old = self.plan(week)
            if old and not replace:
                return old
            data = planner.at(self.data, week)
            here = planner.eaters(data, week)["warm_people"]
            # Vergangene Tage bleiben, wie sie waren. Der Rest der Woche richtet sich nach ihnen.
            past = min(7, max(0, (dt.date.today() - dt.date.fromisoformat(week)).days)) if old else 0
            plan = {"days": planner.pick_days(data, week, self.reserve(old), old["days"][:past] if old else []), "got": old["got"] if old else {},
                    "skipped": [d for d in range(7) if not here[d]],
                    "extras": old["extras"] if old else []}
            plan.update({k: old[k] for k in ("warm", "supper_from", "suppers", "done", "missed", "settled", "used") if old and k in old})
            self.data["plans"][week] = plan
            self.store.save()
            return plan

    def view(self, week):
        plan, data = self.plan(week), planner.at(self.data, week)
        factors = planner.portions(data, week)
        base = {"week": week, "plan": plan, "presence": planner.presence(data, week),
                "own_presence": week in self.data["presence"],
                "people": {k: factors[k + "_people"] for k in ("noon", "evening", "rest")},
                "warm": planner.warm_meal(data, week),
                "factors": {k: factors[k] for k in ("full", "with_rest", "supper")}}
        if not plan:
            return base
        days, shop = plan["days"], planner.shopping(data, plan["days"], factors, plan["extras"])
        done = planner.tick_off(data, shop["main"] + shop["mid"], plan["got"])
        done += [e["key"] for e in shop["extras"] + shop["fixed"] + shop["supper"] if e["key"] in plan["got"]]
        base["plan"] = {**{k: v for k, v in plan.items() if k not in ("got", "done")}, "checked": done, "done": (plan.get("done") or {}).get("at", "")}
        paid = [b["total"] for b in data["buys"] if b["kind"] == "woche" and b["week"] == week]
        suppers = [s and {**s, "nutrition": planner.nutrition(data, {**s, "kind": "suess"}, set())} for s in factors["suppers"]]
        return {**base, "shopping": shop, "paid": round(sum(paid), 2) if paid else None, "suppers": suppers,
                "balance": planner.balance(data, days, factors), "lunches": planner.lunches(data, week),
                "boxes": planner.boxes(data, week)}

    def state(self):
        settings = copy.deepcopy(self.data["settings"])
        settings["mail"]["has_password"] = bool(self.store.password())
        settings["ai"]["has_key"] = bool(self.store.key())
        today = dt.date.today()
        return {"version": VERSION, "settings": settings, "articles": self.data["articles"], "recipes": self.data["recipes"],
                "nutrition": {k: planner.nutrition(self.data, r) for k, r in self.data["recipes"].items()},
                "portions": planner.WEIGHTS, "fixed": self.data["fixed"],
                "base": self.data["base"], "dislikes": self.data["dislikes"],
                "members": self.data["members"], "avoid": self.data["avoid"], "avoid_known": self.data["avoid_known"],
                "avoided": sorted(planner.avoided(self.data)), "markets": preise.MARKETS,
                "price_state": {**self.data["price_state"], "running": self.price_lock.locked()},
                "usable": sum(planner.usable(self.data, r) for r in self.data["recipes"].values()),
                "categories": seed.CATEGORIES, "ratings": self.data["ratings"], "eaten": self.eaten(today),
                "supper": round(planner.supper_mean(self.data, today.month) * 7 * self.home(), 2),
                "stock": self.stock_rows(today), "bulk_rows": planner.compare_bulk(self.data, today) if settings["bulk"]["on"] else [],
                "buys": sorted(reversed(self.data["buys"]), key=lambda b: b["date"], reverse=True)[:60], "months": self.months(today),
                "names": self.names(),
                "insights": {**self.data["insights"], "proposals": [
                    {**p, "nutrition": planner.nutrition(self.data, p["recipe"])} for p in self.data["insights"]["proposals"]]},
                "ai": self.ai_state(today), "ai_models": ki.MODELS,
                "today": today.isoformat(), "this_week": planner.monday_of(today).isoformat(),
                "next_week": planner.target_week(today).isoformat(),
                "auto_state": self.data["auto_state"],
                "backups": [{"name": n, "kind": BACKUP_KINDS[BACKUP_RE.fullmatch(n)[3]],
                             "at": f"{n[:10]}T{n[11:13]}:{n[13:15]}"} for n in self.store.backup_names()]}

    def names(self):
        """Gelernte Kürzel für die Oberfläche: [{shop, key, text, a}]."""
        labels = {shop_key(self.data, x): x for x in [*preise.MARKETS.values(), self.data["settings"]["bulk"]["name"]]}
        return [{"shop": shop, "label": labels.get(shop, shop.title()), "key": key, "text": x["text"], "a": x["a"]}
                for shop, known in sorted(self.data["names"].items()) for key, x in sorted(known.items())]

    def do_names_delete(self, body):
        """Ein gelerntes Kürzel vergessen."""
        shop, key = str(body.get("shop")), str(body.get("key"))
        self.data["names"].get(shop, {}).pop(key, None)
        if not self.data["names"].get(shop):
            self.data["names"].pop(shop, None)
        return self.state()

    def do_names_set(self, body):
        """Ein gelerntes Kürzel einem anderen Artikel zuordnen, a leer heißt: gehört zu keinem Artikel."""
        aid, known = str(body.get("a") or ""), self.data["names"].get(str(body.get("shop")), {}).get(str(body.get("key")))
        if not known:
            raise Problem("Dieses Kürzel gibt es nicht mehr.")
        if aid and aid not in self.data["articles"]:
            raise Problem("Diesen Artikel gibt es nicht mehr.")
        if known["a"] != aid:
            known.update(a=aid, n=0)  # die gemerkte Packung gehörte zum alten Artikel
        return self.state()

    def forget_article(self, aid, unit_only=False):
        """Gelernte Kürzel eines gelöschten Artikels streichen, bei neuer Einheit nur die Menge."""
        for shop, known in list(self.data["names"].items()):
            for key in [k for k, x in known.items() if x["a"] == aid]:
                if unit_only:
                    known[key]["n"] = 0
                else:
                    del known[key]
            if not known:
                del self.data["names"][shop]

    def home(self):
        """Portionen, wenn alle da sind, gemessen an denen, für die alle Mengen gelten."""
        return sum(planner.WEIGHTS[m["kind"]] for m in self.data["members"]) / planner.FULL_WEIGHT

    def eaten(self, today):
        """{Gericht: {"n": wie oft gegessen, "last": zuletzt am}} aus allen vergangenen Tagen."""
        out = {}
        for week, plan in sorted(self.data["plans"].items()):
            for index, rid in enumerate(plan["days"]):
                day = dt.date.fromisoformat(week) + dt.timedelta(days=index)
                if rid and day < today and index not in plan.get("missed", []):
                    row = out.setdefault(rid, {"n": 0, "last": ""})
                    row["n"], row["last"] = row["n"] + 1, day.isoformat()
        return out

    def settle(self, today):
        """Vergangene Wochen abschließen: Was sie vom Vorrat verbraucht haben, wird endgültig abgezogen."""
        this_week, changed = planner.monday_of(today).isoformat(), False
        for week, plan in sorted(self.data["plans"].items()):
            if week >= this_week or plan.get("settled"):
                continue
            data, changed = planner.at(self.data, week), True
            used = planner.shopping(data, plan["days"], planner.portions(data, week))["used"] if self.data["stock"] else {}
            for aid, n in used.items():
                for lot in self.data["stock"]:
                    if lot["a"] == aid and lot["from"] <= week:
                        take = min(lot["n"], n)
                        lot["n"], n = lot["n"] - take, n - take
            self.data["stock"] = [lot for lot in self.data["stock"] if lot["n"] > 1e-6]
            plan["settled"], plan["used"] = True, used
        return changed

    def refill(self, only=None):
        """Nach geänderter Anwesenheit: Tage ohne Esser leeren, wieder besetzte Tage füllen."""
        today = dt.date.today()
        for week, plan in sorted(self.data["plans"].items()):
            if plan.get("done") and week != only:
                continue
            data = planner.at(self.data, week)
            here = planner.eaters(data, week)["warm_people"]
            for index, people in enumerate(here):
                if dt.date.fromisoformat(week) + dt.timedelta(days=index) < today:
                    continue
                skipped = plan.setdefault("skipped", [])
                if not people and plan["days"][index]:
                    plan["days"][index] = ""
                    skipped.append(index)
                elif people and index in skipped:
                    if not plan["days"][index]:
                        plan["days"][index] = planner.swap_day(
                            data, week, plan["days"], index, self.reserve(plan))
                    skipped.remove(index)

    def adapt(self):
        """Kommende Tage umplanen, an denen etwas steht, das nicht mehr schmeckt."""
        today, changed, kept = dt.date.today(), [], False
        for week, plan in sorted(self.data["plans"].items()):
            monday = dt.date.fromisoformat(week)
            for index, rid in enumerate(plan["days"]):
                recipe = self.data["recipes"].get(rid)
                if not recipe or monday + dt.timedelta(days=index) < today or planner.usable(self.data, recipe):
                    continue
                if plan["got"] or plan.get("done"):  # es wurde schon eingekauft
                    kept = True
                    continue
                new = planner.swap_day(self.data, week, plan["days"], index, self.reserve(plan))
                plan["days"][index] = "" if new == rid else new
                changed.append(planner.DAYS[index])
        return {"changed": changed, "kept": kept}

    def mail_plan(self, week):
        with self.store.lock:
            self.need_plan(week)
            subject, text, page = mailer.plan_mail(self.data, week)
            mail, password = copy.deepcopy(self.data["settings"]["mail"]), self.store.password()
        with self.mail_lock:
            mailer.send(mail, password, subject, text, page)

    # ---------- Automatik ----------

    def tick(self, now):
        """Läuft alle 30 Sekunden und holt einen verpassten Termin bis zu 24 Stunden nach."""
        with self.store.lock:
            auto, state = self.data["settings"]["auto"], self.data["auto_state"]
            if not auto["on"]:
                return
            hour, minute = map(int, auto["time"].split(":"))
            day = now.date() - dt.timedelta(days=(now.weekday() - auto["weekday"]) % 7)
            due = dt.datetime.combine(day, dt.time(hour, minute))
            if now < due:
                due -= dt.timedelta(days=7)
            stamp = due.date().isoformat()
            if now - due > dt.timedelta(hours=CATCH_UP_HOURS) or state.get("done") == stamp:
                return
            retry = state.get("retry_at")
            if state.get("pending") == stamp and retry and now < dt.datetime.fromisoformat(retry):
                return
            week = planner.target_week(due.date()).isoformat()
            self.create(week)
            mail_on = self.data["settings"]["mail"]["on"]
        error = ""
        if mail_on:
            try:
                self.mail_plan(week)
            except Exception as e:  # jeder Fehler soll sichtbar werden und neu versucht werden
                error = str(e) or type(e).__name__
                print(f"Mailversand fehlgeschlagen: {error}", flush=True)
        with self.store.lock:
            state = {"last": now.isoformat(timespec="minutes"), "week": week, "error": error,
                     "mailed": mail_on and not error, "pending": stamp}
            if error:
                state["retry_at"] = (now + dt.timedelta(minutes=RETRY_MINUTES)).isoformat()
            else:
                state["done"] = stamp
            self.data["auto_state"] = state
            self.store.save()

    # ---------- Sicherung ----------

    def backup_tick(self, now):
        """Einmal am Tag sichern."""
        with self.store.lock:
            today = f"{now:%Y-%m-%d}"
            if not any(n.startswith(today) and n.endswith("_tag.json") for n in self.store.backup_names()):
                self.store.backup("tag", now)

    def restore(self, raw):
        """Einen gesicherten Stand übernehmen. Passt etwas daran nicht, bleibt alles, wie es ist."""
        try:
            new = json.loads(raw)
        except ValueError:
            new = None
        if not isinstance(new, dict) or not {"settings", "articles", "recipes", "base", "members", "plans"} <= set(new):
            raise Problem("Das ist keine Sicherung vom Wochenplan.")
        if not isinstance(new.get("version", 1), int) or new.get("version", 1) > DATA_VERSION:
            raise Problem("Die Sicherung stammt aus einer neueren Version der App. Bitte aktualisiere zuerst die App.")
        store, old = self.store, self.store.data
        store.backup("vorher")
        try:
            store.data = new
            store._upgrade()
            fill(new, {"dislikes": [], "fixed": seed.fixed(), "standard": everyone_home(), "presence": {}, "avoid": [],
                       "avoid_known": False, "price_state": {}, "names": {}, **new_in_7(), "settings": default_settings()})
            # Das gespeicherte Passwort gehört zum jetzigen Mailkonto, deshalb bleibt es dabei.
            if store.password():
                new["settings"]["mail"] = copy.deepcopy(old["settings"]["mail"])
            else:
                new["settings"]["mail"]["on"] = False
            # Verbrauchtes KI-Guthaben kommt durch eine alte Sicherung nicht zurück.
            if old["ai"]["calls"] or old["ai"]["topups"]:
                new["ai"] = copy.deepcopy(old["ai"])
            if new["settings"]["ai"]["model"] not in ki.MODELS:
                new["settings"]["ai"] = default_settings()["ai"]
            new["auto_state"] = old["auto_state"]  # sonst ginge die Mail dieser Woche noch einmal raus
            self.settle(dt.date.today())
            self.refill()
            for article in new["articles"].values():
                preise.apply(article, new["settings"]["markets"], dt.date.today())
            json.dumps(self.state())
            for recipe in new["recipes"].values():
                seed.fingerprint(recipe), recipe["active"]  # KeyError, wenn etwas fehlt
            soon = planner.target_week(dt.date.today()).isoformat()
            planner.pick_days(new, soon)
            planner.boxes(new, soon)
            hour, minute = map(int, new["settings"]["auto"]["time"].split(":"))
            dt.time(hour, minute)
            if new["settings"]["auto"]["weekday"] not in range(7):
                raise ValueError("Wochentag")
            for lot in new["stock"]:
                dt.date.fromisoformat(lot["from"]), lot["a"], lot["n"] + 0
            for buy in new["buys"]:
                sum((buy.get("short") or {}).values())
            for state_key in ("tried", "last"):
                if new["price_state"].get(state_key):
                    dt.datetime.fromisoformat(new["price_state"][state_key])
            for shop in new["names"].values():
                for name in shop.values():
                    name["a"] + name["text"] + name["date"], name["n"] + 0
            for week in new["plans"]:
                json.dumps(self.view(week))
                mailer.plan_mail(new, week)
        except Exception as e:
            store.data = old
            print(f"Sicherung nicht übernommen: {type(e).__name__}: {e}", flush=True)
            raise Problem("Diese Sicherung ist unvollständig oder beschädigt. Es wurde nichts geändert.") from e

    def do_backup_create(self, _body):
        self.store.backup("hand")
        return self.state()

    def do_backup_restore(self, body):
        """Eine Sicherung vom Server (name) oder eine hochgeladene Datei (data) zurückholen."""
        self.restore(body["data"] if isinstance(body.get("data"), str) else self.store.read_backup(str(body.get("name"))))
        return self.state()

    # ---------- Preise ----------

    def reprice(self):
        """Artikelpreise neu mitteln. Nur mit Datensperre aufrufen."""
        today, markets = dt.date.today(), self.data["settings"]["markets"]
        for article in self.data["articles"].values():
            preise.apply(article, markets, today)

    def check_prices(self, get=preise.fetch):
        """Preise abrufen und übernehmen. False, wenn schon eine Prüfung läuft."""
        if not self.price_lock.acquire(blocking=False):
            return False
        try:
            today = dt.date.today()
            with self.store.lock:
                articles = copy.deepcopy(self.data["articles"])
            found, errors = preise.collect(articles, today, get)
            with self.store.lock:
                before = {aid: a["price"] for aid, a in self.data["articles"].items()}
                for market, quotes in found.items():
                    for aid, quote in quotes.items():
                        article = self.data["articles"].get(aid)
                        # Wurde der Artikel während der Abfrage umgestellt, passt die Menge nicht mehr dazu.
                        if article and article["unit"] == articles[aid]["unit"]:
                            preise.merge(article, market, quote, today)
                self.reprice()
                now = dt.datetime.now().isoformat(timespec="minutes")
                state = {**self.data["price_state"], "tried": now, "errors": errors}
                if found:
                    state["last"] = now
                    state["changes"] = [
                        {"a": aid, "old": old, "new": self.data["articles"][aid]["price"]}
                        for aid, old in before.items() if abs(self.data["articles"][aid]["price"] - old) >= 0.01]
                self.data["price_state"] = state
                self.store.save()
        finally:
            self.price_lock.release()
        return True

    def price_tick(self, now):
        """Einmal pro Woche die Preise prüfen, nach einem Fehlschlag alle paar Stunden neu."""
        with self.store.lock:
            state = self.data["price_state"]
            if not self.data["settings"]["price_auto"]:
                return
            tried, last = (dt.datetime.fromisoformat(state[k]) if state.get(k) else None for k in ("tried", "last"))
            if tried and now - tried < dt.timedelta(hours=CHECK_RETRY_HOURS):
                return
            # Lehnt eine Quelle die Abfrage ab, fragt die App erst zum nächsten Wochentermin wieder.
            open_errors = [e for e in state.get("errors") or [] if preise.REFUSED not in e]
            if last and not open_errors and now - last < dt.timedelta(days=CHECK_DAYS):
                return
            # Fehlt nur eine Quelle, reicht ein Versuch am Tag.
            if last and open_errors and now - last < dt.timedelta(days=1):
                return
        self.check_prices()

    # ---------- Aktionen der Oberfläche ----------

    def act(self, name, body):
        handler = getattr(self, "do_" + name.replace("/", "_"), None)
        if not handler:
            raise Problem("Diese Aktion gibt es nicht.")
        if name in ("mail/test", "mail/plan", "ai/key", "ai/receipt", "ai/report"):  # Netzwerk, daher ohne Datensperre
            return handler(body)
        with self.store.lock:
            result = handler(body)
            self.store.save()
            return result

    def do_plan_create(self, body):
        week = str(body.get("week"))
        self.create(week, bool(body.get("replace")))
        return self.view(week)

    def do_plan_day(self, body):
        week = str(body.get("week"))
        plan, index = self.need_plan(week), number(body.get("day"), "Tag", 0, 6, True)
        rid = body.get("recipe")
        if rid is None:
            rid = planner.swap_day(planner.at(self.data, week), week, plan["days"], index, self.reserve(plan))
        elif rid and rid not in self.data["recipes"]:
            raise Problem("Dieses Rezept gibt es nicht mehr.")
        plan["days"][index] = rid
        plan["missed"] = [d for d in plan.get("missed", []) if d != index]
        return self.view(week)

    def do_plan_move(self, body):
        week = str(body.get("week"))
        plan = self.need_plan(week)
        days = plan["days"]
        a, b = (number(body.get(k), "Tag", 0, 6, True) for k in ("day", "to"))
        days[a], days[b] = days[b], days[a]
        plan["missed"] = [d for d in plan.get("missed", []) if d not in (a, b)]
        return self.view(week)

    def do_plan_done(self, body):
        """Einkauf erledigt: Preise, Grundeinkauf und Regeln dieser Woche festhalten. on: False nimmt das zurück."""
        week = str(body.get("week"))
        plan = self.need_plan(week)
        if body.get("on") and not plan.get("done"):
            stock = planner.available(self.data, week)
            plan["done"] = {**planner.snapshot(self.data, dt.datetime.now().isoformat(timespec="minutes")), "stock": stock}
        elif not body.get("on") and plan.get("done"):
            then = plan.pop("done")["settings"]["warm"]
            if then != self.data["settings"]["warm"]:
                self.switch_warm(week, plan, then, self.data["settings"]["warm"])
            self.refill()  # Holt nach, was sich inzwischen geändert hat.
            self.adapt()
        return self.view(week)

    @staticmethod
    def switch_warm(week, plan, old, new):
        """Die warme Mahlzeit einer Woche umstellen: Vergangenes bleibt, in der laufenden gilt es ab heute."""
        today = dt.date.today()
        this_week = planner.monday_of(today).isoformat()
        if week < this_week:
            plan.setdefault("warm", old)
        elif week == this_week:
            plan["supper_from"] = today.weekday()
        if new == "evening" and week >= this_week:
            plan.pop("suppers", None)

    def do_plan_missed(self, body):
        """Das Gericht gab es an diesem Tag gar nicht, es zählt nicht als gegessen."""
        week = str(body.get("week"))
        plan, index = self.need_plan(week), number(body.get("day"), "Tag", 0, 6, True)
        missed = set(plan.get("missed", [])) - {index}
        plan["missed"] = sorted(missed | {index} if body.get("on") else missed)
        return self.state()

    def do_plan_check(self, body):
        week = str(body.get("week"))
        plan, key = self.need_plan(week), words(body.get("key"), "Artikel")
        if not body.get("on"):
            plan["got"].pop(key, None)
            return self.view(week)
        amount = body.get("amount")
        if amount is None:  # Extra ohne Menge oder noch die alte Oberfläche auf dem Handy
            data = planner.at(self.data, week)
            shop = planner.shopping(data, plan["days"], planner.portions(data, week))
            amount = next((r["amount"] for r in shop["main"] + shop["mid"] if r["key"] == key), 0)
        # Die größere Menge zählt, falls ein Handy ein Häkchen aus einer älteren Liste nachreicht.
        plan["got"][key] = max(plan["got"].get(key, 0), number(amount, "Menge", 0, 1e7))
        return self.view(week)

    def do_plan_extra(self, body):
        week = str(body.get("week"))
        plan = self.need_plan(week)
        if body.get("remove"):
            plan["extras"] = [e for e in plan["extras"] if e["id"] != body["remove"]]
        else:
            # Die Kennung kommt vom Handy, damit offline Notiertes nicht doppelt ankommt.
            eid = str(body.get("id") or uuid.uuid4().hex[:12])
            if not re.fullmatch(r"[a-z0-9]{4,20}", eid):
                raise Problem("Ungültige Anfrage.")
            if any(e["id"] == eid for e in plan["extras"]):
                return self.view(week)
            plan["extras"].append({"id": eid, "name": words(body.get("name"), "Der Artikel"),
                                   "price": number(body.get("price") or 0, "Preis", 0, 1000)})
        return self.view(week)

    def do_prices_check(self, _body):
        if not self.price_lock.locked():
            threading.Thread(target=self.check_prices, daemon=True).start()
        return {}

    def do_prices_settings(self, body):
        markets = [m for m in preise.MARKETS if m in (body.get("markets") or [])]
        if not markets:
            raise Problem("Bitte mindestens einen Markt auswählen.")
        self.data["settings"].update(markets=markets, price_auto=bool(body.get("price_auto")))
        self.reprice()
        return self.state()

    def do_prices_article(self, body):
        """Im Laden abgelesene Preise eines Artikels: {Markt: {price, pack}}, leer heißt löschen."""
        article = self.data["articles"].get(str(body.get("id") or ""))
        if not article:
            raise Problem("Diesen Artikel gibt es nicht mehr.")
        quotes = dict(article["quotes"])
        for market, label in preise.MARKETS.items():
            raw, old = (body.get("quotes") or {}).get(market), quotes.get(market)
            if raw is None:
                continue
            if not str(raw.get("price") or "").strip():
                quotes.pop(market, None)
                continue
            price = number(raw["price"], f"Preis bei {label}", 0.01, 1000)
            pack = number(raw.get("pack") or article["pack"], f"Packung bei {label}", 0.01, 100000)
            if not old or (old["price"], old["pack"]) != (price, pack):
                quotes[market] = {"price": price, "pack": pack, "name": "", "source": "hand",
                                  "date": dt.date.today().isoformat()}
        if quotes != article["quotes"]:
            article["quotes"], article["auto"] = quotes, True
        self.reprice()
        return self.state()

    def do_mail_plan(self, body):
        self.mail_plan(str(body.get("week")))
        return {}

    def do_mail_test(self, _body):
        with self.store.lock:
            mail, password = copy.deepcopy(self.data["settings"]["mail"]), self.store.password()
        with self.mail_lock:
            mailer.send(mail, password, "Test vom Wochenplan",
                        "Der Mailversand klappt. Ab jetzt kommt dein Wochenplan automatisch.\n")
        return {}

    def do_settings(self, body):
        old, new = self.data["settings"], default_settings()
        new["budget"] = number(body.get("budget"), "Budget", 1, 5000)
        new["max_meat"] = number(body.get("max_meat"), "Fleischgerichte", 0, 7, True)
        new["fish"] = number(body.get("fish"), "Fischgerichte", 0, 7, True)
        # Diese haben eigene Dialoge. Ein Handy mit alter Oberfläche schickt sie nicht mit.
        new.update({k: old[k] for k in ("plant_share", "markets", "price_auto", "warm", "supper_own", "bulk", "ai")})
        auto, mail = body.get("auto") or {}, body.get("mail") or {}
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(auto.get("time"))):
            raise Problem("Bitte eine gültige Uhrzeit eintragen.")
        new["auto"] = {"on": bool(auto.get("on")), "time": auto["time"],
                       "weekday": number(auto.get("weekday"), "Wochentag", 0, 6, True)}
        to = [a for a in re.split(r"[\s,;]+", str(mail.get("to") or "")) if a]
        user = str(mail.get("user") or "").strip()
        for address in to + ([user] if user else []):
            if not MAIL_RE.match(address):
                raise Problem(f"Das ist keine gültige Mailadresse: {address}")
        url = words(mail.get("url"), "Adresse der App", 200, False)
        if url and not re.match(r"https?://", url):
            raise Problem("Die Adresse der App muss mit http:// oder https:// beginnen.")
        new["mail"] = {"on": bool(mail.get("on")), "user": user, "to": to, "url": url,
                       "host": words(mail.get("host"), "Mailserver"),
                       "port": number(mail.get("port"), "Port", 1, 65535, True)}
        password = str(mail.get("password") or "").strip()
        # Ein gespeichertes Passwort geht nie an einen anderen Server als den, für den es galt.
        moved = any(old["mail"][k] != new["mail"][k] for k in ("host", "port", "user"))
        if not password and moved and self.store.password():
            self.store.set_password("")
        elif password:
            self.store.set_password(password)
        if new["mail"]["on"] and not (user and to and self.store.password()):
            new["mail"]["on"] = False
            self.data["settings"] = new
            self.store.save()
            raise Problem("Gespeichert, aber der Mailversand bleibt aus: Es fehlen noch iCloud-Adresse, "
                          "Empfänger oder app-spezifisches Passwort.")
        self.data["settings"] = new
        return self.state()

    def do_warm(self, body):
        """Wann es das warme Gericht gibt. Die geplanten Gerichte bleiben, Mengen und zweite Mahlzeit ändern sich."""
        if body.get("warm") not in planner.MEALS:
            raise Problem("Bitte mittags oder abends auswählen.")
        old = self.data["settings"]["warm"]
        if body["warm"] != old:
            for week, plan in self.data["plans"].items():
                if not plan.get("done"):  # sonst rechnet die Woche weiter mit dem, was beim Einkauf galt
                    self.switch_warm(week, plan, old, body["warm"])
        self.data["settings"]["warm"] = body["warm"]
        self.refill()
        return self.state()

    def do_presence(self, body):
        """Anwesenheit einer Woche oder der Standardwoche speichern, reset: zurück zum Standard."""
        week = str(body.get("week"))
        self.plan(week)
        if body.get("reset"):
            self.data["presence"].pop(week, None)
        else:
            raw, ids = body.get("presence") or {}, {m["id"] for m in self.data["members"]}
            table = everyone_home()
            for meal in ("noon", "evening"):
                away, guests = raw.get(meal), raw.get(meal + "_guests")
                if not (isinstance(away, list) and isinstance(guests, list) and len(away) == len(guests) == 7):
                    raise Problem("Ungültige Anfrage.")
                table[meal] = [sorted(ids & set(map(str, day))) for day in away]
                table[meal + "_guests"] = [number(g, "Gäste", 0, 20, True) for g in guests]
            if body.get("standard"):
                self.data["standard"] = table
                self.data["presence"].pop(week, None)
            else:
                self.data["presence"][week] = table
        self.refill(None if body.get("standard") else week)
        return self.view(week)

    def do_members(self, body):
        members, known_avoid = [], {m["id"]: m.get("avoid", "") for m in self.data["members"]}
        for raw in (body.get("members") or [])[:12]:
            if raw.get("kind") not in planner.WEIGHTS:
                raise Problem("Bitte für jede Person eine Portionsgröße wählen.")
            known = str(raw.get("id") or "")
            pid = known if re.fullmatch(r"p[a-z0-9]{1,12}", known) else "p" + uuid.uuid4().hex[:8]
            avoid = raw.get("avoid", known_avoid.get(pid, ""))
            if avoid and avoid not in AVOID:
                raise Problem("Bitte eine Unverträglichkeit aus der Liste wählen.")
            members.append({"id": pid, "name": words(raw.get("name"), "Der Name", 30), "kind": raw["kind"],
                            "avoid": avoid})
        if not members:
            raise Problem("Mindestens eine Person muss im Haushalt sein.")
        if "avoid" in body:
            self.data["avoid_known"] = True
            self.data["avoid"] = [a for a in AVOID if a in (body["avoid"] or [])]
        if "plant_share" in body:
            self.data["settings"]["plant_share"] = number(body["plant_share"], "Pflanzlicher Anteil", 0, 100, True)
        self.data["members"] = members
        self.refill()
        result = self.adapt()
        return {**self.state(), **result}

    def do_dislikes(self, body):
        wanted = body.get("articles") or []
        if any(a not in self.data["articles"] for a in wanted):
            raise Problem("Einen Artikel gibt es nicht mehr. Bitte lade die Seite neu.")
        self.data["dislikes"] = sorted(set(wanted))
        result = self.adapt()
        return {**self.state(), **result}

    def do_recipe_taste(self, body):
        recipe = self.data["recipes"].get(str(body.get("id")))
        if not recipe:
            raise Problem("Dieses Rezept gibt es nicht mehr.")
        return self.rate(recipe, "" if body.get("active") else "schlecht")

    def rate(self, recipe, value):
        """Gemeinsame Bewertung. Was nicht schmeckt, wird nicht mehr geplant und an kommenden Tagen ersetzt."""
        old = (self.data["ratings"].get(recipe["id"]) or {}).get("v")
        if value:
            self.data["ratings"][recipe["id"]] = {"v": value, "date": dt.date.today().isoformat()}
        elif old:
            del self.data["ratings"][recipe["id"]]
        recipe["active"] = value != "schlecht"
        result = self.adapt()
        return {**self.state(), **result}

    def do_rate(self, body):
        recipe = self.data["recipes"].get(str(body.get("id")))
        if not recipe:
            raise Problem("Dieses Rezept gibt es nicht mehr.")
        if body.get("value") not in ("", *RATINGS):
            raise Problem("Diese Bewertung gibt es nicht.")
        return self.rate(recipe, body["value"])

    def do_recipe(self, body):
        rid = str(body.get("id") or "")
        if rid and rid not in self.data["recipes"]:
            raise Problem("Dieses Rezept gibt es nicht mehr.")
        if body.get("kind") not in KINDS:
            raise Problem("Bitte wähle eine Art aus.")
        rid = rid or "r" + uuid.uuid4().hex[:8]
        self.data["recipes"][rid] = {
            "id": rid, "name": words(body.get("name"), "Der Name"), "kind": body["kind"],
            "side": words(body.get("side"), "Die Beilage", 40, False),
            "minutes": number(body.get("minutes"), "Minuten", 1, 600, True),
            "months": sorted({number(m, "Monat", 1, 12, True) for m in body.get("months") or []}),
            "items": items(self.data, body.get("items")),
            "steps": words(body.get("steps"), "Die Zubereitung", 4000, False),
            "hint": words(body.get("hint"), "Der Hinweis", 500, False), "active": bool(body.get("active"))}
        return self.state()

    def do_recipe_delete(self, body):
        rid, now = str(body.get("id")), planner.monday_of(dt.date.today()).isoformat()
        if any(rid in p["days"] for w, p in self.data["plans"].items() if w >= now):
            raise Problem("Das Rezept steht im aktuellen Plan. Tausche es dort zuerst aus.")
        self.data["recipes"].pop(rid, None)
        self.data["ratings"].pop(rid, None)
        return self.state()

    @staticmethod
    def nutri(raw, unit):
        """Gramm je Einheit und fünf Werte je 100 g, alles leer heißt: unbekannt."""
        names = ("Gewicht", "Kalorien", "Eiweiß", "Kohlenhydrate", "Fett", "Ballaststoffe")
        limits = (100000 if unit == "Stk" else 2, 1000, 100, 100, 100, 100)
        raw = [str(x if x is not None else "").strip() for x in raw or []]
        if not any(raw[1:]):
            return None
        if len(raw) != 6 or not all(raw):
            raise Problem("Nährwerte: Bitte alle Felder ausfüllen oder alle leer lassen.")
        return [number(x, name, 0, limit) for x, name, limit in zip(raw, names, limits)]

    def do_fixed(self, body):
        rows = []
        for raw in (body.get("fixed") or [])[:30]:
            known = str(raw.get("id") or "")
            rows.append({"id": known if re.fullmatch(r"f[a-z0-9]{1,12}", known) else "f" + uuid.uuid4().hex[:8],
                         "name": words(raw.get("name"), "Der Name"), "on": bool(raw.get("on")),
                         "price": number(raw.get("price"), "Betrag", 0, 1000)})
        self.data["fixed"] = rows
        return self.state()

    def do_article(self, body):
        aid = str(body.get("id") or "")
        old = self.data["articles"].get(aid)
        if aid and not old:
            raise Problem("Diesen Artikel gibt es nicht mehr.")
        if body.get("unit") not in ("g", "ml", "Stk") or body.get("cat") not in seed.CATEGORIES:
            raise Problem("Bitte Einheit und Abteilung auswählen.")
        old = old or {"auto": False, "quotes": {}, "guide": 0, "milk": "pruefen", "swap": None, "swap_lf": None}
        milk, swap = body.get("milk", old["milk"]), old["swap"]
        if milk not in MILK:
            raise Problem("Bitte bei Milch eine Angabe aus der Liste wählen.")
        if "swap" in body:
            target = str(body["swap"] or "")
            if target and (target not in self.data["articles"] or target == aid):
                raise Problem("Bitte einen anderen Artikel als Ersatz wählen.")
            if target and self.data["articles"][target]["milk"] in ("kuh", "laktosefrei"):
                raise Problem("Der Ersatz enthält selbst Kuhmilch. Bitte einen anderen Artikel wählen.")
            if not target:
                swap = None
            elif not swap or swap["a"] != target:
                swap = {"a": target, "ratio": self.ratio(body["unit"], self.data["articles"][target])}
        kept, swap_lf = old.get("unit") == body["unit"], old["swap_lf"]
        same = old["quotes"] if kept else {}
        pack, price = number(body.get("pack"), "Packungsgröße", 0.01, 100000), number(body.get("price"), "Preis", 0, 1000)
        if not kept:  # Die Mengen des Ersatzes gelten je Einheit
            swap, swap_lf = (s and s["a"] in self.data["articles"] and
                             {"a": s["a"], "ratio": self.ratio(body["unit"], self.data["articles"][s["a"]])} or None
                             for s in (swap, swap_lf))
        aid = aid or "a" + uuid.uuid4().hex[:8]
        self.data["articles"][aid] = {
            "auto": bool(body.get("auto", False)), "quotes": same,
            "guide": kept and old["guide"] or price / pack, "milk": milk, "swap": swap, "swap_lf": swap_lf,
            "id": aid, "name": words(body.get("name"), "Der Name"), "unit": body["unit"],
            "pack": pack, "price": price,
            "cat": body["cat"], "stock": bool(body.get("stock")), "staple": bool(body.get("staple")),
            "nutri": self.nutri(body.get("nutri"), body["unit"]), **({"bulk": old["bulk"]} if kept and old.get("bulk") else {})}
        if not kept:
            self.data["stock"] = [lot for lot in self.data["stock"] if lot["a"] != aid]
            self.forget_article(aid, unit_only=True)
        if not kept:
            for other in self.data["articles"].values():
                for key in ("swap", "swap_lf"):
                    if other[key] and other[key]["a"] == aid:
                        other[key] = {"a": aid, "ratio": self.ratio(other["unit"], self.data["articles"][aid])}
        self.reprice()
        result = self.adapt()
        return {**self.state(), "saved": aid, **result}

    @staticmethod
    def ratio(unit, target):
        """Wie viel Ersatz für eine Einheit: gleiche Einheit 1 zu 1, sonst eine Packung je Stück."""
        weights = ("g", "ml")
        if unit == target["unit"] or unit in weights and target["unit"] in weights:
            return 1
        return target["pack"] if unit == "Stk" else 1 / 200  # Stück je Gramm: eine Packung hat etwa 200 g

    def do_article_delete(self, body):
        aid = str(body.get("id"))
        users = [r["name"] for r in self.data["recipes"].values() if any(i["a"] == aid for i in r["items"])]
        users += [a["name"] for a in self.data["articles"].values() 
                  if any(a[k] and a[k]["a"] == aid for k in ("swap", "swap_lf"))]
        if users:
            raise Problem("Der Artikel wird noch gebraucht für: " + ", ".join(users[:3]))
        for part in self.data["base"].values():
            part[:] = [i for i in part if i["a"] != aid]
        self.data["articles"].pop(aid, None)
        self.forget_article(aid)
        self.data["dislikes"] = [a for a in self.data["dislikes"] if a != aid]
        self.data["stock"] = [lot for lot in self.data["stock"] if lot["a"] != aid]
        return self.state()

    def do_base(self, body):
        self.data["base"] = {part: items(self.data, body.get(part)) for part in ("main", "mid")}
        return self.state()

    def do_supper(self, body):
        """Betrag für die Brotzeit: leer heißt Mittelwert aus den Marktpreisen."""
        own = str(body.get("own") if body.get("own") is not None else "").strip()
        self.data["settings"]["supper_own"] = number(own, "Betrag", 0, 1000) if own else None
        return self.state()

    # ---------- Einkäufe, Großmarkt und Vorrat ----------

    def months(self, today):
        """Ausgaben nach Geschäft für diesen und die beiden Monate davor, mit dem Budget des Monats."""
        out, first = [], today.replace(day=1)
        for _ in range(3):
            after = (first + dt.timedelta(days=32)).replace(day=1)
            shops = {}
            for buy in self.data["buys"]:
                if first.isoformat() <= buy["date"] < after.isoformat():
                    shops[buy["shop"]] = round(shops.get(buy["shop"], 0) + buy["total"], 2)
            out.append({"month": first.isoformat()[:7], "shops": shops, "total": round(sum(shops.values()), 2),
                        "budget": round(self.data["settings"]["budget"] * (after - first).days / 7, 2)})
            first = (first - dt.timedelta(days=1)).replace(day=1)
        return out

    def stock_rows(self, today):
        """Vorrat je Artikel mit der Zahl der Wochen, die er noch reicht."""
        total = {}
        for lot in self.data["stock"]:
            total[lot["a"]] = total.get(lot["a"], 0) + lot["n"]
        need = planner.monthly_need(self.data, today) if total else {}
        return [{"a": aid, "n": round(n, 2), "weeks": round(n / need[aid] * planner.BULK_MONTH, 1) if need.get(aid) else None}
                for aid, n in total.items() if aid in self.data["articles"]]

    def start_week(self, today):
        """Ab welcher Woche neuer Vorrat zählt: ab der ersten, für die noch nicht eingekauft ist."""
        this = planner.monday_of(today).isoformat()
        plan = self.data["plans"].get(this) or {}
        bought = plan.get("got") or plan.get("done") or today.weekday() >= 4
        done = max((w for w, p in self.data["plans"].items() if p.get("done")), default="")
        last = max(done, this if bought else "")
        return (dt.date.fromisoformat(last) + dt.timedelta(days=7)).isoformat() if last >= this else this

    @staticmethod
    def a_date(value, name):
        try:
            return dt.date.fromisoformat(str(value))
        except ValueError:
            raise Problem(f"{name}: Bitte ein gültiges Datum eintragen.") from None

    def do_buy(self, body):
        """Einen Einkauf merken. kind "woche": für eine Woche, "vorrat": Großeinkauf für mehrere Wochen.
        edit: einen gespeicherten Einkauf durch diese Angaben ersetzen."""
        bid, today = str(body.get("id") or ""), dt.date.today()
        if not re.fullmatch(r"[a-z0-9]{4,20}", bid):
            raise Problem("Ungültige Anfrage.")
        old = next((b for b in self.data["buys"] if b["id"] == bid), None)
        if body.get("edit") and not old:
            raise Problem("Diesen Einkauf gibt es nicht mehr.")
        if old and not body.get("edit"):  # doppelt abgeschickt
            return self.state()
        if body.get("kind") not in ("woche", "vorrat"):
            raise Problem("Bitte auswählen, wofür der Einkauf ist.")
        day = self.a_date(body.get("date"), "Datum")
        if not today - dt.timedelta(days=366) <= day <= today + dt.timedelta(days=1) and not (old and old["date"] == day.isoformat()):
            raise Problem("Das Datum liegt zu weit weg.")
        rows, fresh, declined = [], {}, set()
        for raw in (body.get("items") or [])[:200]:
            aid = str(raw.get("a") or "")
            if not aid and isinstance(raw.get("new"), dict):
                aid = self.new_article(raw, fresh)
            if aid and aid not in self.data["articles"] and aid not in fresh:
                raise Problem("Einen Artikel gibt es nicht mehr. Bitte neu auswählen.")
            name = words(raw.get("name"), "Der Artikel", needed=False) or ((fresh.get(aid) or self.data["articles"][aid])["name"] if aid else "")
            if not name:
                continue
            if raw.get("skip") and not aid:
                declined.add(name_key(name))
            count, n = number(raw.get("count") or 1, f"Packungen für {name}", 0.01, 1000), raw.get("n") or 0
            if not raw.get("a") and aid and not n:  # neuer Artikel: Die Packung steht bei ihm
                n = round(count * (fresh.get(aid) or self.data["articles"][aid])["pack"], 3)
            rows.append({"a": aid, "name": name, "price": number(raw.get("price") or 0, f"Preis für {name}", -1000, 5000),
                         "count": count, "n": number(n, f"Menge für {name}", 0, 1e6) if aid else 0})
        buy = {"id": bid, "date": day.isoformat(), "shop": words(body.get("shop"), "Das Geschäft", 40), "kind": body["kind"],
               "total": number(body.get("total"), "Gesamtbetrag", 0, 10000), "items": rows, "prices": bool(body.get("prices"))}
        if buy["kind"] == "vorrat":
            if not any(r["a"] and r["n"] > 0 for r in rows):
                raise Problem("Für den Monatsvorrat fehlt mindestens ein Artikel mit Menge, damit die App ihn später abziehen kann.")
            buy["weeks"] = number(body.get("weeks") or 4, "Wochen", 1, 26, True)
            buy["from"] = old["from"] if old and old["kind"] == "vorrat" else self.start_week(today)
        else:
            self.plan(body.get("week"))
            buy["week"] = str(body["week"])
        self.data["articles"].update(fresh)
        self.restock(old, buy)
        learn_names(self.data, buy, declined, old)
        if old:
            self.data["buys"] = [buy if b is old else b for b in self.data["buys"]]
        else:
            self.data["buys"] = [*self.data["buys"], buy][-MAX_BUYS:]
        if old and old.get("prices", True):
            self.learn_prices(old, forget=True)
        if buy["prices"]:
            self.learn_prices(buy, late=bool(old))
        # Die App fragt nach einem neuen Wocheneinkauf, ob er damit erledigt ist.
        plan = self.data["plans"].get(buy.get("week"))
        ask = not old and plan and not plan.get("done") and buy["week"] >= planner.monday_of(today).isoformat()
        return {**self.state(), "ask_done": buy["week"] if ask else ""}

    def new_article(self, raw, fresh):
        """Einen Artikel vom Bon neu anlegen, sobald der Einkauf gespeichert wird. Gleiche Namen gibt es nur einmal."""
        new = raw["new"]
        name, unit, cat = words(new.get("name"), "Der Name des neuen Artikels", 60), new.get("unit"), new.get("cat")
        if unit not in ("g", "ml", "Stk") or cat not in seed.CATEGORIES:
            raise Problem(f"Bitte Einheit und Abteilung für {name} auswählen.")
        same = next((a for a in [*self.data["articles"].values(), *fresh.values()] if a["name"].lower() == name.lower()), None)
        if same:
            return same["id"]
        pack = number(new.get("pack"), f"Packung für {name}", 0.01, 100000)
        count = number(raw.get("count") or 1, f"Packungen für {name}", 0.01, 1000)
        price = max(0, number(raw.get("price") or 0, f"Preis für {name}", -1000, 5000)) / count
        amount = number(raw.get("n") or 0, f"Menge für {name}", 0, 1e6) / count or pack
        aid = "a" + uuid.uuid4().hex[:8]
        fresh[aid] = {"id": aid, "name": name, "unit": unit, "pack": pack, "price": round(price / amount * pack, 2), "cat": cat,
                      "stock": False, "staple": False, "nutri": None, "auto": True, "quotes": {}, "guide": price / amount,
                      "milk": "" if cat == seed.CATEGORIES[0] else "pruefen", "swap": None, "swap_lf": None}
        return aid

    def restock(self, old, new):
        """Den Vorrat an einen neuen oder geänderten Einkauf anpassen. Schon Verbrauchtes bleibt abgezogen.

        short merkt sich, was laut Einkauf fehlt, weil schon mehr verbraucht ist. So stimmt der Rest auch,
        wenn eine vertippte Menge später wieder berichtigt wird."""
        def amounts(buy):
            out = {}
            for row in buy["items"] if buy and buy["kind"] == "vorrat" else []:
                if row["a"] and row["n"] > 0:
                    out[row["a"]] = out.get(row["a"], 0) + row["n"]
            return out

        before, after, stock, short = amounts(old), amounts(new), self.data["stock"], dict((old or {}).get("short") or {})
        for aid in {**before, **after}:
            lot = next((x for x in stock if x["a"] == aid and x.get("buy") == new["id"]), None)
            left = (lot["n"] if lot else 0) + after.get(aid, 0) - before.get(aid, 0) - short.pop(aid, 0)
            if left < -1e-6:
                short[aid] = -left
            if lot:
                lot["n"] = left
            elif left > 0:
                stock.append({"a": aid, "n": left, "from": new["from"], "buy": new["id"]})
        if short:
            new["short"] = short
        self.data["stock"] = [x for x in stock if x["n"] > 1e-6]

    @staticmethod
    def offers(buy, articles):
        """Je Position eines Einkaufs mit Artikel, Menge und glaubhaftem Preis: (Artikel, Position, Preis einer Packung)."""
        for row in buy["items"]:
            article = articles.get(row["a"])
            if not article or row["n"] <= 0 or row["price"] <= 0:
                continue
            offer = {"price": round(row["price"] / row["count"], 2), "pack": round(row["n"] / row["count"], 3), "date": buy["date"]}
            if offer["price"] < 0.01 or offer["pack"] < 0.01:
                continue
            ratio = preise.unit_price(offer) / (article["guide"] or preise.unit_price(offer))
            if 1 / preise.PLAUSIBLE / 2 <= ratio <= preise.PLAUSIBLE * 2:  # sonst wahrscheinlich eine falsch gelesene Menge
                yield article, row, offer

    def price_history(self):
        """Bezahlte Preise je Artikel aus allen gespeicherten Einkäufen, älteste zuerst, je Einkauf ein Eintrag.

        shop fasst Schreibweisen eines Geschäfts zusammen, label ist der Name vom Einkauf."""
        out = {}
        for buy in sorted(self.data["buys"], key=lambda b: b["date"]):
            sums = {}
            for article, row, _ in self.offers(buy, self.data["articles"]):
                total = sums.setdefault(article["id"], [0, 0, 0])
                for i, k in enumerate(("price", "n", "count")):
                    total[i] += row[k]
            for aid, (price, n, count) in sums.items():
                out.setdefault(aid, []).append({"date": buy["date"], "shop": shop_key(self.data, buy["shop"]), "label": buy["shop"],
                                                "price": round(price / count, 2), "pack": round(n / count, 3), "unit": price / n})
        return out

    def learn_prices(self, buy, late=False, forget=False):
        """Preise aus einem Einkauf übernehmen, im Großmarkt als Großpackung, sonst als Preis des Markts.

        late: Neuere oder gleich alte Preise bleiben stehen. forget: Die Preise dieses Einkaufs wieder streichen."""
        shop = buy["shop"].strip().lower()
        bulk = shop == self.data["settings"]["bulk"]["name"].strip().lower()
        market = next((m for m, label in preise.MARKETS.items() if shop in (label.lower(), m)), None)
        for article, _, offer in self.offers(buy, self.data["articles"]):
            known = article.get("bulk") if bulk else article["quotes"].get(market)
            if forget:
                if known and all(known[k] == v for k, v in offer.items()):
                    if bulk:
                        del article["bulk"]
                    elif known["source"] == "hand":
                        del article["quotes"][market]
            elif known and (known["date"] > buy["date"] or late and known["date"] == buy["date"]):
                continue
            elif bulk:
                article["bulk"] = offer
            elif market:
                article["quotes"][market] = {**offer, "name": "", "source": "hand"}
        self.reprice()

    def do_buy_delete(self, body):
        """Einen Einkauf löschen, auch den Rest davon im Vorrat."""
        bid = str(body.get("id"))
        self.data["buys"] = [b for b in self.data["buys"] if b["id"] != bid]
        self.data["stock"] = [lot for lot in self.data["stock"] if lot.get("buy") != bid]
        return self.state()

    def do_stock(self, body):
        """Den Vorrat eines Artikels berichtigen, 0 heißt aufgebraucht."""
        aid, today = str(body.get("a")), dt.date.today()
        if aid not in self.data["articles"]:
            raise Problem("Diesen Artikel gibt es nicht mehr.")
        n, lots = number(body.get("n"), "Menge", 0, 1e6), [lot for lot in self.data["stock"] if lot["a"] == aid]
        self.data["stock"] = [lot for lot in self.data["stock"] if lot["a"] != aid]
        if n:
            self.data["stock"].append({"a": aid, "n": n, "from": min([lot["from"] for lot in lots] or [self.start_week(today)]),
                                       **({"buy": lots[0]["buy"]} if lots and lots[0].get("buy") else {})})
        return self.state()

    def do_bulk(self, body):
        """Großmarkt-Vergleich an oder aus und wie der Großmarkt heißt."""
        self.data["settings"]["bulk"] = {"on": bool(body.get("on")), "name": words(body.get("name"), "Der Name", 40)}
        return self.state()

    def do_bulk_price(self, body):
        """Preis einer Großpackung, leer heißt löschen."""
        article = self.data["articles"].get(str(body.get("id") or ""))
        if not article:
            raise Problem("Diesen Artikel gibt es nicht mehr.")
        if not str(body.get("price") or "").strip():
            article.pop("bulk", None)
            return self.state()
        tax = number(body.get("tax") or 0, "Mehrwertsteuer", 0, 25)
        article["bulk"] = {"price": round(number(body["price"], "Preis", 0.01, 5000) * (1 + tax / 100), 2),
                           "pack": number(body.get("pack"), "Packung", 0.01, 1e6), "date": dt.date.today().isoformat()}
        return self.state()

    # ---------- KI: Kassenbon und Monatsauswertung ----------

    def ai_state(self, today):
        """Kosten und berechnetes Guthaben. Den echten Stand kennt nur die Abrechnungsseite."""
        ai = self.data["ai"]
        month = sum(c["usd"] for c in ai["calls"] if c["at"][:7] == today.isoformat()[:7])
        left = sum(t["usd"] for t in ai["topups"]) - ai["spent"] if ai["topups"] else None
        return {"spent": round(ai["spent"], 4), "month": round(month, 4), "left": left if left is None else round(left, 4),
                "topups": ai["topups"][-12:], "calls": ai["calls"][-20:], "running": self.ai_lock.locked()}

    def ask_ai(self, what, work):
        """work(Schlüssel, Modell) ausführen und die Kosten verbuchen, auch wenn die Antwort unbrauchbar war."""
        with self.store.lock:
            key, model = self.store.key(), self.data["settings"]["ai"]["model"]
        if not key:
            raise Problem("Dafür braucht die App einen API-Schlüssel. Trage ihn unter „KI-Zugang“ ein.")
        if not self.ai_lock.acquire(blocking=False):
            raise Problem("Die KI arbeitet gerade noch an der letzten Anfrage. Bitte warte kurz.")
        try:
            usage = None
            try:
                result, usage = work(key, model)
                return result
            except ki.KiError as e:
                usage = e.usage
                raise Problem(str(e)) from e
            finally:
                if usage:
                    with self.store.lock:
                        ai, usd = self.data["ai"], ki.cost(model, usage)
                        ai["spent"] += usd
                        ai["calls"] = [*ai["calls"], {"at": dt.datetime.now().isoformat(timespec="minutes"), "what": what,
                                                      "model": model, "in": usage[0], "out": usage[1], "usd": usd}][-MAX_CALLS:]
                        self.store.save()
        finally:
            self.ai_lock.release()

    def do_ai_key(self, body):
        """Schlüssel und Modell speichern. Ein neuer Schlüssel wird vorher kostenlos geprüft."""
        key, model = str(body.get("key") or "").strip(), body.get("model")
        if model not in ki.MODELS:
            raise Problem("Bitte ein Modell aus der Liste wählen.")
        if key and not re.fullmatch(r"sk-ant-[\w-]{10,300}", key):
            raise Problem("Das sieht nicht nach einem API-Schlüssel aus. Er beginnt mit sk-ant-.")
        if key.startswith("sk-ant-admin"):
            raise Problem("Das ist ein Admin-Schlüssel. Bitte erstelle unter „API keys“ einen normalen.")
        if key and not body.get("remove"):
            try:
                ki.check_key(key, model)
            except ki.KiError as e:
                raise Problem(str(e)) from e
        with self.store.lock:
            if body.get("remove"):
                self.store.set_key("")
            elif key:
                self.store.set_key(key)
                # Die erste automatische Auswertung kommt am nächsten Monatsanfang.
                self.data["insights"].setdefault("auto_month", f"{dt.date.today():%Y-%m}")
            self.data["settings"]["ai"] = {"model": model, "auto": bool(body.get("auto"))}
            self.store.save()
            return json.loads(json.dumps(self.state()))

    def do_ai_topup(self, body):
        """Aufladung eintragen oder, mit exact, den Stand von der Abrechnungsseite übernehmen."""
        ai, today = self.data["ai"], dt.date.today().isoformat()
        usd = number(body.get("usd"), "Betrag in Dollar", 0 if body.get("exact") else 0.01, 10000)
        if body.get("exact"):
            # Abweichungen zählen als Ausgleich, damit bisherige Kosten stehen bleiben.
            usd -= sum(t["usd"] for t in ai["topups"]) - ai["spent"]
        ai["topups"].append({"date": today, "usd": round(usd, 6), **({"exact": True} if body.get("exact") else {})})
        return self.state()

    def do_ai_receipt(self, body):
        """Fotos eines Bons auslesen. Gespeichert wird noch nichts, das macht erst do_buy nach der Kontrolle."""
        images = []
        for raw in (body.get("images") or [])[:MAX_IMAGES]:
            found = re.fullmatch(r"data:(image/(?:jpeg|png|webp));base64,([A-Za-z0-9+/=]+)", str(raw))
            if not found:
                raise Problem("Das Foto hat ein Format, das die App nicht kennt.")
            images.append((found[1], found[2]))
        if not images:
            raise Problem("Bitte zuerst ein Foto auswählen.")
        with self.store.lock:
            articles = [{k: a[k] for k in ("id", "name", "unit", "pack")} for a in self.data["articles"].values()]
            learned = [(x["label"], x["text"], x["a"]) for x in self.names()]
        answer = self.ask_ai("Kassenbon", lambda key, model: ki.read_receipt(key, model, images, articles, learned))
        if not answer.get("readable") or not answer.get("items"):
            raise Problem("Auf dem Foto war kein Kassenbon zu erkennen. Fotografiere ihn flach, hell und von oben, "
                          "einen langen Bon in mehreren Abschnitten.")
        known, rows = {a["id"]: a for a in articles}, []
        with self.store.lock:
            shop = copy.deepcopy(self.data["names"].get(shop_key(self.data, answer["shop"]), {}))
            cats = {aid: a["cat"] for aid, a in self.data["articles"].items()}
        by_name = {a["name"].lower(): a["id"] for a in articles}
        for item in answer["items"][:200]:
            # Was jemand für dieses Geschäft schon bestätigt hat, geht der KI vor.
            taught, name = shop.get(name_key(item["text"])), item["new_name"].strip()[:60]
            aid = item["article"] if item["article"] in known else by_name.get(name.lower(), "")
            if taught and (not taught["a"] or taught["a"] in known):
                aid, name = taught["a"], ""
            count, new = item["count"] if 0 < item["count"] <= 1000 else 1, None
            if name and not aid and 0 < item["new_pack"] <= 100000:
                new = {"name": name, "unit": item["new_unit"], "pack": item["new_pack"], "cat": item["new_category"]}
            # Steht keine Menge auf dem Bon, gilt die übliche Packung. Das Feld ist zur Kontrolle markiert.
            # Eine früher bestätigte Packung gilt weiter, außer bei Obst und Gemüse, das jedes Mal anders wiegt.
            usual = taught["n"] if taught and aid and taught["n"] > 0 else 0
            same = aid and item["article"] == aid and item["amount"] > 0  # die Einheit der KI gilt nur für ihren Artikel
            n = item["amount"] if same else count * (usual or known[aid]["pack"]) if aid else count * new["pack"] if new else 0
            sure = same or usual and cats.get(aid) != seed.CATEGORIES[0]
            rows.append({"a": aid, "name": item["text"].strip()[:120] or "Unbekannt", "price": round(item["price"], 2), "count": count,
                         "n": round(n, 3), "guess": bool(aid or new) and not sure, "new": new})
        try:
            day = dt.date.fromisoformat(answer["date"])
            day = day if dt.date.today() - dt.timedelta(days=366) <= day <= dt.date.today() else dt.date.today()
        except ValueError:
            day = dt.date.today()
        return {"shop": answer["shop"].strip()[:40], "date": day.isoformat(), "total": round(max(0, answer["total"]), 2),
                "items": rows, "sum": round(sum(r["price"] for r in rows), 2)}

    def report_facts(self, today):
        """Was die KI für die Auswertung bekommt: Gerichte, Bewertungen und Regeln, keine Namen."""
        data, eaten, notes = self.data, self.eaten(today), self.data["insights"]
        words_for = {"gut": "schmeckt gut", "ok": "geht so", "schlecht": "schmeckt nicht"}
        dishes = [{"name": r["name"], "art": r["kind"], "minuten": r["minutes"],
                   "bewertung": words_for[data["ratings"][rid]["v"]] if rid in data["ratings"] else "keine",
                   "gegessen": eaten.get(rid, {"n": 0})["n"]}
                  for rid, r in data["recipes"].items() if rid in data["ratings"] or rid in eaten]
        since = notes["reports"][-1]["at"][:10] if notes["reports"] else ""
        flops = sum(r["v"] == "schlecht" and r["date"] >= since for r in data["ratings"].values())
        fits = [a for a in data["articles"].values() if not planner.skipped(data, {"a": a["id"], "n": 1})]
        return {"anzahl": min(6, max(3, flops)), "monat": today.month, "gerichte": dishes,
                "vorhanden": [r["name"] for r in data["recipes"].values()] + [p["recipe"]["name"] for p in notes["proposals"]],
                "abgelehnt": notes["rejected"][-100:],
                "unvertraeglich": sorted(planner.avoided(data)), "mag_keiner": [data["articles"][a]["name"] for a in data["dislikes"]],
                "artikel": [{"id": a["id"], "name": a["name"], "einheit": a["unit"], "packung": a["pack"]} for a in fits]}

    def proposal(self, raw):
        """Einen Vorschlag der KI in ein Rezept umrechnen. None, wenn er nicht zur App oder zum Haushalt passt."""
        data, rows = self.data, {}
        # Gefragt wird nach 4 Portionen für eine Mahlzeit, Rezepte gelten für 4,2 und außer bei Süßem samt Resten.
        scale = planner.FULL_WEIGHT / 4 / (1 if raw["kind"] == "suess" else planner.DINNER_SHARE)
        for item in raw["items"]:
            article = data["articles"].get(item["article"])
            if not article or not 0 < item["amount"] <= 4000 or article["unit"] == "Stk" and item["amount"] > 40:
                return None
            n = item["amount"] * scale
            row = rows.setdefault(article["id"], {"a": article["id"], "n": 0})
            row["n"] += max(1, round(n)) if article["unit"] == "Stk" else max(5, round(n / 5) * 5)
            if item["optional"]:
                row["opt"] = True
        name, steps = raw["name"].strip()[:120], raw["steps"].strip()[:4000]
        same = {r["name"].lower() for r in data["recipes"].values()} | {n.lower() for n in data["insights"]["rejected"]}
        same |= {p["recipe"]["name"].lower() for p in data["insights"]["proposals"]}
        recipe = {"id": "", "name": name, "kind": raw["kind"], "side": raw["side"].strip().lower()[:40],
                  "minutes": min(600, max(1, raw["minutes"])), "months": [], "items": list(rows.values()), "steps": steps,
                  "hint": "", "active": True}
        if not name or name.lower() in same or len(rows) < 2 or not steps or not planner.usable(data, recipe):
            return None
        return {"id": "v" + uuid.uuid4().hex[:8], "recipe": recipe, "why": raw["why"].strip()[:300]}

    def report(self, now):
        """Auswertung holen und mit neuen Vorschlägen ablegen."""
        with self.store.lock:
            if len(self.data["ratings"]) < MIN_RATINGS:
                raise Problem(f"Dafür braucht die App mindestens {MIN_RATINGS} bewertete Gerichte.")
            facts, spent = self.report_facts(now.date()), self.data["ai"]["spent"]
        answer = self.ask_ai("Auswertung", lambda key, model: ki.monthly_report(key, model, facts))
        with self.store.lock:
            notes, count = self.data["insights"], 0
            for raw in answer["dishes"][:6]:
                proposal = self.proposal(raw)
                if proposal:
                    notes["proposals"].append(proposal)
                    count += 1
            notes["proposals"] = notes["proposals"][-12:]
            notes["reports"] = [*notes["reports"], {
                "at": now.isoformat(timespec="minutes"), "text": answer["summary"].strip()[:3000], "new": count,
                "usd": self.data["ai"]["spent"] - spent}][-24:]
            notes["auto_month"], notes["error"] = f"{now:%Y-%m}", ""
            self.store.save()

    def do_ai_report(self, _body):
        self.report(dt.datetime.now())
        with self.store.lock:
            return json.loads(json.dumps(self.state()))

    def do_proposal(self, body):
        """Einen Vorschlag in die Rezepte übernehmen oder ablehnen."""
        notes = self.data["insights"]
        found = next((p for p in notes["proposals"] if p["id"] == body.get("id")), None)
        if not found:
            raise Problem("Diesen Vorschlag gibt es nicht mehr.")
        if body.get("accept"):
            if any(i["a"] not in self.data["articles"] for i in found["recipe"]["items"]):
                raise Problem("Eine Zutat dieses Vorschlags gibt es nicht mehr.")
            rid = "r" + uuid.uuid4().hex[:8]
            self.data["recipes"][rid] = {**found["recipe"], "id": rid}
        else:
            notes["rejected"] = [*notes["rejected"], found["recipe"]["name"]][-200:]
        notes["proposals"] = [p for p in notes["proposals"] if p is not found]
        return self.state()

    def ai_tick(self, now):
        """Einmal im Monat auswerten. Nach einem Fehler am nächsten Tag noch einmal, sonst erst im Monat darauf."""
        with self.store.lock:
            notes, month = self.data["insights"], f"{now:%Y-%m}"
            if not (self.data["settings"]["ai"]["auto"] and self.store.key()) or now.hour < 6:
                return
            if notes.get("auto_month") == month or notes.get("tried") == f"{now:%Y-%m-%d}" or len(self.data["ratings"]) < MIN_RATINGS:
                return
            notes["tried"] = f"{now:%Y-%m-%d}"
            self.store.save()
        try:
            self.report(now)
        except Problem as e:
            with self.store.lock:
                self.data["insights"]["error"] = str(e)
                self.store.save()

    def settle_tick(self, now):
        with self.store.lock:
            if self.settle(now.date()):
                self.store.save()


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        """Bricht ein Handy die Verbindung ab, ist das kein Fehler fürs Protokoll."""
        if not isinstance(sys.exception(), (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    app = None
    server_version, sys_version = "Wochenplan", ""
    timeout = 30
    TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
             ".css": "text/css; charset=utf-8", ".png": "image/png", ".woff2": "font/woff2", ".webmanifest": "application/manifest+json"}

    def reply(self, status, content, kind="application/json; charset=utf-8", extra=None):
        if not isinstance(content, bytes):
            content = json.dumps(content, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def guarded(self, action):
        try:
            status, content = 200, action()
        except (Problem, mailer.MailError) as e:
            status, content = 400, {"error": str(e)}
        except Exception:
            traceback.print_exc()
            status, content = 500, {"error": "Da ist etwas schiefgelaufen. Details stehen im Protokoll des Containers."}
        self.reply(status, content)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/api/state":
            return self.guarded(self._state)
        if path == "/api/prices/history":
            return self.guarded(self._history)
        if path == "/api/plan":
            return self.guarded(lambda: self._view(query.removeprefix("week=")))
        if path.startswith("/api/backup/"):
            return self._download(path.removeprefix("/api/backup/"))
        name = "index.html" if path == "/" else path.lstrip("/")
        file = STATIC / name
        if "/" in name or name.startswith(".") or file.suffix not in self.TYPES or not file.is_file():
            return self.reply(404, {"error": "Nicht gefunden."})
        self.reply(200, file.read_bytes(), self.TYPES[file.suffix])

    do_HEAD = do_GET

    def _download(self, name):
        try:
            content = self.app.store.read_backup(name)
        except Problem as e:
            return self.reply(404, {"error": str(e)})
        self.reply(200, content, extra={"Content-Disposition": f'attachment; filename="wochenplan_{name}"'})

    def _state(self):
        with self.app.store.lock:
            return json.loads(json.dumps(self.app.state()))

    def _history(self):
        with self.app.store.lock:
            return self.app.price_history()

    def _view(self, week):
        with self.app.store.lock:
            return json.loads(json.dumps(self.app.view(week)))

    def do_POST(self):
        # Der eigene Header verhindert, dass fremde Webseiten im Browser Aktionen auslösen.
        if self.headers.get("X-Wochenplan") != "1" or not self.path.startswith("/api/"):
            return self.reply(403, {"error": "Nicht erlaubt."})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if self.path == "/api/backup/restore" and size > MAX_UPLOAD:
                self.close_connection = True
                return self.reply(400, {"error": "Die Datei ist zu groß für eine Sicherung vom Wochenplan."})
            if not 0 <= size <= (MAX_UPLOAD if self.path in ("/api/backup/restore", "/api/ai/receipt") else 200_000):
                raise ValueError
            body = json.loads(self.rfile.read(size) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self.reply(400, {"error": "Ungültige Anfrage."})
        self.guarded(lambda: self.app.act(self.path.removeprefix("/api/"), body))

    def log_message(self, *_args):
        pass


def scheduler(app):
    while True:
        for job in (app.backup_tick, app.settle_tick, app.tick):
            try:
                job(dt.datetime.now())
            except Exception:
                traceback.print_exc()
        time.sleep(30)


def price_scheduler(app):
    """Eigener Takt, damit langsame Abfragen von Preisen und KI weder Plan noch Mail aufhalten."""
    while True:
        for job in (app.price_tick, app.ai_tick):
            try:
                job(dt.datetime.now())
            except Exception:
                traceback.print_exc()
        time.sleep(300)


def main():
    app = App(Store(DATA_DIR))
    app.create(planner.target_week(dt.date.today()).isoformat())
    app.settle(dt.date.today())
    app.store.save()
    Handler.app = app
    threading.Thread(target=scheduler, args=(app,), daemon=True).start()
    threading.Thread(target=price_scheduler, args=(app,), daemon=True).start()
    print(f"Wochenplan läuft auf Port {PORT}, Ortszeit {dt.datetime.now():%d.%m.%Y %H:%M}.", flush=True)
    Server(("", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()

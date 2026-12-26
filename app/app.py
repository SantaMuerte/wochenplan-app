"""Wochenplan: kleine Web-App für Essensplan und Einkaufsliste. Nur Python-Standardbibliothek."""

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

import mailer
import planner
import preise
import seed

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
PORT = int(os.environ.get("PORT", "8080"))
STATIC = Path(__file__).parent / "static"
VERSION = (Path(__file__).parent / "VERSION").read_text("utf-8").strip()
KINDS = ("veg", "fleisch", "fisch", "suess")
DATA_VERSION = 6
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
        "markets": list(preise.MARKETS), "price_auto": True,
        "auto": {"on": True, "weekday": 6, "time": "08:30"},
        "mail": {"on": False, "user": "", "to": [], "host": "smtp.mail.me.com", "port": 587, "url": ""},
    }


class Store:
    """Alle Daten in einer JSON-Datei, das Mailpasswort getrennt daneben."""

    def __init__(self, folder):
        self.lock = threading.RLock()
        self.file, self.secret = folder / "wochenplan.json", folder / "mail-passwort"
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
                "avoid": [], "avoid_known": False, "price_state": {}}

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
        self._upgrade_ticks()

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
        return self.secret.read_text("utf-8").strip() if self.secret.exists() else ""

    def set_password(self, value):
        if not value:
            self.secret.unlink(missing_ok=True)
            return
        fd = os.open(self.secret, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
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
            here = planner.portions(self.data, week)["warm_people"]
            plan = {"days": planner.pick_days(self.data, week, self.reserve(old)), "got": old["got"] if old else {},
                    "skipped": [d for d in range(7) if not here[d]],
                    "extras": old["extras"] if old else []}
            plan.update({k: old[k] for k in ("warm", "supper_from") if old and k in old})
            past = min(7, (dt.date.today() - dt.date.fromisoformat(week)).days)
            for key in ("supper", "suppers"):  # Vergangene Abende bleiben, wie sie waren.
                if past > 0 and old and old.get(key):
                    plan[key] = old[key][:past] + [None] * (7 - past)
            self.data["plans"][week] = plan
            self.thrift(week)
            self.store.save()
            return plan

    def view(self, week):
        plan = self.plan(week)
        factors = planner.portions(self.data, week)
        base = {"week": week, "plan": plan, "presence": planner.presence(self.data, week),
                "own_presence": week in self.data["presence"],
                "people": {k: factors[k + "_people"] for k in ("noon", "evening", "rest")},
                "warm": planner.warm_meal(self.data, week),
                "factors": {k: factors[k] for k in ("full", "with_rest", "supper")}}
        if not plan:
            return base
        days, shop = plan["days"], planner.shopping(self.data, plan["days"], factors, plan["extras"])
        done = planner.tick_off(self.data, shop["main"] + shop["mid"], plan["got"])
        done += [e["key"] for e in shop["extras"] + shop["fixed"] if e["key"] in plan["got"]]
        base["plan"] = {**{k: v for k, v in plan.items() if k != "got"}, "checked": done}
        suppers = [s and {**s, "nutrition": planner.nutrition(self.data, {**s, "kind": "suess"}, set())} for s in factors["suppers"]]
        return {**base, "shopping": shop, "suppers": suppers,
                "balance": planner.balance(self.data, days, factors), "lunches": planner.lunches(self.data, week),
                "boxes": planner.boxes(self.data, week)}

    def state(self):
        settings = copy.deepcopy(self.data["settings"])
        settings["mail"]["has_password"] = bool(self.store.password())
        today = dt.date.today()
        return {"version": VERSION, "settings": settings, "articles": self.data["articles"], "recipes": self.data["recipes"],
                "nutrition": {k: planner.nutrition(self.data, r) for k, r in self.data["recipes"].items()},
                "portions": planner.WEIGHTS, "fixed": self.data["fixed"],
                "base": self.data["base"], "dislikes": self.data["dislikes"],
                "members": self.data["members"], "avoid": self.data["avoid"], "avoid_known": self.data["avoid_known"],
                "avoided": sorted(planner.avoided(self.data)), "markets": preise.MARKETS,
                "price_state": {**self.data["price_state"], "running": self.price_lock.locked()},
                "usable": sum(planner.usable(self.data, r) for r in self.data["recipes"].values()),
                "categories": seed.CATEGORIES,
                "today": today.isoformat(), "this_week": planner.monday_of(today).isoformat(),
                "next_week": planner.target_week(today).isoformat(),
                "auto_state": self.data["auto_state"],
                "backups": [{"name": n, "kind": BACKUP_KINDS[BACKUP_RE.fullmatch(n)[3]],
                             "at": f"{n[:10]}T{n[11:13]}:{n[13:15]}"} for n in self.store.backup_names()]}

    def thrift(self, only=None):
        """Wochen über dem Budget abends günstiger planen, aber nur, solange noch nichts abgehakt ist."""
        today = dt.date.today()
        for week, plan in self.data["plans"].items():
            first = max(0, (today - dt.date.fromisoformat(week)).days)
            if only not in (None, week) or first > 6 or plan["got"] or planner.warm_meal(self.data, week) != "noon":
                continue
            supper = planner.save_money(self.data, week, first, self.reserve(plan))
            if supper:
                plan["supper"] = supper

    def refill(self):
        """Nach geänderter Anwesenheit: Tage ohne Esser leeren, wieder besetzte Tage füllen."""
        today = dt.date.today()
        for week, plan in sorted(self.data["plans"].items()):
            here = planner.portions(self.data, week)["warm_people"]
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
                            self.data, week, plan["days"], index, self.reserve(plan))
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
                if plan["got"]:  # es wurde schon eingekauft
                    kept = True
                    continue
                new = planner.swap_day(self.data, week, plan["days"], index, self.reserve(plan))
                plan["days"][index] = "" if new == rid else new
                changed.append(planner.DAYS[index])
        self.thrift()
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
                       "avoid_known": False, "price_state": {}, "settings": default_settings()})
            # Das gespeicherte Passwort gehört zum jetzigen Mailkonto, deshalb bleibt es dabei.
            if store.password():
                new["settings"]["mail"] = copy.deepcopy(old["settings"]["mail"])
            else:
                new["settings"]["mail"]["on"] = False
            new["auto_state"] = old["auto_state"]  # sonst ginge die Mail dieser Woche noch einmal raus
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
            for state_key in ("tried", "last"):
                if new["price_state"].get(state_key):
                    dt.datetime.fromisoformat(new["price_state"][state_key])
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
        self.thrift()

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
        if name in ("mail/test", "mail/plan"):  # Netzwerk, daher ohne Datensperre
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
            rid = planner.swap_day(self.data, week, plan["days"], index, self.reserve(plan))
        elif rid and rid not in self.data["recipes"]:
            raise Problem("Dieses Rezept gibt es nicht mehr.")
        plan["days"][index] = rid
        self.thrift(week)
        return self.view(week)

    def do_plan_supper(self, body):
        """Eine andere Brotzeit für einen Abend. Die Wahl bleibt gespeichert."""
        week = str(body.get("week"))
        plan, index = self.need_plan(week), number(body.get("day"), "Tag", 0, 6, True)
        if planner.warm_meal(self.data, week) != "noon" or not planner.portions(self.data, week)["supper"][index]:
            raise Problem("An diesem Abend ist keine Brotzeit geplant.")
        if dt.date.fromisoformat(week) + dt.timedelta(days=index) < dt.date.today():
            raise Problem("Dieser Abend ist schon vorbei.")
        sorts = planner.swap_supper(self.data, week, index, self.reserve(plan))
        plan["supper"] = plan.get("supper") or [None] * 7
        plan["supper"][index] = {"own": True, "sorts": sorts}
        return self.view(week)

    def do_plan_move(self, body):
        week = str(body.get("week"))
        days = self.need_plan(week)["days"]
        a, b = (number(body.get(k), "Tag", 0, 6, True) for k in ("day", "to"))
        days[a], days[b] = days[b], days[a]
        return self.view(week)

    def do_plan_check(self, body):
        week = str(body.get("week"))
        plan, key = self.need_plan(week), words(body.get("key"), "Artikel")
        if not body.get("on"):
            plan["got"].pop(key, None)
            return self.view(week)
        amount = body.get("amount")
        if amount is None:  # Extra ohne Menge oder noch die alte Oberfläche auf dem Handy
            shop = planner.shopping(self.data, plan["days"], planner.portions(self.data, week))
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
        # Diese vier haben eigene Dialoge. Ein Handy mit alter Oberfläche schickt sie nicht mit.
        new.update({k: old[k] for k in ("plant_share", "markets", "price_auto", "warm")})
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
        self.thrift()
        return self.state()

    def do_warm(self, body):
        """Wann es das warme Gericht gibt. Die geplanten Gerichte bleiben, Mengen und zweite Mahlzeit ändern sich."""
        if body.get("warm") not in planner.MEALS:
            raise Problem("Bitte mittags oder abends auswählen.")
        old, today = self.data["settings"]["warm"], dt.date.today()
        if body["warm"] != old:
            this_week = planner.monday_of(today).isoformat()
            for week, plan in self.data["plans"].items():
                if week < this_week:
                    plan.setdefault("warm", old)
                elif week == this_week:
                    plan["supper_from"] = today.weekday()
        self.data["settings"]["warm"] = body["warm"]
        self.refill()
        self.thrift()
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
        self.refill()
        self.thrift()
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
        recipe["active"] = bool(body.get("active"))
        result = self.adapt()
        return {**self.state(), **result}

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
        self.thrift()
        return self.state()

    def do_recipe_delete(self, body):
        rid, now = str(body.get("id")), planner.monday_of(dt.date.today()).isoformat()
        if any(rid in p["days"] for w, p in self.data["plans"].items() if w >= now):
            raise Problem("Das Rezept steht im aktuellen Plan. Tausche es dort zuerst aus.")
        self.data["recipes"].pop(rid, None)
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
        self.thrift()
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
            "nutri": self.nutri(body.get("nutri"), body["unit"])}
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
        self.data["dislikes"] = [a for a in self.data["dislikes"] if a != aid]
        return self.state()

    def do_base(self, body):
        self.data["base"] = {part: items(self.data, body.get(part)) for part in ("main", "mid")}
        self.thrift()
        return self.state()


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
             ".css": "text/css; charset=utf-8", ".png": "image/png", ".webmanifest": "application/manifest+json"}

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
            if not 0 <= size <= (MAX_UPLOAD if self.path == "/api/backup/restore" else 200_000):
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
        for job in (app.backup_tick, app.tick):
            try:
                job(dt.datetime.now())
            except Exception:
                traceback.print_exc()
        time.sleep(30)


def price_scheduler(app):
    """Eigener Takt, damit eine langsame Preisabfrage weder Plan noch Mail aufhält."""
    while True:
        try:
            app.price_tick(dt.datetime.now())
        except Exception:
            traceback.print_exc()
        time.sleep(300)


def main():
    app = App(Store(DATA_DIR))
    app.create(planner.target_week(dt.date.today()).isoformat())
    app.thrift()  # Pläne aus älteren Versionen
    app.store.save()
    Handler.app = app
    threading.Thread(target=scheduler, args=(app,), daemon=True).start()
    threading.Thread(target=price_scheduler, args=(app,), daemon=True).start()
    print(f"Wochenplan läuft auf Port {PORT}, Ortszeit {dt.datetime.now():%d.%m.%Y %H:%M}.", flush=True)
    Server(("", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()

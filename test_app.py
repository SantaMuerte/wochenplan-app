import datetime as dt, http.server, json, os, random, sys, tempfile, threading, types, unittest, unittest.mock, urllib.error
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "app"))
import app, brotzeit, ki, mailer, planner

class T(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()); self.app = app.App(app.Store(self.dir)); self.d = self.app.data
        # Erfundener Haushalt mit genau den 4,2 Portionen, für die die Rezepte gelten
        self.d["members"] = [{"id": f"p{i}", "name": f"Person {i}", "kind": "erwachsen" if i < 4 else "kleinkind", "avoid": ""} for i in range(1, 7)]
        self.d["settings"]["budget"] = 200; self.d["fixed"][0]["on"] = True

    def test_plans_keep_rules(self):
        random.seed(1); w = dt.date(2026, 12, 28)
        for k in range(20):
            s = (w + dt.timedelta(weeks=k)).isoformat(); used = {k for k, back in planner.recent_use(self.d, s).items() if back <= planner.REPEAT_WEEKS}
            days = self.app.create(s)["days"]
            self.assertEqual(len(set(days)), 7); self.assertFalse(set(days) & set(used))
            v = self.app.view(s); self.assertLessEqual(v["shopping"]["total"], 200)
            self.assertTrue(all(b["ok"] for b in v["balance"]), v["balance"])
            for r in days:
                m = self.d["recipes"][r]["months"]; self.assertTrue(not m or dt.date.fromisoformat(s).month in m)

    def test_dislikes(self):
        wk = planner.target_week(dt.date.today()).isoformat(); self.app.create(wk)
        p = self.d["plans"][wk]; r = next(x for x in self.d["recipes"].values() if x["name"].startswith("Shakshuka"))
        g = next(x for x in self.d["recipes"].values() if "Champignons und Reis" in x["name"])
        others = [x for x in self.d["recipes"] if x not in (r["id"], g["id"])][:5]
        p["days"] = [r["id"], g["id"]] + others
        out = self.app.act("dislikes", {"articles": ["paprika", "champignons"]})
        self.assertIn("Dienstag", out["changed"]); self.assertEqual(p["days"][0], r["id"])
        self.assertNotIn(g["id"], p["days"])
        names = {x["a"] for x in self.app.view(wk)["shopping"]["main"]}
        self.assertFalse(names & {"paprika", "champignons"})
        p["days"][1] = g["id"]; p["got"] = {"main:milch": 8000}
        self.assertTrue(self.app.act("dislikes", {"articles": ["champignons"]})["kept"]); self.assertEqual(p["days"][1], g["id"])

    def test_presence(self):
        wk = (planner.target_week(dt.date.today()) + dt.timedelta(days=7)).isoformat(); self.app.create(wk)
        full = self.app.view(wk)["shopping"]["total"]; f = planner.portions(self.d, wk)
        self.assertAlmostEqual(f["main"], 1); self.assertTrue(all(abs(x - 1) < 1e-9 for x in f["with_rest"]))
        t = app.everyone_home(); t["evening"][2] = [m["id"] for m in self.d["members"]]
        for d in range(7): t["noon"][d] = ["p3", "p4"]
        t["evening_guests"][5] = 2
        v = self.app.act("presence", {"week": wk, "presence": t})
        self.assertEqual(v["plan"]["days"][2], ""); self.assertEqual(v["people"]["evening"], [6, 6, 0, 6, 6, 8, 6])
        self.assertLess(v["shopping"]["total"], full); self.assertNotIn("Reste", v["lunches"][3])
        v = self.app.act("presence", {"week": wk, "reset": True}); self.assertTrue(all(v["plan"]["days"]))
        for m in "noon", "evening": t[m] = [[x["id"] for x in self.d["members"]]] * 7; t[m + "_guests"] = [0] * 7
        v = self.app.act("presence", {"week": wk, "presence": t})
        self.assertEqual((v["shopping"]["total"], v["shopping"]["main"]), (20.5, []))  # nur feste Posten
        self.app.create(wk, True); mailer.plan_mail(self.d, wk)

    def test_tick_reopens_when_more_is_needed(self):
        wk = "2027-01-04"; self.app.create(wk); p = self.d["plans"][wk]; key = "main:kartoffeln"
        rid = lambda t: next(r["id"] for r in self.d["recipes"].values() if r["name"].startswith(t))
        row = lambda v: next(r for r in v["shopping"]["main"] if r["key"] == key)
        light = [rid("Linseneintopf"), rid("Chili"), rid("Spaghetti Bol"), rid("Wraps"), rid("Käsesp"), rid("Rote-L"), rid("Gebratener")]
        p["days"] = list(light)
        v = self.app.act("plan/check", {"week": wk, "key": key, "on": True, "amount": 2500}); self.assertIn(key, v["plan"]["checked"])
        self.app.act("plan/day", {"week": wk, "day": 1, "recipe": rid("Kartoffelpuffer")})
        v = self.app.act("plan/day", {"week": wk, "day": 2, "recipe": rid("Pellkartoffeln")})
        self.assertNotIn(key, v["plan"]["checked"]); self.assertEqual((row(v)["amount"], row(v)["missing"]), (7500, "5 kg (2 × 2,5 kg)"))
        v = self.app.act("plan/check", {"week": wk, "key": key, "on": True, "amount": 7500}); self.assertIn(key, v["plan"]["checked"])
        v = self.app.act("plan/check", {"week": wk, "key": key, "on": True, "amount": 2500}); self.assertIn(key, v["plan"]["checked"])  # verspätet
        t = app.everyone_home(); t["evening_guests"] = [8] * 7
        v = self.app.act("presence", {"week": wk, "presence": t}); self.assertNotIn(key, v["plan"]["checked"])
        v = self.app.act("presence", {"week": wk, "reset": True}); self.assertIn(key, v["plan"]["checked"])
        self.app.act("plan/check", {"week": wk, "key": key, "on": False}); self.assertNotIn(key, p["got"])
        x = self.app.act("plan/extra", {"week": wk, "name": "Windeln", "id": "abcd"})
        v = self.app.act("plan/check", {"week": wk, "key": "x:abcd", "on": True}); self.assertIn("x:abcd", v["plan"]["checked"])

    def test_old_ticks_stay_readable(self):
        wk = "2027-01-04"; self.app.create(wk); p = self.d["plans"][wk]; del p["got"]
        p["checked"] = ["main:milch", "x:weg"]; self.app.store.save()
        neu = app.App(app.Store(self.dir)); v = neu.view(wk)
        self.assertEqual(v["plan"]["checked"], ["main:milch"]); self.assertGreaterEqual(neu.data["plans"][wk]["got"]["main:milch"], 8000)

    def test_staples_count_only_their_share(self):
        wk = "2027-01-04"; self.app.create(wk); pizza = next(r["id"] for r in self.d["recipes"].values() if r["name"].startswith("Gemüsepizza"))
        self.d["plans"][wk]["days"] = [pizza] + [""] * 6; s = self.app.view(wk)["shopping"]
        flour = next(r for r in s["main"] if r["a"] == "mehl"); self.assertEqual((flour["qty"], flour["price"]), ("ca. 800 g", round(.8 * self.d["articles"]["mehl"]["price"], 2)))
        v = self.app.act("plan/check", {"week": wk, "key": "main:mehl", "on": True, "amount": 800}); self.assertIn("main:mehl", v["plan"]["checked"])
        t = app.everyone_home(); t["evening_guests"][0] = 1
        v = self.app.act("presence", {"week": wk, "presence": t}); self.assertIn("main:mehl", v["plan"]["checked"])  # 1-kg-Packung reicht noch

    def test_fixed_and_extras_are_planned_in(self):
        wk = "2027-01-04"; self.app.create(wk); before = self.app.view(wk)["shopping"]["total"]
        rows = self.app.act("fixed", {"fixed": [{"id": "f1", "name": "Windeln", "price": "15", "on": True}, {"name": "Katze", "price": 9, "on": False}]})["fixed"]
        s = self.app.view(wk)["shopping"]; self.assertEqual([f["price"] for f in s["fixed"]], [15]); self.assertAlmostEqual(s["total"], before - 5.5, 2)
        self.app.act("plan/extra", {"week": wk, "name": "Geschenk", "price": 25}); self.app.create(wk, True)
        self.assertLessEqual(self.app.view(wk)["shopping"]["total"], 200)
        with self.assertRaises(app.Problem): self.app.act("fixed", {"fixed": [{"name": "x", "price": "abc", "on": True}]})

    def test_nutrition(self):
        for r in self.d["recipes"].values():
            n = planner.nutrition(self.d, r); self.assertEqual(n["missing"], []); k, p, c, f, b = n["adult"]
            self.assertTrue(300 < k < 1000, (r["name"], k)); self.assertAlmostEqual(k, 4 * p + 4 * c + 9 * f + 2 * b, delta=k * .05)
        r = {"kind": "suess", "items": [{"a": "zucker", "n": 420}]}; self.assertEqual(planner.nutrition(self.d, r)["adult"][:3], [400, 0, 100])
        a = dict(self.d["articles"]["zucker"], id="", name="Eigenes", nutri=["", "", "", "", "", ""]); aid = self.app.act("article", a)["saved"]
        r["items"].append({"a": aid, "n": 5}); self.assertEqual(planner.nutrition(self.d, r)["missing"], ["Eigenes"])
        with self.assertRaises(app.Problem): self.app.act("article", dict(a, nutri=["1", "100", "", "", "", ""]))

    def test_update_from_first_version(self):
        old = json.loads((Path(__file__).parent / "testdaten" / "version1.json").read_text("utf-8"))
        old["recipes"]["r06"]["steps"] = "Eigene Pizza"; old["articles"]["milch"]["price"] = 1.29; old["dislikes"] = ["paniermehl"]
        old["articles"]["vorrat"]["stock"] = True; old["recipes"]["r02"]["active"] = False
        (self.dir / "wochenplan.json").write_text(json.dumps(old), "utf-8")
        a = app.App(app.Store(self.dir)); d = a.data; a.store.save(); d = app.Store(self.dir).data
        self.assertEqual(d["recipes"]["r06"]["steps"], "Eigene Pizza"); self.assertEqual(d["articles"]["milch"]["price"], 1.29)
        self.assertIn("mehl", [i["a"] for i in d["recipes"]["r07"]["items"]]); self.assertFalse(d["recipes"]["r02"]["active"])
        self.assertNotIn("vorrat", d["articles"]); self.assertNotIn("paniermehl", d["articles"]); self.assertEqual(d["dislikes"], [])
        self.assertTrue(d["articles"]["mehl"]["stock"]); self.assertEqual(len(d["fixed"]), 3)
        for w in d["plans"]: v = a.view(w); self.assertTrue(v["plan"]["checked"]); mailer.plan_mail(a.data, w)
        a.state(); self.assertEqual(d["version"], app.DATA_VERSION)

    def test_update_from_version_2(self):
        rid = next(iter(app.seed.V2_RECIPES)); r = self.d["recipes"][rid]
        r["items"] = [i for i in r["items"] if i["a"] != "vollkornbrot"]; r["steps"] = r["steps"].replace(" Mit Brot servieren.", "")
        self.assertEqual(app.seed.fingerprint(r), app.seed.V2_RECIPES[rid]); r["active"] = False
        self.d["version"] = 2; self.d["fixed"][0]["price"] = 20; self.app.store.save(); d = app.Store(self.dir).data
        self.assertIn("vollkornbrot", [i["a"] for i in d["recipes"][rid]["items"]]); self.assertFalse(d["recipes"][rid]["active"])
        self.assertEqual((d["fixed"][0]["price"], d["version"]), (20, app.DATA_VERSION))

    def test_mail_shows_budget_in_color(self):
        wk = "2027-01-04"; self.app.create(wk); total = self.app.view(wk)["shopping"]["total"]
        for budget, color in ((total, "#1f6b45"), (total - 1, "#b3261e")):
            self.d["settings"]["budget"] = budget; self.assertIn("background:" + color, mailer.plan_mail(self.d, wk)[2])

    def test_everything_disliked(self):
        for r in self.d["recipes"].values(): r["active"] = False
        self.assertEqual(self.app.create("2027-01-04")["days"], [""] * 7); self.app.view("2027-01-04")

    def test_scheduler(self):
        sent = []; self.app.mail_plan = sent.append
        s = self.d["settings"]; s["mail"]["on"] = True
        t = lambda *a: self.app.tick(dt.datetime(2027, *a))
        t(1, 2, 12, 0); self.assertEqual(sent, [])            # Samstag
        t(1, 3, 8, 29); self.assertEqual(sent, [])
        t(1, 3, 8, 30); t(1, 3, 8, 31); t(1, 4, 8, 0); self.assertEqual(sent, ["2027-01-04"])
        t(1, 11, 7, 0); self.assertEqual(sent[-1], "2027-01-11"); self.assertEqual(len(sent), 2)  # nachgeholt
        def bad(w): sent.append("x"); raise mailer.MailError("kaputt")
        self.app.mail_plan = bad
        t(1, 17, 8, 30); t(1, 17, 8, 40); self.assertEqual(sent.count("x"), 1)
        self.assertEqual(self.d["auto_state"]["error"], "kaputt")
        t(1, 17, 8, 46); self.assertEqual(sent.count("x"), 2)
        self.app.mail_plan = sent.append; t(1, 17, 9, 2); t(1, 17, 9, 30)
        self.assertEqual(sent.count("2027-01-18"), 1); self.assertEqual(self.d["auto_state"]["error"], "")

    def test_password_dropped_on_server_change(self):
        s = self.app.state()["settings"]; m = dict(s["mail"], user="a@icloud.com", to="b@icloud.com", password="geheim", on=True)
        out = self.app.act("settings", dict(s, mail=m)); self.assertNotIn("geheim", json.dumps(out))
        self.assertEqual((self.dir / "mail-passwort").stat().st_mode & 0o777, 0o600)
        m2 = dict(m, password="", host="boese.example", on=False); self.app.act("settings", dict(s, mail=m2))
        self.assertEqual(self.app.store.password(), "")

    def test_broken_file_uses_backup(self):
        self.app.store.save(); self.d["settings"]["budget"] = 150; self.app.store.save()
        (self.dir / "wochenplan.json").write_text("{kaputt")
        self.assertEqual(app.Store(self.dir).data["settings"]["budget"], 200)

    def test_extra_idempotent_and_shared_packs(self):
        self.app.create("2027-01-04"); b = {"week": "2027-01-04", "name": "Windeln", "price": "12,50", "id": "abcd1234"}
        self.app.act("plan/extra", b); v = self.app.act("plan/extra", b); self.assertEqual(len(v["shopping"]["extras"]), 1)
        self.assertEqual(planner.quantity(self.d["articles"]["kartoffeln"], 2), "5 kg (2 × 2,5 kg)")

    # ---------- Unverträglichkeiten ----------

    def test_shared_dishes_fit_everyone(self):
        self.d["avoid"] = ["laktose"]; self.d["members"][4]["avoid"] = "milcheiweiss"
        arts, dairy = self.d["articles"], ("kuh", "laktosefrei")
        for r in self.d["recipes"].values():
            self.assertTrue(planner.usable(self.d, r), r["name"]); self.assertEqual(planner.nutrition(self.d, r)["missing"], [])
            for i in r["items"]: self.assertNotIn(arts[planner.cooked(self.d, i)[0]]["milk"], dairy, (r["name"], i))
        random.seed(2); wk = "2027-01-04"; self.app.create(wk); s = self.app.view(wk)["shopping"]
        for row in s["main"] + s["mid"]:
            if set(row["for"]) - {"Grundeinkauf"}:
                n = sum(planner.cooked(self.d, i)[0] == row["a"] for x in self.d["plans"][wk]["days"] for i in self.d["recipes"][x]["items"])
                self.assertTrue(n); self.assertNotIn(arts[row["a"]]["milk"], dairy)
            self.assertNotEqual(arts[row["a"]]["milk"], "kuh", row["name"])  # niemand bekommt Laktose
        amount = {r["a"]: r["amount"] for r in s["mid"]}
        self.assertEqual((amount["milch_lf"], amount["haferdrink"]), (2000, 2000)); self.assertNotIn("milch", amount)
        self.assertTrue(next(r for r in s["main"] if r["a"] == "toast")["check"])
        self.assertIn("Zutaten auf Milch prüfen", mailer.plan_mail(self.d, wk)[1])

    def test_only_lactose(self):
        self.d["avoid"] = ["laktose"]; use = lambda a: planner.cooked(self.d, {"a": a, "n": 2})
        self.assertEqual((use("milch"), use("gouda"), use("tk_rahmspinat")), (("milch_lf", 2), ("gouda", 2), ("tk_blattspinat", 2)))
        self.assertEqual(dict(planner.split_base(self.d, self.d["base"]["mid"]))["milch_lf"], 4000)

    def test_nothing_changes_without_intolerance(self):
        self.assertEqual(self.d["avoid"], []); self.assertEqual(planner.avoided(self.d), set())
        for r in self.d["recipes"].values():
            for i in r["items"]: self.assertEqual(planner.cooked(self.d, i), (i["a"], i["n"]))
        self.assertEqual(list(planner.split_base(self.d, self.d["base"]["main"])), [(i["a"], i["n"]) for i in self.d["base"]["main"]])

    def test_missing_or_disliked_substitute_blocks_the_dish(self):
        self.d["avoid"] = ["milcheiweiss"]; a = self.d["articles"]
        own = self.app.act("article", {"name": "Ziegenkäse", "unit": "g", "pack": 200, "price": 3, "cat": a["milch"]["cat"], "milk": "laktosefrei"})["saved"]
        r = {"active": True, "items": [{"a": own, "n": 100}]}; self.assertFalse(planner.usable(self.d, r))
        self.app.act("article", dict(a[own], swap="veganer_feta", nutri=[])); self.assertTrue(planner.usable(self.d, r))
        self.assertEqual(planner.cooked(self.d, r["items"][0]), ("veganer_feta", 100))
        self.d["dislikes"] = ["veganer_feta"]; self.assertFalse(planner.usable(self.d, r))
        with self.assertRaises(app.Problem): self.app.act("article", dict(a[own], swap="gouda", nutri=[]))
        with self.assertRaises(app.Problem): self.app.act("article/delete", {"id": "haferdrink"})

    def test_members_store_intolerance_and_replan(self):
        rows = [dict(m) for m in self.d["members"]]; rows[0]["avoid"] = "laktose"
        s = self.app.act("members", {"members": rows, "avoid": ["milcheiweiss"], "plant_share": "50"})
        self.assertEqual((s["avoided"], s["avoid_known"]), (["laktose", "milcheiweiss"], True))
        for m in rows: m.pop("avoid")  # Handy mit alter Oberfläche
        self.assertEqual(self.app.act("members", {"members": rows})["avoided"], ["laktose", "milcheiweiss"])

    def test_shared_lunch_ideas_without_milk(self):
        self.d["avoid"] = ["milcheiweiss"]; a = self.d["articles"]
        text = {t for k in range(4) for t in planner._ideas(self.d, app.seed.LUNCHES, (dt.date(2027, 1, 4) + dt.timedelta(weeks=k)).isoformat(), 7, shared=True)}
        self.assertGreaterEqual(len(text), 5)
        for t, parts in app.seed.LUNCHES: self.assertEqual(t in text, not any(a[p]["milk"] in ("kuh", "laktosefrei") for p in parts), t)

    def test_unknown_or_unfit_milk_is_flagged(self):
        self.d["avoid"] = ["milcheiweiss"]; a = self.d["articles"]
        own = self.app.act("article", {"name": "Frischkäse", "unit": "g", "pack": 200, "price": 1, "cat": a["milch"]["cat"]})["saved"]
        self.assertEqual(a[own]["milk"], "pruefen")
        self.app.act("article", dict(a["haferdrink"], milk="kuh", swap="", nutri=[])); self.assertIsNone(planner.cooked(self.d, {"a": "milch", "n": 1}))
        self.d["avoid"] = ["laktose"]; rows = planner.shopping(self.d, [""] * 7, planner.portions(self.d, "2027-01-04"))["main"]
        self.assertTrue(next(r for r in rows if r["a"] == "aufschnitt")["check"])

    def test_unit_change_keeps_substitute_amount(self):
        a = self.d["articles"]; c = a["kaesescheiben"]; self.assertEqual(c["swap"]["ratio"], 200)
        self.app.act("article", dict(c, unit="g", pack=200, swap=c["swap"]["a"], nutri=[])); self.assertEqual(a["kaesescheiben"]["swap"]["ratio"], 1)
        self.app.act("article", dict(a["haferdrink"], unit="Stk", pack=1, swap="", nutri=[])); self.assertEqual(a["milch"]["swap"]["ratio"], 1 / 200)

    # ---------- Warm am Mittag, abends Brotzeit ----------

    def test_presence_follows_the_warm_meal(self):
        wk = (planner.target_week(dt.date.today()) + dt.timedelta(days=7)).isoformat(); everyone = [m["id"] for m in self.d["members"]]
        t = app.everyone_home(); t["noon"][1] = t["evening"][2] = everyone; self.app.create(wk); self.app.act("presence", {"week": wk, "presence": t})
        self.assertEqual([bool(x) for x in self.d["plans"][wk]["days"]], [True, True, False, True, True, True, True])
        self.app.act("warm", {"warm": "noon"}); v = self.app.view(wk)
        self.assertEqual([bool(x) for x in v["plan"]["days"]], [True, False, True, True, True, True, True])
        self.assertEqual((v["lunches"][2], v["factors"]["supper"][2]), ("Niemand da", 0)); self.assertNotEqual(v["lunches"][1], "Niemand da")
        self.app.create(wk, True); self.assertEqual(self.d["plans"][wk]["days"][1], "")

    def test_noon_plans_keep_rules(self):
        random.seed(1); self.d["settings"]["warm"] = "noon"
        for k in range(6):
            wk = (dt.date(2026, 12, 28) + dt.timedelta(weeks=k)).isoformat(); self.app.create(wk); v = self.app.view(wk)
            self.assertTrue(all(b["ok"] for b in v["balance"]), v["balance"]); self.assertLess(v["shopping"]["total"], 215)

    def test_update_keeps_warm_evening(self):
        wk = "2027-01-04"; self.app.create(wk); before = self.app.view(wk); del self.d["settings"]["warm"]; self.d["version"] = 4; self.app.store.save()
        neu = app.App(app.Store(self.dir)); self.assertEqual((neu.data["settings"]["warm"], neu.data["version"]), ("evening", app.DATA_VERSION)); self.assertEqual(neu.view(wk), before)

    def on(self, day):
        """So tun, als wäre heute ein anderer Tag."""
        class Day(dt.date):
            @classmethod
            def today(cls): return cls.fromisoformat(day)
        class Now(dt.datetime):
            @classmethod
            def now(cls, tz=None): return cls.fromisoformat(day + "T12:00")
        return unittest.mock.patch.object(app, "dt", types.SimpleNamespace(**{**vars(dt), "date": Day, "datetime": Now}))

    def settings(self, **change):
        return self.app.act("settings", {**self.d["settings"], **change, "mail": {**self.d["settings"]["mail"], "to": ""}})

    def test_warm_at_noon(self):
        random.seed(3); wk = "2027-01-04"; self.app.create(wk); days = list(self.d["plans"][wk]["days"]); self.assertEqual(self.app.view(wk)["shopping"]["supper"], [])
        self.assertEqual(self.app.act("warm", {"warm": "noon"})["settings"]["warm"], "noon")
        v = self.app.view(wk); self.assertEqual(v["plan"]["days"], days); self.assertEqual((v["warm"], v["people"]["rest"]), ("noon", [0] * 7))
        self.assertEqual((v["suppers"], v["lunches"]), ([None] * 7, ["Brotzeit"] * 7)); supper = v["shopping"]["supper"]; self.assertEqual([x["key"] for x in supper], ["s:brotzeit"])
        self.assertTrue(all(abs(x - 2 / 3) < 1e-9 for x in v["factors"]["with_rest"])); self.assertEqual([round(x, 9) for x in v["factors"]["full"]], [1] * 7)
        subject, text, page = mailer.plan_mail(self.d, wk); self.assertEqual(text.count("Brotzeit"), 1); self.assertNotIn("Mittags", page)
        self.settings(); self.assertEqual(self.d["settings"]["warm"], "noon")
        with self.assertRaises(app.Problem): self.app.act("warm", {"warm": "nachts"})
        self.app.act("warm", {"warm": "evening"}); self.assertEqual(self.app.view(wk)["shopping"]["supper"], [])

    def test_supper_amount(self):
        self.d["settings"]["warm"] = "noon"; wk = "2027-01-04"; self.app.create(wk); price = lambda: (self.app.view(wk)["shopping"]["supper"] or [{"price": 0}])[0]["price"]
        mean = price(); self.assertTrue(15 < mean < 40, mean); self.assertAlmostEqual(self.app.state()["supper"], mean, delta=1.5)
        total = self.app.view(wk)["shopping"]["total"]; self.app.act("supper", {"own": "30,5"}); self.assertEqual(price(), 30.5); self.assertAlmostEqual(self.app.view(wk)["shopping"]["total"], total - mean + 30.5, places=2)
        t = app.everyone_home(); t["evening"][2] = t["evening"][3] = [m["id"] for m in self.d["members"]]; self.app.act("presence", {"week": wk, "presence": t}); self.assertAlmostEqual(price(), 30.5 * 5 / 7, places=2)
        self.settings(); self.assertEqual(self.d["settings"]["supper_own"], 30.5); self.app.act("supper", {"own": "0"}); self.assertEqual(price(), 0)
        self.app.act("supper", {"own": ""}); self.assertAlmostEqual(price(), mean * 5 / 7, places=2)
        self.d["avoid"] = ["laktose", "milcheiweiss"]; self.assertGreater(price(), mean * 5 / 7)  # Ersatzprodukte kosten mehr
        self.d["dislikes"] = [i["a"] for o in planner.SUPPER_PARTS.values() for x in o for i in x["items"]]; self.assertEqual(price(), 0)
        with self.assertRaises(app.Problem): self.app.act("supper", {"own": "viel"})

    def test_switch_in_the_middle_of_a_week(self):
        before, wk = "2026-12-28", "2027-01-04"
        for w in (before, wk): self.app.create(w)
        seen = lambda w: {k: x for k, x in self.app.view(w).items() if k != "plan"}; past = seen(before)
        with self.on("2027-01-06"): self.app.act("warm", {"warm": "noon"})
        self.assertEqual(seen(before), past)  # Vergangenes bleibt, wie es war
        self.assertEqual([bool(x) for x in self.app.view(wk)["factors"]["supper"]], [False] * 2 + [True] * 5)
        with self.on("2027-01-06"): self.app.create(wk, True); self.assertEqual(self.d["plans"][wk]["supper_from"], 2); self.app.act("warm", {"warm": "evening"})
        self.assertEqual(seen(before), past); self.assertEqual(self.app.view(wk)["warm"], "evening")

    def test_update_from_0_3_5(self):
        self.d["settings"]["warm"] = "noon"; weeks = ["2026-12-28", "2027-01-04", "2027-01-11"]
        for w in weeks: self.app.create(w)
        self.d["plans"][weeks[1]].update(got={"main:milch": 8000}, supper=[None, {"sorts": {"belag": "Gouda und Salami"}, "own": True}, *[None] * 5]); self.d["recipes"]["r02"]["active"] = False; self.d["recipes"]["r01"]["name"] = "Omas Nudeln"
        for rid in app.seed.V7_RECIPES: del self.d["recipes"][rid]
        for k in app.new_in_7(): del self.d[k]
        for k in ("supper_own", "bulk", "ai"): del self.d["settings"][k]
        self.d["version"] = 6; self.app.store.save(); before = json.loads(json.dumps(self.d)); names = [[s["name"] for s in brotzeit.pick_suppers(self.d, w)] for w in weeks]; self.assertIn("Salami", names[1][1])
        with self.on("2027-01-06"): neu = app.App(app.Store(self.dir)); d = neu.data
        self.assertEqual([neu.view(w)["lunches"] for w in weeks], [*names[:2], ["Brotzeit"] * 7]); self.assertEqual([bool(neu.view(w)["shopping"]["supper"]) for w in weeks], [False, False, True])
        self.assertTrue(any("Salami" in r["name"] for r in neu.view(weeks[1])["shopping"]["main"]))
        self.assertEqual((d["ratings"]["r02"]["v"], list(d["ratings"])), ("schlecht", ["r02"])); self.assertEqual(d["recipes"]["r01"]["name"], "Omas Nudeln"); self.assertTrue(set(app.seed.V7_RECIPES) <= set(d["recipes"]))
        for k in ("members", "base", "fixed", "dislikes", "articles", "presence"): self.assertEqual(d[k], before[k])
        self.assertEqual({k: d["settings"][k] for k in before["settings"]}, before["settings"]); self.assertEqual([n.split("_")[-1] for n in neu.store.backup_names()], ["update.json"])
        with self.on("2027-01-06"): neu.act("backup/restore", {"data": json.dumps(before)}); self.assertEqual(neu.view(weeks[1])["lunches"], names[1])  # auch als alte Sicherung

    # ---------- Einkauf erledigt ----------

    def test_done_freezes_the_week(self):
        self.d["settings"]["warm"] = "noon"; random.seed(2); wk = "2027-01-04"
        with self.on("2027-01-05"):
            self.app.create(wk); self.assertTrue(self.app.act("plan/done", {"week": wk, "on": True})["plan"]["done"]); seen = lambda: (lambda v: (v["shopping"], v["plan"]["days"], v["balance"]))(self.app.view(wk)); before = json.dumps(seen())
            rid = self.d["plans"][wk]["days"][4]; self.app.act("rate", {"id": rid, "value": "schlecht"}); self.app.act("dislikes", {"articles": ["aepfel", "vollkornbrot"]}); self.app.act("supper", {"own": 99}); self.app.act("warm", {"warm": "evening"})
            for a in self.d["articles"].values(): a["price"] *= 2
            self.app.act("members", {"members": self.d["members"][:2], "avoid": ["laktose"]}); self.app.act("base", {"main": [], "mid": []}); self.app.act("fixed", {"fixed": []})
            self.assertEqual(json.dumps(seen()), before); json.dumps(self.app.state()); mailer.plan_mail(self.d, wk)
            self.assertNotIn("prices", json.dumps(self.app.view(wk)["plan"]))
            other = next(r for r in self.d["recipes"] if r not in self.d["plans"][wk]["days"]); self.assertEqual(self.app.act("plan/day", {"week": wk, "day": 4, "recipe": other})["plan"]["days"][4], other)  # von Hand geht alles
            self.assertEqual(self.app.act("plan/done", {"week": wk})["plan"]["done"], ""); self.assertNotEqual(json.dumps(seen()), before)

    def test_past_days_stay_when_planning_again(self):
        wk = "2027-01-04"
        with self.on("2027-01-07"):
            self.app.create(wk)
            for k in range(8):
                random.seed(k); old = list(self.d["plans"][wk]["days"]); self.app.create(wk, True); new = self.d["plans"][wk]["days"]; self.assertEqual(new[:3], old[:3]); self.assertEqual(len(set(new)), 7)

    # ---------- Einkäufe und Vorrat ----------

    def buy(self, **change):
        body = {"id": "abc123", "date": "2027-01-04", "shop": "Selgros", "kind": "vorrat", "weeks": 4, "total": "80,00", "items": [{"a": "haferflocken", "price": 9, "count": 1, "n": 5000}], "prices": True}
        return self.app.act("buy", {**body, **change})

    def test_stock_is_used_up_over_the_weeks(self):
        weeks = [(dt.date(2027, 1, 4) + dt.timedelta(weeks=k)).isoformat() for k in range(6)]; self.d["base"] = {"main": [{"a": "haferflocken", "n": 1500}], "mid": []}
        with self.on("2027-01-04"):
            for w in weeks: self.app.create(w); self.d["plans"][w]["days"] = [""] * 7
            need = lambda w: sum(r["amount"] for r in self.app.view(w)["shopping"]["main"] if r["a"] == "haferflocken"); took = lambda w: self.app.view(w)["shopping"]["used"].get("haferflocken", 0); bare = [self.app.view(w)["shopping"]["total"] for w in weeks]
            self.buy(); self.buy(); self.assertEqual((len(self.d["buys"]), len(self.d["stock"])), (1, 1))  # doppelt abgeschickt zählt einmal
            self.assertEqual([round(took(w)) for w in weeks], [1500, 1500, 1500, 500, 0, 0]); self.assertEqual([need(w) for w in weeks], [0, 0, 0, 1000, 1500, 1500])
            now = [self.app.view(w)["shopping"] for w in weeks]; self.assertEqual([s["shares"][0]["price"] if s["shares"] else 0 for s in now], [20, 20, 20, 20, 0, 0])
            self.assertEqual(now[4]["total"], bare[4]); self.assertAlmostEqual(self.app.state()["stock"][0]["weeks"], 3.3, delta=0.1); mailer.plan_mail(self.d, weeks[0])
        with self.on("2027-01-20"):  # zwei Wochen später: abgezogen wird genau einmal
            before = [self.app.view(w)["shopping"] for w in weeks]
            for _ in range(2): self.app.settle(app.dt.date.today())
            self.assertAlmostEqual(self.d["stock"][0]["n"], 2000); self.assertEqual([self.app.view(w)["shopping"] for w in weeks], before)
            self.app.act("stock", {"a": "haferflocken", "n": 1500}); self.assertEqual([round(took(w)) for w in weeks[2:5]], [1500, 0, 0]); self.assertEqual(round(took(weeks[0])), 1500)
            self.app.act("buy/delete", {"id": "abc123"}); self.assertEqual((self.d["stock"], self.d["buys"], took(weeks[2])), ([], [], 0))
        self.assertEqual(self.d["articles"]["haferflocken"]["bulk"]["pack"], 5000)

    def test_change_a_saved_buy(self):
        weeks = ["2027-01-04", "2027-01-11"]; a = self.d["articles"]; row = lambda aid, price, n, count=1: {"a": aid, "price": price, "n": n, "count": count}; stock = lambda: {x["a"]: round(x["n"]) for x in self.d["stock"]}
        self.d["base"] = {"main": [{"a": "haferflocken", "n": 1500}], "mid": []}
        with self.on("2027-01-04"):
            for w in weeks: self.app.create(w); self.d["plans"][w]["days"] = [""] * 7
            self.buy(items=[row("haferflocken", 9, 5000), row("reis", 9, 5000)]); self.buy(id="zweiter1", kind="woche", week=weeks[0], shop="Lidl", total=50, items=[row("butter", 2.2, 250)])
        with self.on("2027-01-12"):
            self.app.settle(app.dt.date.today()); self.assertEqual(stock(), {"haferflocken": 3500, "reis": 5000}); change = lambda **x: self.buy(edit=True, **x)
            change(total=90, weeks=2, items=[row("haferflocken", 10, 6000), row("reis", 9, 2000), row("nudeln", 5, 3000)]); self.assertEqual(stock(), {"haferflocken": 4500, "reis": 2000, "nudeln": 3000})
            self.assertEqual((len(self.d["buys"]), self.d["buys"][0]["from"], self.app.view(weeks[1])["shopping"]["shares"][0]["price"]), (2, weeks[0], 45)); self.assertEqual(a["haferflocken"]["bulk"]["pack"], 6000)
            change(items=[row("haferflocken", 10, 1000)]); self.assertEqual((stock(), "bulk" in a["reis"]), ({}, False))  # weniger, als schon verbraucht ist
            change(kind="woche", week=weeks[1]); self.assertEqual((stock(), self.app.view(weeks[1])["paid"], self.app.view(weeks[1])["shopping"]["shares"]), ({}, 80, []))
            self.assertIn("lidl", a["butter"]["quotes"]); change(id="zweiter1", kind="woche", week=weeks[0], shop="Penny", items=[row("butter", 2.3, 250)], date="2027-01-04"); self.assertEqual((a["butter"]["quotes"].get("lidl", {}).get("source"), a["butter"]["quotes"]["penny"]["price"]), (None, 2.3))
            before = json.dumps(self.d)
            for bad in ({"id": "gibtsnicht"}, {"total": "x"}, {"items": []}):
                with self.assertRaises(app.Problem): change(**bad)
            self.assertEqual(json.dumps(self.d), before)

    def test_mistyped_amount_can_be_corrected(self):
        weeks = ["2027-01-04", "2027-01-11"]; self.d["base"] = {"main": [{"a": "haferflocken", "n": 1500}], "mid": []}
        left = lambda: [round(x["n"]) for x in self.d["stock"]]; n = lambda x, **more: self.buy(edit=True, items=[{"a": "haferflocken", "price": 9, "n": x}], **more)
        with self.on(weeks[0]):
            for w in weeks: self.app.create(w); self.d["plans"][w]["days"] = [""] * 7
            self.buy()
        with self.on("2027-01-12"):
            self.app.settle(app.dt.date.today()); self.assertEqual(left(), [3500])
            n(500); n(500); n(1000); self.assertEqual(left(), []); n(5000); self.assertEqual((left(), "short" in self.d["buys"][0]), ([3500], False))
            n(5000, kind="woche", week=weeks[1]); self.assertEqual(left(), []); n(5000); self.assertEqual(left(), [3500])
            self.assertIn("bulk", self.d["articles"]["haferflocken"]); n(5000, prices=False); self.assertNotIn("bulk", self.d["articles"]["haferflocken"])

    def test_newer_prices_survive_a_late_change(self):
        with self.on("2027-01-05"):
            self.buy(); self.app.act("bulk/price", {"id": "haferflocken", "price": 11, "pack": 5000}); self.buy(edit=True, items=[{"a": "haferflocken", "price": 8, "n": 5000}]); self.assertEqual(self.d["articles"]["haferflocken"]["bulk"]["price"], 11)

    def test_question_after_a_weekly_buy(self):
        with self.on("2027-01-05"):
            wk = "2027-01-04"; ask = lambda **x: self.buy(**{"kind": "woche", "week": wk, **x})["ask_done"]; self.assertEqual(ask(id="ohneplan"), ""); self.app.create(wk); self.assertEqual(ask(id="erster12"), wk); self.assertEqual(ask(id="erster12", edit=True), "")
            self.assertEqual(self.buy(id="vorrat12")["ask_done"], ""); self.app.create("2026-12-28"); self.assertEqual(ask(id="alt12345", week="2026-12-28"), ""); self.app.act("plan/done", {"week": wk, "on": True}); self.assertEqual(ask(id="zweiter1"), "")

    def test_stock_starts_next_week_when_already_bought(self):
        with self.on("2027-01-05"):
            self.app.create("2027-01-04"); self.app.act("plan/done", {"week": "2027-01-04", "on": True}); before = self.app.view("2027-01-04")["shopping"]
            self.buy(); self.assertEqual(self.d["buys"][0]["from"], "2027-01-11"); self.assertEqual(self.app.view("2027-01-04")["shopping"], before)

    def test_buys_are_counted_and_teach_prices(self):
        with self.on("2027-01-05"):
            self.app.create("2027-01-04"); a = self.d["articles"]; guide = a["butter"]["guide"] * a["butter"]["pack"]
            s = self.buy(shop="Lidl", kind="woche", week="2027-01-04", total=123.45, items=[{"a": "butter", "name": "BUTTER", "price": round(guide * 1.2 * 2, 2), "count": 2, "n": a["butter"]["pack"] * 2}, {"a": "", "name": "PFAND", "price": "0,25"}, {"a": "milch", "price": 1, "n": 1e6}])
            self.assertEqual(self.app.view("2027-01-04")["paid"], 123.45); self.assertEqual((s["months"][0]["shops"], s["months"][0]["total"]), ({"Lidl": 123.45}, 123.45)); self.assertEqual(s["stock"], [])
            self.assertAlmostEqual(a["butter"]["quotes"]["lidl"]["price"], guide * 1.2, places=2); self.assertNotEqual(a["milch"]["quotes"].get("lidl", {}).get("pack"), 1e6)  # unmögliche Menge
            for bad in ({"date": "gestern"}, {"date": "2020-01-01"}, {"total": "x"}, {"shop": ""}, {"kind": "?"}, {"items": []}, {"items": [{"a": "gibtsnicht", "price": 1}]}, {"kind": "woche", "week": "2027-01-05"}):
                with self.assertRaises(app.Problem): self.buy(id="neu12345", **bad)
            self.assertEqual(len(self.d["buys"]), 1)

    def test_bulk_comparison(self):
        with self.on("2027-01-05"):
            self.app.create("2027-01-04"); a = self.d["articles"]; self.assertEqual(self.app.state()["bulk_rows"], []); self.app.act("bulk", {"on": True, "name": "Großmarkt"}); row = lambda i: next(r for r in self.app.state()["bulk_rows"] if r["a"] == i)
            unit = a["haferflocken"]["price"] / a["haferflocken"]["pack"]; put = lambda i, price, pack, tax=0: self.app.act("bulk/price", {"id": i, "price": price, "pack": pack, "tax": tax})
            put("haferflocken", round(unit * 5000 * 0.7, 2), 5000); r = row("haferflocken"); self.assertEqual(r["verdict"], "lohnt"); self.assertAlmostEqual(r["bulk"] / r["normal"], 0.7, places=1)
            put("haferflocken", unit * 5000 * 1.3, 5000); self.assertEqual(row("haferflocken")["verdict"], "teurer"); put("haferflocken", unit * 1e6 * 0.5 if unit * 1e6 < 9000 else 4000, 1e6); self.assertEqual(row("haferflocken")["verdict"], "zu_gross")
            put("milch", 10, 12000, 7); self.assertEqual(a["milch"]["bulk"]["price"], 10.7); put("milch", "", 1); self.assertNotIn("bulk", a["milch"]); self.app.act("article", {**a["haferflocken"], "price": 2}); self.assertIn("bulk", a["haferflocken"])

    # ---------- Bewertungen und KI ----------

    def test_ratings_steer_the_plans(self):
        random.seed(5); r = self.d["recipes"]; good, bad = [i for i in r if r[i]["kind"] == "veg" and not r[i]["months"]][:2]; self.app.act("rate", {"id": good, "value": "gut"}); self.app.act("rate", {"id": bad, "value": "schlecht"})
        self.assertFalse(r[bad]["active"]); seen = []
        for k in range(16): seen += self.app.create((dt.date(2027, 1, 4) + dt.timedelta(weeks=k)).isoformat())["days"]
        self.assertNotIn(bad, seen); self.assertGreaterEqual(seen.count(good), 2); self.app.act("rate", {"id": bad, "value": "ok"}); self.assertTrue(r[bad]["active"]); self.app.act("rate", {"id": bad, "value": ""}); self.assertNotIn(bad, self.d["ratings"])
        for body in ({"id": "nix", "value": "gut"}, {"id": good, "value": "super"}):
            with self.assertRaises(app.Problem): self.app.act("rate", body)

    def test_eaten_counts_past_days_only(self):
        with self.on("2027-01-07"):
            wk = "2027-01-04"; days = self.app.create(wk)["days"]; self.assertEqual(set(self.app.state()["eaten"]), set(days[:3])); self.assertEqual(set(self.app.act("plan/missed", {"week": wk, "day": 1, "on": True})["eaten"]), {days[0], days[2]})
            self.assertEqual(len(self.app.act("plan/missed", {"week": wk, "day": 1})["eaten"]), 3)

    def fake_ai(self, answer, usage=(2000, 1000)):
        self.app.store.set_key("sk-ant-geheim-1234567890"); calls = []
        def ask(key, model, system, content, schema, tokens):
            calls.append((key, model, content)); result = answer if isinstance(answer, dict) else answer.pop(0)
            if isinstance(result, Exception): raise result
            return json.loads(json.dumps(result)), usage
        patch = unittest.mock.patch.object(ki, "ask", ask); patch.start(); self.addCleanup(patch.stop); return calls

    def test_receipt_is_only_read(self):
        photo = "data:image/jpeg;base64,/9j/AAAA"; row = lambda **x: {"text": "X", "price": 1, "count": 1, "amount": 0, "article": "", "new_name": "", "new_unit": "g", "new_pack": 0, "new_category": "Vorratsregal", **x}
        with self.assertRaisesRegex(app.Problem, "API-Schlüssel"): self.app.act("ai/receipt", {"images": [photo]})
        calls = self.fake_ai({"readable": True, "shop": "LIDL", "date": "2099-01-01", "total": 10.5, "items": [row(text="H-MILCH", article="milch", count=2, price=2.1), row(article="erfunden"), row(article="milch", amount=3000)]})
        before = {k: json.dumps(self.d[k]) for k in ("buys", "stock", "articles")}; r = self.app.act("ai/receipt", {"images": [photo]}); pack = self.d["articles"]["milch"]["pack"]
        self.assertEqual([(i["a"], i["n"], i["guess"]) for i in r["items"]], [("milch", 2 * pack, True), ("", 0, False), ("milch", 3000, False)]); self.assertEqual((r["date"], r["sum"]), (dt.date.today().isoformat(), 4.1))
        self.assertEqual({k: json.dumps(self.d[k]) for k in before}, before); self.assertNotIn("Person 1", str(calls))
        for bad in ([], ["data:image/svg+xml;base64,AAAA"], ["http://x"]):
            with self.assertRaises(app.Problem): self.app.act("ai/receipt", {"images": bad})

    def receipt(self, shop, *items):
        """Bon mit den angegebenen Positionen auslesen lassen."""
        base = {"price": 2, "count": 1, "amount": 0, "article": "", "new_name": "", "new_unit": "g", "new_pack": 0, "new_category": "Vorratsregal"}
        calls = self.fake_ai({"readable": True, "shop": shop, "date": "2027-01-05", "total": 5, "items": [{**base, **x} for x in items]}); return self.app.act("ai/receipt", {"images": ["data:image/png;base64,AAAA"]}), calls

    def test_abbreviations_are_learned_per_shop(self):
        with self.on("2027-01-05"):
            week = {"kind": "woche", "week": "2027-01-04", "shop": "Rewe", "prices": False}
            self.buy(id="bon12345", items=[{"a": "vollkornbrot", "name": "VITAL + PRO", "price": 3.78, "count": 2, "n": 2}, {"a": "bananen", "name": "BANANE BW", "price": 3.6, "n": 1810}, {"a": "", "name": "TRAGETASCHE", "price": 0.5, "skip": True}, {"a": "", "name": "XYZ", "price": 1}, {"a": "butter", "price": 2, "n": 250}], **week)
            self.assertEqual({x["text"]: x["a"] for x in self.app.state()["names"]}, {"VITAL + PRO": "vollkornbrot", "BANANE BW": "bananen", "TRAGETASCHE": ""})
            r, calls = self.receipt("REWE City Musterstadt", {"text": "Vital+Pro", "count": 3, "article": "toast", "amount": 9}, {"text": "BANANE BW"}, {"text": "TRAGETASCHE", "new_name": "Tasche", "new_unit": "Stk", "new_pack": 1})
            self.assertEqual([(i["a"], i["n"], i["guess"], i["new"]) for i in r["items"]], [("vollkornbrot", 3, False, None), ("bananen", 1810, True, None), ("", 0, False, None)]); self.assertIn("Rewe | VITAL + PRO | vollkornbrot", str(calls)); self.assertIn("Rewe | TRAGETASCHE | kein Artikel", str(calls))
            self.assertEqual(self.receipt("Lidl", {"text": "VITAL PRO"})[0]["items"][0]["a"], "")  # gilt nur für dieses Geschäft
            self.buy(id="bon12345", edit=True, items=[{"a": "toast", "name": "VITAL + PRO", "price": 3.78, "count": 2, "n": 2}, {"a": "", "name": "BANANE BW", "price": 3.6}], **week); names = {x["text"]: x["a"] for x in self.app.state()["names"]}; self.assertEqual(names, {"VITAL + PRO": "toast", "TRAGETASCHE": ""})
            self.app.act("backup/restore", {"data": json.dumps(self.app.data)}); self.app.act("names/delete", {"shop": "rewe", "key": "TRAGETASCHE"}); self.assertEqual(len(self.app.state()["names"]), 1); self.app.act("names/delete", {"shop": "x", "key": "y"})

    def test_abbreviation_can_be_reassigned(self):
        with self.on("2027-01-05"):
            self.buy(kind="woche", week="2027-01-04", shop="Rewe", items=[{"a": "vollkornbrot", "name": "VITAL + PRO", "price": 3.78, "count": 2, "n": 2}])
            before, name = json.dumps(self.d["buys"]), {"shop": "rewe", "key": "VITAL PRO"}
            self.assertEqual(self.app.act("names/set", {**name, "a": "toast"})["names"][0]["a"], "toast"); self.assertEqual(json.dumps(self.d["buys"]), before)
            row = self.receipt("Rewe", {"text": "VITAL + PRO", "article": "vollkornbrot"})[0]["items"][0]
            self.assertEqual((row["a"], row["n"], row["guess"]), ("toast", self.d["articles"]["toast"]["pack"], True))  # die Packung des alten Artikels gilt nicht mehr
            self.app.act("names/set", {**name, "a": ""}); self.assertEqual(self.receipt("Rewe", {"text": "VITAL + PRO", "article": "toast"})[0]["items"][0]["a"], "")
            for bad in ({**name, "a": "gibtsnicht"}, {"shop": "rewe", "key": "X", "a": "toast"}, {"shop": "x", "key": "VITAL PRO", "a": "toast"}):
                with self.assertRaises(app.Problem): self.app.act("names/set", bad)

    def test_price_history_from_receipts(self):
        self.assertEqual(self.app.price_history(), {}); guide = self.d["articles"]["reis"]["guide"]
        with self.on("2027-01-05"):
            row = lambda n, by, count=1: {"a": "reis", "name": "REIS", "price": round(n * guide * by, 2), "count": count, "n": n}
            for bid, date, shop, items in (("neu1", "2027-01-04", "REWE City", [row(2000, 1.2, 2)]), ("alt1", "2026-11-02", "Rewe", [row(1000, 1), row(1000, 1)]),
                                           ("lidl", "2026-12-01", "Lidl", [row(1000, 0.8), row(1000, 90), {"a": "", "name": "TASCHE", "price": 1}, {"a": "milch", "price": 1, "n": 0}])):
                self.buy(id=bid, date=date, shop=shop, kind="woche", week="2027-01-04", items=items)
            found = self.app.price_history(); self.assertEqual(list(found), ["reis"])  # ohne Menge kein Preis je Kilo
            self.assertEqual([(x["shop"], x["label"], x["date"], x["pack"]) for x in found["reis"]], [("rewe", "Rewe", "2026-11-02", 1000), ("lidl", "Lidl", "2026-12-01", 1000), ("rewe", "REWE City", "2027-01-04", 1000)])
            for x, by in zip(found["reis"], (1, 0.8, 1.2)): self.assertAlmostEqual(x["unit"] / guide, by, places=1)  # die falsch gelesene Zeile fehlt
            self.app.act("buy/delete", {"id": "lidl"}); self.assertEqual(len(self.app.price_history()["reis"]), 2)

    def test_late_change_keeps_corrected_abbreviations(self):
        with self.on("2027-01-05"):
            row = lambda aid, name="VITAL + PRO": {"a": aid, "name": name, "price": 2, "n": 1}; week = {"kind": "woche", "week": "2027-01-04", "shop": "Rewe"}; names = lambda: {x["text"]: x["a"] for x in self.app.state()["names"]}
            first = [row("toast"), row("", "XYZ")]; self.buy(id="erster12", items=first, **week); self.buy(id="zweiter1", items=[row("vollkornbrot"), row("butter", "XYZ")], **week); right = {"VITAL + PRO": "vollkornbrot", "XYZ": "butter"}; self.assertEqual(names(), right)
            self.buy(id="erster12", edit=True, total=5, items=first, **week); self.assertEqual(names(), right); self.buy(id="erster12", edit=True, items=[row("wraps"), first[1]], **week); self.assertEqual(names(), {**right, "VITAL + PRO": "wraps"})

    def test_new_article_from_a_receipt(self):
        with self.on("2027-01-05"):
            r, _ = self.receipt("Rewe", {"text": "KOKOSFETT PLATTE", "price": 14.34, "count": 6, "new_name": "Kokosfett", "new_pack": 250}, {"text": "BUTTER X", "new_name": "butter", "new_pack": 250}); item = r["items"][0]
            self.assertEqual((item["new"], item["n"], item["guess"]), ({"name": "Kokosfett", "unit": "g", "pack": 250, "cat": "Vorratsregal"}, 1500, True)); self.assertEqual((r["items"][1]["a"], r["items"][1]["new"]), ("butter", None)); count = len(self.d["articles"])
            send = lambda **x: self.buy(**{"id": "bon12345", "kind": "woche", "week": "2027-01-04", "shop": "Rewe", "items": [{**item, "n": 0}, {**item, "name": "KOKOSF.", "n": 0}], **x})
            for bad in ({"total": "x"}, {"items": [{**item, "new": {**item["new"], "unit": "Pfund"}}]}, {"items": [{**item, "new": {**item["new"], "name": ""}}]}, {"week": "2027-01-05"}):
                with self.assertRaises(app.Problem): send(**bad)
            self.assertEqual((len(self.d["articles"]), self.d["names"]), (count, {})); s = send(); new = next(a for a in self.d["articles"].values() if a["name"] == "Kokosfett"); self.assertEqual(len(self.d["articles"]), count + 1)
            self.assertEqual((new["price"], new["milk"], new["quotes"]["rewe"]["pack"]), (2.39, "pruefen", 250)); self.assertEqual([(i["a"], i["count"], i["n"]) for i in s["buys"][0]["items"]], [(new["id"], 6, 1500)] * 2); self.assertEqual(self.receipt("Rewe", {"text": "KOKOSFETT PLATTE", "count": 2})[0]["items"][0]["n"], 500)
            self.app.act("article", {**new, "unit": "Stk", "pack": 1, "swap": "", "nutri": []}); self.assertEqual({x["n"] for x in self.d["names"]["rewe"].values()}, {0}); self.app.act("article/delete", {"id": new["id"]}); self.assertEqual(self.d["names"], {}); self.app.act("backup/restore", {"data": json.dumps(self.app.data)})

    def test_update_from_0_4_1(self):
        with self.on("2027-01-05"):
            for rid in app.seed.V8_RECIPES: del self.d["recipes"][rid]
            for aid in app.seed.V8_ARTICLES: del self.d["articles"][aid]
            self.app.create("2027-01-04"); self.buy(id="bon12345", kind="woche", week="2027-01-04", shop="Rewe", items=[{"a": "bananen", "name": "BANANE REWE BW", "price": 3.6, "n": 1810}, {"a": "", "name": "KOKOSFETT PLATTE", "price": 14.34, "count": 6}])
            self.app.act("rate", {"id": "r10", "value": "gut"}); self.app.act("ai/topup", {"usd": 5}); self.app.store.set_key("sk-ant-geheim-1234567890"); del self.d["names"]; self.d["version"] = 7
            self.app.store.save(); before = json.loads(json.dumps(self.d)); view = self.app.view("2027-01-04"); neu = app.App(app.Store(self.dir)); d = neu.data
            for k in ("plans", "buys", "stock", "ratings", "ai", "settings", "members", "base"): self.assertEqual(d[k], before[k])
            self.assertEqual({k: d["recipes"][k] for k in before["recipes"]}, before["recipes"]); self.assertEqual(neu.view("2027-01-04"), view); self.assertEqual([(x["label"], x["text"], x["a"]) for x in neu.state()["names"]], [("Rewe", "BANANE REWE BW", "bananen")])
            self.assertTrue(neu.store.key()); self.assertEqual([n.split("_")[-1] for n in neu.store.backup_names()], ["update.json"]); neu.act("backup/restore", {"data": json.dumps(before)}); self.assertIn("rewe", neu.data["names"])

    def test_costs_and_credit(self):
        self.assertAlmostEqual(ki.cost("claude-haiku-5-5", (10_000, 2_000)), 0.002); self.assertAlmostEqual(ki.cost("claude-haiku-5-5", (200_000, 1_000)), 0.1025); self.assertAlmostEqual(ki.cost("claude-sonnet-5-6", (10_000, 2_000)), 0.04)
        self.fake_ai([{"readable": False, "items": []}, ki.KiError("kaputt", (1_000_000, 0)), ki.KiError("offline")]); self.assertIsNone(self.app.state()["ai"]["left"]); self.app.act("ai/topup", {"usd": "5"})
        for _ in range(3):
            with self.assertRaises(app.Problem): self.app.act("ai/receipt", {"images": ["data:image/png;base64,AAAA"]})
        ai = self.app.state()["ai"]; self.assertEqual(len(ai["calls"]), 2); self.assertAlmostEqual(ai["spent"], 0.5007); self.assertAlmostEqual(ai["left"], 5 - 0.5007); old = self.app.store.read_backup(self.app.store.backup("hand")).decode()
        ai = self.app.act("ai/topup", {"usd": "3,2", "exact": True})["ai"]; self.assertAlmostEqual(ai["left"], 3.2); self.assertAlmostEqual(ai["spent"], 0.5007)
        self.assertAlmostEqual(self.app.act("backup/restore", {"data": old})["ai"]["left"], 3.2)  # eine alte Sicherung bringt kein Guthaben zurück

    def test_key_stays_in_its_file(self):
        body = {"key": "sk-ant-api03-streng_geheim-1", "model": "claude-haiku-5-5", "auto": True}
        with unittest.mock.patch.object(ki, "check_key", side_effect=ki.KiError("falsch")), self.assertRaises(app.Problem): self.app.act("ai/key", body)
        self.assertEqual(self.app.store.key(), "")
        with unittest.mock.patch.object(ki, "check_key"): s = self.app.act("ai/key", body)
        self.assertTrue(s["settings"]["ai"]["has_key"]); file = self.dir / "ki-schluessel"; self.assertEqual(file.stat().st_mode & 0o777, 0o600); self.app.act("backup/create", {})
        self.assertNotIn("streng_geheim", json.dumps(self.app.state()) + "".join(p.read_text("utf-8") for p in self.dir.rglob("*") if p.is_file() and p != file))
        for bad in ({"key": "abc"}, {"key": "sk-ant-admin01-abcdefghijk"}, {"model": "gpt"}):
            with self.assertRaises(app.Problem): self.app.act("ai/key", {**body, **bad})
        self.app.act("ai/key", {**body, "key": "", "remove": True}); self.assertFalse(file.exists())

    def test_monthly_report_and_proposals(self):
        dish = lambda name, *rows, **x: {"name": name, "kind": "veg", "side": "Reis", "minutes": 25, "items": [{"article": a, "amount": n, "optional": False} for a, n in rows], "steps": "Kochen.", "why": "Weil.", **x}
        ok = (("reis", 400), ("moehren", 600)); known = next(iter(self.d["recipes"].values()))["name"]; self.d["dislikes"] = ["paprika"]
        calls = self.fake_ai({"summary": "Alles gut.", "dishes": [dish("Karottenreis", *ok), dish("Zweites", *ok), dish("Falsch", ("einhorn", 1), ("reis", 1)), dish(known, *ok), dish("Paprikareis", ("reis", 400), ("paprika", 2)), dish("Riesig", ("reis", 99999), ("moehren", 5))]})
        with self.assertRaisesRegex(app.Problem, "mindestens 3"): self.app.act("ai/report", {})
        for rid, v in zip(list(self.d["recipes"])[:3], app.RATINGS): self.app.act("rate", {"id": rid, "value": v})
        s = self.app.act("ai/report", {}); p = s["insights"]["proposals"]; self.assertEqual([x["recipe"]["name"] for x in p], ["Karottenreis", "Zweites"]); self.assertGreater(p[0]["nutrition"]["adult"][0], 200); count = len(self.d["recipes"])
        self.assertEqual([i["n"] for i in p[0]["recipe"]["items"]], [630, 945]); self.assertNotIn("Person 1", calls[-1][2]); self.assertNotIn("kleinkind", calls[-1][2])
        self.app.act("proposal", {"id": p[1]["id"]}); self.assertEqual((self.d["insights"]["rejected"], len(self.d["recipes"])), (["Zweites"], count)); s = self.app.act("proposal", {"id": p[0]["id"], "accept": True}); self.assertEqual(len(self.d["recipes"]), count + 1); self.assertEqual(s["insights"]["proposals"], [])
        self.app.act("ai/report", {}); self.assertEqual(self.d["insights"]["proposals"], [])  # beides nicht noch einmal
        self.app.act("backup/restore", {"data": json.dumps(self.app.data)})

    def test_report_runs_once_a_month(self):
        calls = self.fake_ai([ki.KiError("weg"), {"summary": "Gut.", "dishes": []}, {"summary": "Gut.", "dishes": []}]); now = dt.datetime(2027, 2, 1, 7); hours = lambda n: now + dt.timedelta(hours=n)
        self.app.ai_tick(now); self.assertEqual(len(calls), 0)
        for rid in list(self.d["recipes"])[:3]: self.app.act("rate", {"id": rid, "value": "gut"})
        self.app.ai_tick(hours(-4)); self.assertEqual(len(calls), 0); self.app.ai_tick(now); self.app.ai_tick(hours(1)); self.assertEqual((len(calls), self.d["insights"]["error"]), (1, "weg"))
        self.app.ai_tick(hours(24)); self.app.ai_tick(hours(48)); self.assertEqual((len(calls), self.d["insights"]["error"]), (2, "")); self.app.ai_tick(dt.datetime(2027, 3, 1, 8)); self.assertEqual(len(calls), 3)
        self.d["settings"]["ai"]["auto"] = False; self.app.ai_tick(dt.datetime(2027, 4, 1, 8)); self.assertEqual(len(calls), 3)

    def test_requests_over_the_real_sdk(self):
        try: import anthropic
        except ImportError: self.skipTest("Paket anthropic fehlt")
        seen, answers = [], []
        class Fake(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                size = int(self.headers.get("Content-Length") or 0); seen.append((self.path, self.headers.get("Authorization"), json.loads(self.rfile.read(size) or b"{}"))); status, body = answers.pop(0); raw = json.dumps(body).encode()
                self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
            do_GET = do_POST
            def log_message(self, *a): pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=server.serve_forever, daemon=True).start(); self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        reply = lambda text, stop="end_turn": (200, {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "content": [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": text}], "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 20}})
        error = lambda status, kind, text: (status, {"type": "error", "error": {"type": kind, "message": text}})
        with unittest.mock.patch.dict(os.environ, {"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}), unittest.mock.patch("builtins.print"):
            read = lambda: ki.read_receipt("sk-ant-x", "claude-haiku-5-5", [("image/jpeg", "AAAA")], [{"id": "milch", "name": "Milch", "unit": "ml", "pack": 1000}])
            answers.append(reply('{"readable": false}')); self.assertEqual(read(), ({"readable": False}, (100, 20))); path, key, body = seen[0]
            self.assertEqual((path, key, body["model"], body["output_config"]["format"]["type"], body["messages"][0]["content"][0]["type"]), ("/v1/messages", "Bearer sk-ant-x", "claude-haiku-5-5", "json_schema", "image")); self.assertNotIn("temperature", body)
            for answer, text, usage in ((reply("{", "max_tokens"), "zu lang", (100, 20)), (reply("", "refusal"), "brauchbare", (100, 20)), (reply("kein JSON"), "lesbar", (100, 20)), (error(401, "authentication_error", "invalid"), "API-Schlüssel nicht", None), (error(400, "invalid_request_error", "Your credit balance is too low"), "aufgebraucht", None), (error(404, "not_found_error", "model"), "Fehler 404", None)):
                answers.append(answer)
                with self.assertRaisesRegex(ki.KiError, text) as e: read()
                self.assertEqual(e.exception.usage, usage)
            answers.append((200, {"id": "claude-haiku-5-5", "type": "model", "display_name": "x", "created_at": "2026-01-01T00:00:00Z"})); ki.check_key("sk-ant-x", "claude-haiku-5-5")
        self.assertEqual(seen[-1][0], "/v1/models/claude-haiku-5-5")

    # ---------- Abwechslung ----------

    def test_nothing_repeats_within_a_week(self):
        random.seed(8); self.d["settings"]["warm"] = "noon"; self.d["avoid"] = ["laktose", "milcheiweiss"]; seen = lambda days: planner.repeats([planner.traits(self.d, self.d["recipes"][r], 1) for r in days])[0]
        for k in range(8):
            wk = (dt.date(2027, 1, 4) + dt.timedelta(weeks=k)).isoformat(); days = self.app.create(wk)["days"]; self.assertEqual(seen(days), 0, [self.d["recipes"][r]["name"] for r in days])
            self.assertLessEqual(self.app.view(wk)["shopping"]["total"], 200)
        by_name = {r["name"]: r["id"] for r in self.d["recipes"].values()}; two = [by_name["Mildes Gemüse-Curry mit Kichererbsen und Reis"], by_name["Nudeln mit Tomaten-Kichererbsen-Soße"], by_name["Gebratener Gemüsereis mit Ei"]]; self.assertGreaterEqual(seen(two), 2)
        # Mitten in der Woche neu geplant, richtet sich der Rest nach den Tagen, die schon vorbei sind.
        with self.on("2027-01-07"):
            old = [by_name["Thunfisch-Nudeln mit Tomaten und Mais"], by_name["Rote-Linsen-Suppe mit Möhren und Brot"], by_name["Mildes Gemüse-Curry mit Kichererbsen und Reis"]]; self.d["plans"]["2027-01-04"]["days"][:3] = old; days = self.app.create("2027-01-04", True)["days"]; self.assertEqual((days[:3], seen(days)), (old, seen(old)), [self.d["recipes"][r]["name"] for r in days])

    def test_variety_over_months(self):
        random.seed(4); tuna = {r["id"] for r in self.d["recipes"].values() if planner.has(r, {"thunfisch"})}; seen, last = set(), None
        for k in range(16):
            wk = (dt.date(2027, 1, 4) + dt.timedelta(weeks=k)).isoformat(); days = self.app.create(wk)["days"]; seen |= set(days)
            if tuna & set(days):
                self.assertTrue(last is None or k - last >= planner.RARE_WEEKS, (last, k)); last = k
        self.assertGreater(len(seen), 45)

    # ---------- Sicherung ----------

    def test_done_week_keeps_its_stock(self):
        random.seed(2); self.d["settings"]["warm"] = "noon"; this = planner.monday_of(dt.date.today()); wk, after = ((this + dt.timedelta(weeks=k)).isoformat() for k in (1, 2))
        self.app.create(wk); self.app.create(after); before = self.app.act("plan/done", {"week": wk, "on": True})["shopping"]
        buy = {"id": "abcd1", "kind": "vorrat", "date": dt.date.today().isoformat(), "shop": "Selgros", "total": 20, "weeks": 4, "items": [{"a": "zwiebeln", "price": 5, "n": 20000}]}
        self.assertEqual(self.app.act("buy", buy)["buys"][0]["from"], after)  # nicht in der Woche, die schon eingekauft ist
        self.assertEqual(self.app.view(wk)["shopping"], before); self.assertTrue(self.app.view(after)["shopping"]["stocked"])
        self.app.act("stock", {"a": "zwiebeln", "n": 100}); self.assertEqual(self.app.view(wk)["shopping"], before)

    def test_undo_done_catches_up(self):
        random.seed(3); wk = (planner.monday_of(dt.date.today()) + dt.timedelta(weeks=1)).isoformat(); self.app.create(wk); self.app.act("plan/done", {"week": wk, "on": True})
        bad = self.d["plans"][wk]["days"][2]; self.app.act("rate", {"id": bad, "value": "schlecht"}); self.app.act("warm", {"warm": "noon"})
        self.assertIn(bad, self.d["plans"][wk]["days"]); self.assertEqual(self.app.view(wk)["warm"], "evening")
        v = self.app.act("plan/done", {"week": wk, "on": False}); self.assertNotIn(bad, v["plan"]["days"]); self.assertEqual(v["warm"], "noon"); self.assertTrue(v["shopping"]["supper"])

    def test_backup_and_restore(self):
        wk = "2027-01-04"; self.app.create(wk); self.app.act("plan/check", {"week": wk, "key": "main:milch", "on": True, "amount": 8000}); self.app.store.set_password("geheim")
        self.d["settings"]["mail"]["host"] = "alt.example"; before = json.loads(json.dumps(self.d)); name = self.app.act("backup/create", {})["backups"][0]["name"]
        self.assertNotIn("geheim", self.app.store.read_backup(name).decode())
        self.app.act("dislikes", {"articles": ["paprika"]}); self.d["settings"]["mail"]["host"] = "neu.example"; self.d["auto_state"] = {"done": "2027-01-03"}; self.app.create(wk, True)
        s = self.app.act("backup/restore", {"name": name}); d = self.app.data
        self.assertEqual((s["dislikes"], d["plans"], d["recipes"]), ([], before["plans"], before["recipes"])); self.assertEqual(d["settings"]["mail"]["host"], "neu.example"); self.assertEqual(d["auto_state"], {"done": "2027-01-03"})
        self.assertEqual(app.Store(self.dir).data["dislikes"], [])
        undo = next(b["name"] for b in s["backups"] if b["kind"] == "Vor dem Zurückholen"); self.assertEqual(self.app.act("backup/restore", {"name": undo})["dislikes"], ["paprika"])

    def test_restore_from_file_and_old_version(self):
        raw = (Path(__file__).parent / "testdaten" / "version1.json").read_text("utf-8"); self.app.act("backup/restore", {"data": raw})
        self.assertEqual(self.app.data["version"], app.DATA_VERSION); self.assertIn("mehl", self.app.data["articles"]); self.assertFalse(self.app.data["settings"]["mail"]["on"])

    def test_bad_backup_changes_nothing(self):
        self.app.create("2027-01-04"); before = json.dumps(self.app.data); broken = json.loads(before); broken["plans"]["2027-01-04"]["days"] = 5
        newer = dict(json.loads(before), version=99)
        for data in ("", "[]", "{}", json.dumps(broken), json.dumps(newer), json.dumps(dict(newer, version="x"))):
            with self.assertRaises(app.Problem): self.app.act("backup/restore", {"data": data})
            self.assertEqual(json.dumps(self.app.data), before)
        def without(change): x = json.loads(before); change(x); return json.dumps(x)
        for change in (lambda x: x["articles"]["milch"].pop("quotes"), lambda x: x["recipes"]["r01"].pop("minutes"), lambda x: x["settings"]["auto"].update(time="acht"), lambda x: x["settings"].update(auto=3)):
            with self.assertRaises(app.Problem): self.app.act("backup/restore", {"data": without(change)})
            self.assertEqual(json.dumps(self.app.data), before)
        for name in ("../wochenplan.json", "../mail-passwort", "2027-01-01_000000_tag.json", "", "None"):
            with self.assertRaises(app.Problem): self.app.act("backup/restore", {"name": name})

    def test_restore_fills_missing_settings(self):
        x = json.loads(json.dumps(self.d)); del x["settings"]["auto"], x["settings"]["markets"], x["settings"]["mail"]["port"], x["price_state"]
        self.app.act("backup/restore", {"data": json.dumps(x)}); s = self.app.data["settings"]
        self.assertEqual((s["auto"], s["markets"], s["mail"]["port"], self.app.data["price_state"]), (app.default_settings()["auto"], list(app.preise.MARKETS), 587, {})); self.app.tick(dt.datetime(2027, 1, 3, 9))

    def test_daily_backups_are_thinned_out(self):
        start = dt.datetime(2027, 1, 1, 0, 5)
        for k in range(120):
            for h in (0, 5): self.app.backup_tick(start + dt.timedelta(days=k, hours=h))
        days = [dt.date.fromisoformat(n[:10]) for n in self.app.store.backup_names()]; last = start.date() + dt.timedelta(days=119)
        self.assertEqual(days[:14], [last - dt.timedelta(days=k) for k in range(14)]); self.assertEqual(len(days), 22); self.assertLess(days[-1], last - dt.timedelta(days=60))
        for k in range(8): self.app.store.backup("hand", start + dt.timedelta(minutes=k))
        self.assertEqual(sum("_hand" in n for n in self.app.store.backup_names()), 5)

    def test_both_files_broken_uses_a_backup(self):
        self.d["settings"]["budget"] = 123; self.app.store.backup("tag"); self.app.store.save(); self.app.store.save()
        for f in ("wochenplan.json", "wochenplan.bak"): (self.dir / f).write_text("{kaputt")
        self.assertEqual(app.Store(self.dir).data["settings"]["budget"], 123)

    # ---------- Preise ----------

    def test_deleted_price_falls_back(self):
        a = self.d["articles"]["obst"]; before = a["price"]
        put = lambda p: self.app.act("prices/article", {"id": "obst", "quotes": {"aldi": {"price": p, "pack": "1000"}}})
        put("25"); self.assertEqual(a["price"], 25); put(""); self.assertEqual(a["price"], before)

    def test_refused_source_waits_a_week(self):
        def get(url, query):
            if "aldi" in url: raise urllib.error.HTTPError(url, 403, "nein", {}, None)
            return self.answer()(url, query)
        gouda = self.d["articles"]["gouda"]["quotes"]["aldi"]; self.app.check_prices(get); st = self.d["price_state"]
        self.assertIn("bisherigen Preise", st["errors"][0]); self.assertEqual(self.d["articles"]["gouda"]["quotes"]["aldi"], gouda)
        runs, last = [], dt.datetime.fromisoformat(st["last"]); self.app.check_prices = lambda: runs.append(1)
        self.app.price_tick(last + dt.timedelta(days=2)); self.assertEqual(runs, []); self.app.price_tick(last + dt.timedelta(days=8)); self.assertEqual(runs, [1])

    ALDI = [("Hähnchen-Schenkel mit Rückenstück XXL 2 kg", "2 kg", 849, None), ("Hähnchen-Schenkel mit Rückenstück 1,1 kg", "1,1 kg", 529, None),
            ("BBQ Hähnchen Schenkelsteaks 500 g", "500 g", 399, None), ("Lasagneblätter 500 g", "500 g", 99, "1,19\xa0€"),
            ("Eier aus Bodenhaltung, 18er-Packung", None, 419, None), ("Eier aus Freilandhaltung, 10er-Packung", None, 299, None),
            ("Speisequark 250 g, 20 % Fett", "250 g", 9900, None)]

    def answer(self, fail=()):
        def get(url, query):
            if any(f in url for f in fail): raise OSError("aus")
            if "aldi" in url:
                rows = [{"name": n, "sellingSize": s, "price": {"amountRelevant": p, "wasPriceDisplay": w}} for n, s, p, w in self.ALDI]
                return {"data": rows, "meta": {"pagination": {"totalCount": len(rows)}}}
            shop = lambda b: {"osm_brand": b, "osm_name": b}
            item = lambda b, name, g, price, **k: {"type": "PRODUCT", "product_code": "1", "product": {"product_name": name, "product_quantity": g, "product_quantity_unit": "g"},
                                                  "location": shop(b), "price": price, "date": dt.date.today().isoformat(), **k}
            return {"pages": 1, "items": [
                item("Penny", "Hähnchenschenkel", 2000, 9.49), item("ALDI Nord", "Hähnchenschenkel", 2000, 7),
                item("REWE", "Hähnchenschenkel", 1800, 5, price_is_discounted=True), item("Edeka", None, None, 3),
                {"type": "CATEGORY", "category_tag": "en:bananas", "price_per": "KILOGRAM", "price": 1.29, "labels_tags": [], "location": shop("Lidl"), "date": dt.date.today().isoformat()}]}
        return get

    def test_prices_are_averaged_over_markets(self):
        a = self.d["articles"]
        for x in a.values(): x["quotes"] = {}
        self.assertTrue(self.app.check_prices(self.answer())); q = a["haehnchenschenkel"]["quotes"]
        self.assertEqual({m: x["price"] for m, x in q.items()}, {"aldi": 8.49, "penny": 9.49}); self.assertEqual(a["haehnchenschenkel"]["price"], 8.99)
        self.assertEqual(a["lasagneplatten"]["price"], 1.19)  # normaler Preis, nicht das Angebot
        self.assertEqual(a["eier"]["price"], 2.99); self.assertEqual(a["bananen"]["price"], 1.29)
        self.assertEqual(a["quark"]["quotes"], {})  # 99 € für 250 g ist kein Quarkpreis
        self.assertIn("haehnchenschenkel", [c["a"] for c in self.d["price_state"]["changes"]])
        s = self.app.act("prices/settings", {"markets": ["aldi"], "price_auto": True}); self.assertEqual(s["articles"]["haehnchenschenkel"]["price"], 8.49)
        with self.assertRaises(app.Problem): self.app.act("prices/settings", {"markets": []})

    def test_own_prices_win(self):
        a = self.d["articles"]["haehnchenschenkel"]; a["quotes"] = {}
        self.app.act("prices/article", {"id": a["id"], "quotes": {"aldi": {"price": "10,00", "pack": "2000"}, "lidl": {"price": "", "pack": "2000"}}})
        self.app.check_prices(self.answer()); self.assertEqual(a["quotes"]["aldi"]["price"], 10); self.assertEqual(a["price"], 9.75)  # Mittel mit Penny
        a["quotes"]["aldi"]["date"] = (dt.date.today() - dt.timedelta(days=100)).isoformat()
        self.app.check_prices(self.answer()); self.assertEqual(a["quotes"]["aldi"]["price"], 8.49)
        self.app.act("article", dict(a, price="7", auto=False, nutri=[])); a = self.d["articles"]["haehnchenschenkel"]
        self.app.check_prices(self.answer()); self.assertEqual(a["price"], 7); self.assertTrue(a["quotes"])
        self.app.act("prices/article", {"id": a["id"], "quotes": {m: q for m, q in a["quotes"].items()}}); self.assertFalse(a["auto"])

    def test_failed_check_keeps_prices(self):
        before = {k: a["price"] for k, a in self.d["articles"].items()}
        self.app.check_prices(self.answer(("aldi", "openfood"))); st = self.d["price_state"]
        self.assertEqual(before, {k: a["price"] for k, a in self.d["articles"].items()}); self.assertEqual(len(st["errors"]), 2); self.assertNotIn("last", st)
        self.app.check_prices(self.answer(("aldi",))); self.assertEqual(len(self.d["price_state"]["errors"]), 1); self.assertIn("last", self.d["price_state"])

    def test_price_schedule(self):
        runs = []; self.app.check_prices = lambda: runs.append(1); st = self.d["price_state"]; now = dt.datetime(2027, 1, 10, 12)
        go = lambda **k: (st.clear(), st.update(k), runs.clear(), self.app.price_tick(now), len(runs))[-1]
        ago = lambda **k: (now - dt.timedelta(**k)).isoformat()
        self.assertEqual(go(), 1); self.assertEqual(go(tried=ago(hours=1), errors=["x"]), 0); self.assertEqual(go(tried=ago(hours=7), errors=["x"]), 1)
        self.assertEqual(go(tried=ago(days=6), last=ago(days=6), errors=[]), 0); self.assertEqual(go(tried=ago(days=8), last=ago(days=8), errors=[]), 1)
        self.d["settings"]["price_auto"] = False; self.assertEqual(go(), 0)

    def test_update_keeps_own_prices(self):
        s = self.app.store; s.save(); raw = json.loads((self.dir / "wochenplan.json").read_text("utf-8")); a = raw["articles"]
        for x in list(a):
            if x not in app.seed.V3_PRICES: del a[x]; continue
            for k in ("auto", "quotes", "guide", "milk", "swap", "swap_lf"): del a[x][k]
            a[x]["price"] = app.seed.V3_PRICES[x]; a[x]["pack"] = app.seed.V3_PACKS.get(x, a[x]["pack"])
        for k in ("avoid", "avoid_known", "price_state"): del raw[k]
        for k in ("plant_share", "markets", "price_auto"): del raw["settings"][k]
        for m in raw["members"]: del m["avoid"]
        a["milch"]["price"] = 1.29; raw["version"] = 3; members = json.loads(json.dumps(raw["members"]))
        (self.dir / "wochenplan.json").write_text(json.dumps(raw), "utf-8"); neu = app.App(app.Store(self.dir)); d = neu.data
        self.assertEqual((d["articles"]["milch"]["price"], d["articles"]["milch"]["auto"]), (1.29, False))
        self.assertEqual((d["articles"]["haehnchenschenkel"]["pack"], d["articles"]["haehnchenschenkel"]["price"]), (2000, app.seed.articles()["haehnchenschenkel"]["price"]))
        self.assertEqual((d["members"], d["settings"]["budget"], d["avoid"], d["avoid_known"]), (members, 200, [], False)); neu.state()

    def test_box_ideas_rotate(self):
        weeks = [(dt.date(2027, 1, 4) + dt.timedelta(weeks=k)).isoformat() for k in range(6)]
        ideas = [x for w in weeks for x in planner.boxes(self.d, w)]; self.assertEqual(len(set(ideas)), 30)
        base = {i["a"] for p in self.d["base"].values() for i in p}
        for text, parts in app.seed.BOXES: self.assertFalse(set(parts) - base, text)

if __name__ == "__main__": unittest.main()

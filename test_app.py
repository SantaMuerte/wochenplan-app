import datetime as dt, json, random, sys, tempfile, types, unittest, unittest.mock, urllib.error
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "app"))
import app, mailer, planner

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

    def test_warm_at_noon(self):
        random.seed(3); wk = "2027-01-04"; self.app.create(wk); days = list(self.d["plans"][wk]["days"])
        self.assertEqual(self.app.view(wk)["suppers"], [None] * 7)
        s = self.app.act("warm", {"warm": "noon"}); self.assertEqual(s["settings"]["warm"], "noon")
        v = self.app.view(wk); self.assertEqual(v["plan"]["days"], days); self.assertEqual((v["warm"], v["people"]["rest"]), ("noon", [0] * 7))
        self.assertEqual(v["lunches"], [x["name"] for x in v["suppers"]]); self.assertEqual(len(set(v["lunches"])), 7)
        self.assertTrue(all(abs(x - 2 / 3) < 1e-9 for x in v["factors"]["with_rest"])); self.assertEqual([round(x, 9) for x in v["factors"]["full"]], [1] * 7)
        f = planner.portions(self.d, wk); need, mid, _ = planner.needed(self.d, [""] * 7, f)
        bread = sum(i["n"] for x in v["suppers"] for i in x["items"] if i["a"] == "vollkornbrot")
        self.assertAlmostEqual(need["vollkornbrot"] + mid["vollkornbrot"], 5 + bread)
        subject, text, page = mailer.plan_mail(self.d, wk); self.assertIn(f"(abends: {v['lunches'][0]})", text); self.assertIn("Abends: ", page); self.assertNotIn("Mittags", page)
        self.app.act("settings", dict(s["settings"], mail=dict(s["settings"]["mail"], to=""))); self.assertEqual(self.d["settings"]["warm"], "noon")
        with self.assertRaises(app.Problem): self.app.act("warm", {"warm": "nachts"})
        self.app.act("warm", {"warm": "evening"}); self.assertEqual(self.app.view(wk)["suppers"], [None] * 7)

    def test_switch_in_the_middle_of_a_week(self):
        class Wednesday(dt.date):
            @classmethod
            def today(cls): return cls(2027, 1, 6)
        fake = types.SimpleNamespace(**{**vars(dt), "date": Wednesday}); before, wk = "2026-12-28", "2027-01-04"
        for w in (before, wk): self.app.create(w)
        seen = lambda w: {k: x for k, x in self.app.view(w).items() if k != "plan"}; past = seen(before)
        with unittest.mock.patch.object(app, "dt", fake): self.app.act("warm", {"warm": "noon"})
        self.assertEqual(seen(before), past)  # Vergangenes bleibt, wie es war
        v = self.app.view(wk); self.assertEqual(v["lunches"][:2], ["Brotzeit"] * 2); self.assertEqual(v["factors"]["supper"][:2], [0, 0]); self.assertTrue(all(v["factors"]["supper"][2:]))
        rows = [r for r in v["shopping"]["main"] if r["a"] in {i["a"] for i in v["suppers"][0]["items"]} - {i["a"] for i in self.d["base"]["main"]}]
        dishes = {i["a"] for r in v["plan"]["days"] for i in self.d["recipes"][r]["items"]} | {i["a"] for s in v["suppers"][2:] for i in s["items"]}
        self.assertTrue(all(r["a"] in dishes for r in rows))  # für den Montagabend wird nichts mehr gekauft
        self.app.create(wk, True); self.assertEqual(self.d["plans"][wk]["supper_from"], 2); mailer.plan_mail(self.d, before)
        with unittest.mock.patch.object(app, "dt", fake): self.app.act("warm", {"warm": "evening"})
        self.assertEqual(seen(before), past); self.assertEqual(self.app.view(wk)["warm"], "evening")

    def test_presence_follows_the_warm_meal(self):
        wk = (planner.target_week(dt.date.today()) + dt.timedelta(days=7)).isoformat(); everyone = [m["id"] for m in self.d["members"]]
        t = app.everyone_home(); t["noon"][1] = t["evening"][2] = everyone; self.app.create(wk); self.app.act("presence", {"week": wk, "presence": t})
        self.assertEqual([bool(x) for x in self.d["plans"][wk]["days"]], [True, True, False, True, True, True, True])
        self.app.act("warm", {"warm": "noon"}); v = self.app.view(wk)
        self.assertEqual([bool(x) for x in v["plan"]["days"]], [True, False, True, True, True, True, True])
        self.assertEqual((v["lunches"][2], v["factors"]["supper"][2]), ("Niemand da", 0)); self.assertNotEqual(v["lunches"][1], "Niemand da")
        self.app.create(wk, True); self.assertEqual(self.d["plans"][wk]["days"][1], "")

    def test_supper_has_all_parts(self):
        self.d["settings"]["warm"] = "noon"; a, base = self.d["articles"], {}; weeks = [(dt.date(2027, 1, 4) + dt.timedelta(weeks=k)).isoformat() for k in range(12)]
        parts = {i["a"]: p for p, options in planner.SUPPER_PARTS.items() for o in options for i in o["items"]}
        for w in weeks:
            got = planner.pick_suppers(self.d, w); meat = sum(bool({i["a"] for i in s["items"]} & {"salami", "aufschnitt"}) for s in got); self.assertIn(meat, (1, 2))
            for x, y in zip(got, got[1:]): self.assertNotEqual(x["name"], y["name"])
            for s in got:
                n = planner.nutrition(self.d, {**s, "kind": "suess"}, set()); self.assertEqual(n["missing"], []); self.assertTrue(300 < n["adult"][0] < 700, s["name"])
                ids = {i["a"] for i in s["items"]}; self.assertEqual({parts[i] for i in ids} - {"belag_ohne"}, {"brot", "belag", "gemuese", "obst", "knabbern"} - ({"belag"} if not ids & {"gouda", "feta", "kaesescheiben"} else set()))
                self.assertTrue(ids & {"gouda", "feta", "kaesescheiben"}); self.assertNotIn("pflanzlich", s["name"])
        self.assertNotIn("Clementinen", " ".join(s["name"] for s in planner.pick_suppers(self.d, "2027-06-07")))
        before = planner.pick_suppers(self.d, weeks[0]); self.d["dislikes"] = ["gurke"]; after = planner.pick_suppers(self.d, weeks[0])
        for old, new in zip(before, after):
            self.assertNotIn("gurke", [i["a"] for i in new["items"]])
            if "Gurke" not in old["name"]: self.assertEqual(old, new)  # was passt, bleibt stehen
        self.d["dislikes"] = ["gouda", "feta", "kaesescheiben"]; self.assertTrue(all(" mit " in s["name"] for s in planner.pick_suppers(self.d, weeks[0])))
        self.d["dislikes"] = list(parts); self.app.create(weeks[0]); self.assertEqual(self.app.view(weeks[0])["lunches"], ["Brotzeit"] * 7); mailer.plan_mail(self.d, weeks[0])

    def test_supper_with_intolerances(self):
        self.d["avoid"] = ["laktose", "milcheiweiss"]; a = self.d["articles"]
        for k in range(8):
            for s in planner.pick_suppers(self.d, (dt.date(2027, 1, 4) + dt.timedelta(weeks=k)).isoformat()):
                ids = {i["a"] for i in s["items"]}; self.assertNotIn("kuh", {a[i]["milk"] for i in ids}); self.assertTrue(ids & planner.PLANT_CHEESE); self.assertIn("(auch pflanzlich)", s["name"]); self.assertNotRegex(s["name"], r"(Aufschnitt|Salami|Hummus|Eiern) \(auch")
        self.d["dislikes"] = ["vegane_scheiben", "veganer_feta"]  # ohne Ersatz kein Käse, sondern ein anderer Belag
        for s in planner.pick_suppers(self.d, "2027-01-04"): self.assertFalse({a[i["a"]]["milk"] for i in s["items"]} & {"kuh", "laktosefrei"}, s["name"])

    def test_supper_fruit_comes_from_the_base(self):
        self.d["settings"]["warm"] = "noon"; wk = "2027-01-04"; f = planner.portions(self.d, wk); apples = lambda: planner.needed(self.d, [""] * 7, planner.portions(self.d, wk))[0].get("aepfel", 0)
        self.assertEqual(apples(), 3000); self.d["base"]["main"] = [i for i in self.d["base"]["main"] if i["a"] != "aepfel"]; self.assertGreater(apples(), 0)

    def test_update_keeps_suppers_already_bought(self):
        class Monday(dt.date):
            @classmethod
            def today(cls): return cls(2027, 1, 4)
        self.d["settings"]["warm"] = "noon"; weeks = ["2027-01-04", "2027-01-11"]
        for w in weeks: self.app.create(w)
        self.d["plans"][weeks[0]]["got"] = {"main:milch": 8000}; self.d["version"] = 5; self.app.store.save()
        with unittest.mock.patch.object(app, "dt", types.SimpleNamespace(**{**vars(dt), "date": Monday})): neu = app.App(app.Store(self.dir))
        self.assertEqual(neu.view(weeks[0])["lunches"], [s["name"] for s in app.seed.old_suppers(weeks[0])]); self.assertIn(", dazu ", neu.view(weeks[1])["lunches"][0])
        neu.data["dislikes"] = ["vollkornbrot"]; self.assertFalse(any(i["a"] == "vollkornbrot" for s in neu.view(weeks[0])["suppers"] for i in s["items"]))
        neu.create(weeks[0], True); self.assertNotIn("suppers", neu.data["plans"][weeks[0]])

    def test_noon_plans_keep_rules(self):
        random.seed(1); self.d["settings"]["warm"] = "noon"
        for k in range(6):
            wk = (dt.date(2026, 12, 28) + dt.timedelta(weeks=k)).isoformat(); self.app.create(wk); v = self.app.view(wk)
            self.assertTrue(all(b["ok"] for b in v["balance"]), v["balance"]); self.assertLess(v["shopping"]["total"], 215)

    def test_update_keeps_warm_evening(self):
        wk = "2027-01-04"; self.app.create(wk); before = self.app.view(wk); del self.d["settings"]["warm"]; self.d["version"] = 4; self.app.store.save()
        neu = app.App(app.Store(self.dir)); self.assertEqual((neu.data["settings"]["warm"], neu.data["version"]), ("evening", app.DATA_VERSION)); self.assertEqual(neu.view(wk), before)

    # ---------- Brotzeit tauschen und im Budget bleiben ----------

    def test_swap_one_supper(self):
        random.seed(5); self.d["settings"]["warm"] = "noon"; self.d["avoid"] = ["laktose", "milcheiweiss"]; wk = "2027-01-04"; self.app.create(wk); before = self.app.view(wk)
        v = self.app.act("plan/supper", {"week": wk, "day": 3}); diff = [d for d in range(7) if v["suppers"][d] != before["suppers"][d]]; self.assertEqual(diff, [3])
        self.assertEqual(self.d["plans"][wk]["days"], before["plan"]["days"]); name = v["lunches"][3]; top = lambda x: x.split(", dazu")[0].split(" mit ")[1]; self.assertNotEqual(top(name), top(before["lunches"][3]))
        ids = {i["a"] for i in v["suppers"][3]["items"]}; self.assertNotIn("kuh", {self.d["articles"][i]["milk"] for i in ids})
        self.d["articles"]["gouda"]["price"] = 9; t = app.everyone_home(); t["evening_guests"][3] = 2
        self.assertEqual(self.app.act("presence", {"week": wk, "presence": t})["lunches"][3], name)  # die Wahl bleibt
        self.app.act("settings", dict(self.d["settings"], budget=50, mail=dict(self.d["settings"]["mail"], to=""))); self.assertEqual(self.app.view(wk)["lunches"][3], name)
        gone = next(i["a"] for i in v["suppers"][3]["items"] if self.d["articles"][i["a"]]["cat"] == app.seed.CATEGORIES[0]); self.app.act("dislikes", {"articles": [gone]})
        self.assertNotIn(gone, [i["a"] for i in self.app.view(wk)["suppers"][3]["items"]]); self.app.act("dislikes", {"articles": []}); self.assertEqual(self.app.view(wk)["lunches"][3], name)
        self.assertEqual(app.App(app.Store(self.dir)).view(wk)["lunches"][3], name); mailer.plan_mail(self.d, wk)
        for body in ({"week": "2026-01-05", "day": 1}, {"week": wk, "day": 9}):
            with self.assertRaises(app.Problem): self.app.act("plan/supper", body)
        old = "2026-01-05"; self.app.create(old)
        with self.assertRaises(app.Problem): self.app.act("plan/supper", {"week": old, "day": 1})
        self.app.act("warm", {"warm": "evening"})
        with self.assertRaises(app.Problem): self.app.act("plan/supper", {"week": wk, "day": 3})

    def test_suppers_get_cheaper_over_budget(self):
        random.seed(6); self.d["settings"]["warm"] = "noon"; self.d["avoid"] = ["laktose", "milcheiweiss"]; self.d["settings"]["budget"] = 1000; wk = "2027-01-04"; self.app.create(wk)
        own = self.app.act("plan/supper", {"week": wk, "day": 2})["lunches"][2]; v = self.app.view(wk); budget = v["shopping"]["total"] - 4; body = lambda b: dict(self.d["settings"], budget=b, mail=dict(self.d["settings"]["mail"], to=""))
        self.d["plans"][wk]["got"] = {"main:milch": 1}; self.app.act("settings", body(budget)); self.assertEqual(self.app.view(wk)["lunches"], v["lunches"])  # schon eingekauft
        self.d["plans"][wk]["got"] = {}; self.app.act("settings", body(budget)); n = self.app.view(wk); self.assertLessEqual(n["shopping"]["total"], budget); self.assertEqual(n["lunches"][2], own); self.assertNotEqual(n["lunches"], v["lunches"])
        self.assertEqual(n["plan"]["days"], v["plan"]["days"]); self.app.act("settings", body(budget)); self.assertEqual(self.app.view(wk)["lunches"], n["lunches"])
        self.app.act("settings", body(50)); n = self.app.view(wk); self.assertGreater(n["shopping"]["total"], 50); parts = {i["a"]: p for p, options in planner.SUPPER_PARTS.items() for o in options for i in o["items"]}
        for s in n["suppers"]: self.assertTrue({"brot", "gemuese", "obst", "knabbern"} <= {parts.get(i["a"]) for i in s["items"]}, s["name"]); self.assertTrue(s["name"].count(" mit "))
        self.assertGreaterEqual(len({s["name"].split(", dazu")[0].split(" mit ")[1] for s in n["suppers"]}), 3)

    def test_suppers_stay_when_nothing_is_saved(self):
        self.d["settings"]["warm"] = "noon"; wk = "2027-01-04"; self.app.create(wk); names = {"brot": "Vollkornbrot", "belag": "Gouda", "gemuese": "Gurke", "obst": "Äpfel", "knabbern": "Cracker"}
        self.d["plans"][wk]["supper"] = [{"sorts": dict(names)} for _ in range(7)]  # eintönig, die Suche würde also gern tauschen
        with unittest.mock.patch.object(planner, "shopping", lambda *a: {"total": 999}): self.assertIsNone(planner.save_money(self.d, wk))

    def test_past_evenings_stay(self):
        class Thursday(dt.date):
            @classmethod
            def today(cls): return cls(2027, 1, 7)
        random.seed(7); self.d["settings"]["warm"] = "noon"; wk = "2027-01-04"; self.app.create(wk)
        for d in range(7): self.app.act("plan/supper", {"week": wk, "day": d})
        before = self.app.view(wk)["lunches"]
        for x in self.d["plans"][wk]["supper"]: x["own"] = False
        with unittest.mock.patch.object(app, "dt", types.SimpleNamespace(**{**vars(dt), "date": Thursday})):
            self.app.act("settings", dict(self.d["settings"], budget=50, mail=dict(self.d["settings"]["mail"], to=""))); now = self.app.view(wk)["lunches"]; self.assertEqual(now[:3], before[:3]); self.assertNotEqual(now[3:], before[3:])
            self.app.create(wk, True); self.assertEqual(self.app.view(wk)["lunches"][:3], before[:3])

    # ---------- Abwechslung ----------

    def test_variety_over_months(self):
        random.seed(4); tuna = {r["id"] for r in self.d["recipes"].values() if planner.has(r, {"thunfisch"})}; seen, last = set(), None
        for k in range(16):
            wk = (dt.date(2027, 1, 4) + dt.timedelta(weeks=k)).isoformat(); days = self.app.create(wk)["days"]; seen |= set(days)
            if tuna & set(days):
                self.assertTrue(last is None or k - last >= planner.RARE_WEEKS, (last, k)); last = k
        self.assertGreater(len(seen), 45)

    def test_new_recipes_arrive_with_the_update(self):
        new = app.seed.V6_RECIPES; self.assertEqual(new[-1], max(app.seed.recipes())); self.assertEqual(set(app.seed.recipes()) - set(app.seed.V1_RECIPES), set(new))
        for rid in new: del self.d["recipes"][rid]
        for aid in app.seed.V6_ARTICLES: del self.d["articles"][aid]
        del self.d["recipes"]["r05"]; self.d["recipes"]["r01"]["name"] = "Omas Nudeln"; self.d["version"] = 5; self.app.create("2027-01-04"); self.app.store.save()
        neu = app.App(app.Store(self.dir)); d = neu.data; self.assertTrue(set(new) <= set(d["recipes"])); self.assertTrue(set(app.seed.V6_ARTICLES) <= set(d["articles"])); self.assertNotIn("r05", d["recipes"]); self.assertEqual(d["recipes"]["r01"]["name"], "Omas Nudeln")
        self.assertEqual([n.split("_")[-1] for n in neu.store.backup_names()], ["update.json"])
        neu.act("warm", {"warm": "noon"}); self.assertEqual(len(set(neu.view("2027-01-04")["lunches"])), 7)

    # ---------- Sicherung ----------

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

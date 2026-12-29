// Browsertest: node test_browser.js (braucht Playwright mit Chromium und für die KI das Paket aus app/requirements.txt, PYTHON=... wählt ein anderes Python). Startet einen eigenen Server mit leeren Daten.
const { chromium, devices } = require(process.env.PLAYWRIGHT || "playwright");
const { spawn } = require("child_process");
const assert = require("assert"), fs = require("fs"), os = require("os"), path = require("path");
const PORT = 8599, URL_ = `http://localhost:${PORT}`;
const post = (p, b) => fetch(`${URL_}/api/${p}`, { method: "POST", headers: { "X-Wochenplan": "1" }, body: JSON.stringify(b) }).then((r) => r.json());

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wp-"));
  // Nachgestellte Anthropic-Schnittstelle: beantwortet den Bon und die Auswertung
  const asked = [], receipt = { readable: true, shop: "Selgros Cash & Carry", date: "2026-12-28", total: 34.34, items: [
    { text: "HAFERFL. 5KG", price: 8.5, count: 1, amount: 5000, article: "haferflocken" }, { text: "REIS <b>BASMATI</b>", price: 9.5, count: 1, amount: 0, article: "reis" }, { text: "TRAGETASCHE", price: 0.5, count: 1, amount: 0, article: "" }, { text: "KOKOSFETT PLATTE", price: 14.34, count: 6, amount: 1500, article: "", new_name: "Kokosfett", new_unit: "g", new_pack: 250 }].map((x) => ({ new_name: "", new_unit: "g", new_pack: 0, new_category: "Vorratsregal", ...x })) };
  const report = { summary: "Gerichte mit Reis kommen gut an.", dishes: [["Reispfanne mit Möhren", "Ihr mögt Reis."], ["Möhrenreis <img src=x>", "Geht schnell."]].map(([name, why]) => ({ name, why, kind: "veg", side: "reis", minutes: 25, steps: "Reis kochen, Möhren braten.", items: [{ article: "reis", amount: 350, optional: false }, { article: "moehren", amount: 600, optional: false }] })) };
  const claude = require("http").createServer((q, a) => {
    let raw = ""; q.on("data", (d) => { raw += d; }); q.on("end", () => {
      const body = raw ? JSON.parse(raw) : null; asked.push(body); a.setHeader("Content-Type", "application/json");
      if (!body) return a.end(JSON.stringify({ id: "claude-haiku-5-5", type: "model", display_name: "x", created_at: "2026-01-01T00:00:00Z" }));
      const text = JSON.stringify(body.messages[0].content[0].type === "image" ? receipt : report);
      a.end(JSON.stringify({ id: "msg_1", type: "message", role: "assistant", model: body.model, content: [{ type: "text", text }], stop_reason: "end_turn", stop_sequence: null, usage: { input_tokens: 9000, output_tokens: 2000 } }));
    });
  }).listen(PORT + 1, "127.0.0.1");
  const server = spawn(process.env.PYTHON || "python3", [path.join(__dirname, "app/app.py")], { env: { ...process.env, DATA_DIR: dir, PORT, ANTHROPIC_BASE_URL: `http://127.0.0.1:${PORT + 1}`, NO_PROXY: "127.0.0.1", no_proxy: "127.0.0.1", TZ: "Europe/Berlin", https_proxy: "http://127.0.0.1:9", HTTPS_PROXY: "http://127.0.0.1:9" }, stdio: ["ignore", "ignore", "pipe"] });
  let log = ""; server.stderr.on("data", (d) => { log += d; });
  const browser = await chromium.launch();
  try {
    for (let i = 0; i < 40; i++) { try { await fetch(URL_); break; } catch { await new Promise((r) => setTimeout(r, 200)); } }
    await post("prices/settings", { markets: ["aldi", "lidl", "penny", "rewe", "edeka"], price_auto: false });
    for (const week of ["2026-12-21", "2026-12-28", "2027-01-04"]) await post("plan/create", { week });
    const { defaultBrowserType, ...phone } = devices["iPhone 13"];
    const context = await browser.newContext({ ...phone, locale: "de-DE", timezoneId: "Europe/Berlin" });
    const page = await context.newPage();
    const errors = []; page.on("pageerror", (e) => errors.push(e.message));
    const title = async () => (await page.locator("h1").innerText()).replace(/\s+/g, " ");
    const at = (t) => page.clock.setFixedTime(new Date(t));

    // 1) Samstags abgeglichen, montags offline geöffnet
    await page.clock.install({ time: new Date("2026-12-26T10:00:00+01:00") });
    await page.goto(URL_); await page.waitForSelector(".day");
    assert.equal(await title(), "Nächste Woche 28.12. bis 3.1.");
    await page.waitForFunction(() => navigator.serviceWorker.controller);
    await context.setOffline(true);
    await at("2026-12-28T09:00:00+01:00"); await page.reload(); await page.waitForSelector(".day");
    assert.equal(await title(), "Diese Woche 28.12. bis 3.1.");
    assert.match(await page.locator(".day.today").innerText(), /^Mo/);
    // App bleibt über Nacht offen, ohne Netz
    await at("2026-12-29T07:00:00+01:00");
    await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
    await page.waitForFunction(() => document.querySelector(".day.today")?.innerText.startsWith("Di"));
    await context.setOffline(false);

    // 3) Serverfehler: Häkchen bleibt in der Warteschlange und kommt später an
    await page.click("[data-tab=einkauf]"); await page.waitForSelector(".item");
    await page.route("**/api/plan/check", (r) => r.fulfill({ status: 500, contentType: "application/json", body: '{"error":"kaputt"}' }));
    await page.locator(".item input").nth(0).click();
    await page.waitForTimeout(300);
    assert.equal(await page.evaluate(() => JSON.parse(localStorage.queue).length), 1);
    assert.equal(await page.locator(".item.done").count(), 1);
    assert.match(await page.locator(".net").innerText(), /noch nicht beim Server/);
    await page.unroute("**/api/plan/check");
    await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
    await page.waitForFunction(() => JSON.parse(localStorage.queue).length === 0);
    const seen = async () => (await (await fetch(`${URL_}/api/plan?week=2026-12-28`)).json());
    assert.equal((await seen()).plan.checked.length, 1);
    // Ablehnung (4xx) wird verworfen und blockiert nichts
    await page.route("**/api/plan/check", (r) => r.fulfill({ status: 400, contentType: "application/json", body: '{"error":"nein"}' }));
    await page.locator(".item input").nth(1).click();
    await page.waitForFunction(() => JSON.parse(localStorage.queue).length === 0);
    await page.unroute("**/api/plan/check");

    // 2) Mehr Bedarf öffnet den Artikel wieder
    const milk = page.locator(".item:has([data-check='main:milch'])");
    await milk.locator("input").click();
    await page.waitForFunction(() => JSON.parse(localStorage.queue).length === 0);
    const { presence } = await seen(); presence.evening_guests = presence.noon_guests = Array(7).fill(4);
    await post("presence", { week: "2026-12-28", presence });
    await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
    await page.waitForFunction(() => /noch .* insgesamt/.test(document.querySelector(".item:has([data-check='main:milch'])").innerText));
    assert.equal(await milk.locator("input").isChecked(), false);
    if (process.env.SHOT) { await milk.scrollIntoViewIfNeeded(); await page.screenshot({ path: process.env.SHOT }); }
    await milk.locator("input").click();
    assert.equal(await milk.locator("input").isChecked(), true);
    assert.doesNotMatch(await milk.innerText(), /noch/);

    // Update ohne Service Worker: Das Handy hat noch einen Stand aus der ersten Version, jeder Reiter muss starten
    const old = JSON.parse(fs.readFileSync(path.join(__dirname, "testdaten/version1.json"), "utf8"));
    const plain = await browser.newContext({ ...phone, locale: "de-DE", serviceWorkers: "block" });
    for (const [tab, broken] of [["mehr"], ["woche"], ["einkauf"], ["rezepte"], ["auswertung"], ["mehr", true]]) {
      const p = await plain.newPage();
      p.on("pageerror", (e) => errors.push(`${tab}: ${e.message}`));
      await p.addInitScript(({ tab, old, broken }) => {
        if (sessionStorage.seeded) return;
        sessionStorage.seeded = 1; localStorage.clear();
        const { recipes, articles, base, settings, members } = old;
        const state = { recipes, articles, base, settings, members, dislikes: [], auto_state: {}, categories: ["Obst & Gemüse"], usable: 43 };
        localStorage.state = JSON.stringify(broken ? { kaputt: true } : state);
        localStorage.tab = JSON.stringify(tab);
      }, { tab, old, broken: Boolean(broken) });
      await p.goto(URL_);
      await p.waitForFunction(() => JSON.parse(localStorage.state).fixed?.length === 3 && document.querySelector("main h1"), null, { timeout: 5000 });
      await p.close();
    }

    // Unverträglichkeit einstellen: Hinweis verschwindet, Rezept zeigt den Ersatz
    const shot = async (name) => { if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${name}.png` }); };
    await page.click("[data-tab=woche]"); await page.locator("[data-do=members]").click();
    await page.locator("[data-m=avoid]").nth(1).selectOption("laktose"); await page.locator("[data-avoid=milcheiweiss]").check(); await shot("haushalt");
    await page.locator("[data-form=members] .btn.main").click(); await page.waitForFunction(() => !document.querySelector("dialog").open);
    assert.equal(await page.locator("main [data-do=members]").count(), 0);
    await page.click("[data-tab=rezepte]"); await page.locator("#recipes .link", { hasText: "Milchreis" }).click();
    assert.match(await page.locator("dialog").innerText(), /Haferdrink oder Sojadrink statt Milch/); await shot("rezept"); await page.click("[data-do=close]");
    await page.click("[data-tab=einkauf]"); await page.waitForSelector(".item"); assert.match(await page.locator("main").innerText(), /Laktosefreie Milch[\s\S]*Zutaten auf Milch prüfen/); await shot("einkauf");
    // Preise: anzeigen, eigenen Preis eintragen, Märkte wählen
    await page.click("[data-tab=mehr]"); assert.match(await page.locator("main").innerText(), /Wochenplan 0\.\d+\.\d+/); await shot("mehr");
    await page.click("[data-do=prices]"); await shot("preise");
    await page.click("[data-do=prices-note]"); await page.locator("dialog .link", { hasText: "Hähnchenschenkel" }).click();
    assert.equal(await page.inputValue("[name=p_aldi]"), "8.49".replace(".", ",")); await shot("artikelpreise");
    await page.fill("[name=p_penny]", "9,49"); await page.locator("[data-form=articlePrices] .btn.main").click(); await page.waitForSelector("[data-form=prices]");
    const chicken = async () => (await (await fetch(`${URL_}/api/state`)).json()).articles.haehnchenschenkel;
    assert.equal((await chicken()).price, 8.99);
    await page.locator("[name=market][value=penny]").uncheck(); await page.locator("[data-form=prices] .btn.main").click();
    await page.waitForFunction(() => JSON.parse(localStorage.state).settings.markets.length === 4); assert.equal((await chicken()).price, 8.49);
    await page.click("[data-do=close]"); await page.click("[data-do=articles]"); await page.locator("dialog .link", { hasText: "Hähnchenschenkel" }).click();
    await page.fill("[name=price]", "7"); assert.equal(await page.locator("[name=auto]").isChecked(), false);
    await page.locator("[data-form=article] .btn.main").click(); await page.waitForSelector("dialog h3"); assert.equal((await chicken()).price, 7);
    await page.click("[data-do=close]");
    // Ein Tipp auf den leeren Rand schließt den Dialog nicht, einer daneben schon. Neue Artikel gelten nicht still als milchfrei.
    await page.click("[data-do=articles]"); await page.locator("dialog [data-do=article]").first().click();
    assert.equal(await page.inputValue("[name=milk]"), "pruefen"); assert.ok(await page.locator("[name=milk]").isVisible());
    const box = await page.locator("dialog").boundingBox();
    await page.mouse.click(box.x + 6, box.y + 200); assert.ok(await page.locator("dialog").evaluate((d) => d.open));
    await page.mouse.click(box.x + 100, box.y - 10); assert.ok(!await page.locator("dialog").evaluate((d) => d.open));
    for (const width of [320, 390]) {
      await page.setViewportSize({ width, height: 700 });
      for (const what of ["prices", "members"]) {
        await page.click(`[data-do=${what}]`); assert.ok(await page.locator("dialog").evaluate((d) => d.scrollWidth <= d.clientWidth), `${what} bei ${width} px zu breit`); await page.click("[data-do=close]");
      }
    }

    // Warme Hauptmahlzeit mittags: Wochenansicht, Tag mit Brotzeit und Einkaufsliste stellen sich um
    await page.click("[data-do=warm]"); await page.locator("[name=warm][value=noon]").check(); await shot("warm");
    await page.locator("[data-form=warm] .btn.main").click(); await page.waitForFunction(() => !document.querySelector("dialog").open);
    assert.match(await page.locator("[data-do=warm]").innerText(), /Mittags, abends gibt es Brotzeit/);
    const dialog = page.locator("dialog"), closed = () => page.waitForFunction(() => !document.querySelector("dialog").open), main = () => page.locator("main").innerText();
    const fits = async (what) => { for (const width of [320, 390]) { await page.setViewportSize({ width, height: 700 }); assert.ok(await dialog.evaluate((d) => d.scrollWidth <= d.clientWidth), `${what} bei ${width} px zu breit`); } };
    const clean = (text) => assert.doesNotMatch(text, /NaN|undefined|null|\[object|<b>/);
    await page.click("[data-do=supper]"); await fits("Brotzeit"); await shot("brotzeit"); await page.fill("[name=own]", "28,5"); await page.locator("[data-form=supper] .btn.main").click(); await closed();
    assert.match(await page.locator("[data-do=supper]").innerText(), /Eigener Betrag, 28,50/);
    await page.click("[data-tab=woche]"); await page.waitForSelector(".day"); const day = page.locator(".day").nth(2);
    assert.doesNotMatch(await page.locator("main .card").first().innerText(), /Abends|Mittags|Reste/); assert.match(await main(), /was ihr mögt[\s\S]*eingeplant/); clean(await main()); await page.evaluate(() => scrollTo(0, 0)); await shot("woche-mittags");
    await day.click(); const text = await dialog.innerText(); assert.match(text, /am Mittag/); assert.doesNotMatch(text, /Reste|Abends|Kleinst/); clean(text);
    await page.locator("dialog [data-v=gut]").click(); await page.waitForFunction(() => document.querySelector("dialog [data-v=gut]").getAttribute("aria-pressed") === "true"); await fits("Tag"); await shot("tag"); await page.click("[data-do=close]");

    // Einkauf erledigt und zurück
    await page.click("[data-tab=einkauf]"); assert.match(await main(), /Brotzeit[\s\S]*nach Wahl/);
    await page.locator("[data-do=shop-done]").click(); await page.waitForSelector("text=Der Einkauf ist erledigt"); assert.ok((await seen()).plan.done); await shot("erledigt");
    await page.locator("[data-do=shop-done]").click(); await page.waitForSelector("[data-do=shop-done].main"); assert.equal((await seen()).plan.done, "");

    // Einkauf von Hand
    await page.locator("main [data-do=buy]").click(); await page.fill("[data-b=shop]", "Lidl"); await page.fill("[data-b=total]", "87,40"); await fits("Einkauf"); await page.locator("[data-form=buy] .btn.main").click(); await page.waitForSelector("text=Habt ihr damit alles?"); await fits("Frage"); await shot("frage"); await page.click("[data-do=buy-done]"); await closed(); assert.ok((await seen()).plan.done);
    await page.waitForSelector("text=Der Einkauf ist erledigt"); await page.locator("[data-do=shop-done]").click(); await page.waitForSelector("[data-do=shop-done].main");
    await page.waitForFunction(() => /Laut Kassenbon bezahlt: 87,40/.test(document.querySelector("main").innerText));

    // KI-Zugang, Guthaben, Kassenbon mit Kontrolle, Monatsvorrat
    const photo = path.join(dir, "bon.png"); await page.locator("main h1").screenshot({ path: photo });
    await page.locator("main [data-receipt]").setInputFiles(photo); await page.waitForSelector("[data-form=ai]"); await fits("KI-Zugang"); await shot("ki-zugang");
    await page.fill("[name=key]", "sk-ant-api03-nur-ein-test"); await page.locator("[data-form=ai] .btn.main").click(); await closed();
    await page.click("[data-tab=auswertung]"); await page.click("[data-do=credit]"); await page.fill("[name=usd]", "5"); await page.locator("[data-form=topup] .btn.main").click(); await page.waitForFunction(() => /5,00/.test(document.querySelector("dialog").innerText)); await fits("Guthaben"); await page.click("[data-do=close]");
    await page.locator("main [data-receipt]").setInputFiles(photo); await page.waitForSelector("dialog canvas"); const sent = asked.length;
    // Erst ansehen und bestätigen, dann senden
    await fits("Foto prüfen"); await shot("foto"); await page.locator("dialog [data-receipt]").setInputFiles(photo); await page.waitForFunction(() => document.querySelectorAll("dialog canvas").length === 2); await fits("Zwei Fotos");
    await page.locator("[data-do=shot-del]").first().click(); await page.locator("[data-do=shot-del]").click(); await closed(); assert.equal(asked.length, sent);
    await page.locator("main [data-receipt]").setInputFiles(photo); await page.waitForSelector("dialog canvas"); assert.equal(asked.length, sent); await page.click("[data-do=shots-send]"); await page.waitForSelector("text=Stimmt das so?"); assert.equal(asked.length, sent + 1); assert.match(asked.at(-1).messages[0].content[0].source.media_type, /jpeg/);
    assert.equal(await page.inputValue("[data-b=shop]"), "Selgros"); assert.equal(await page.inputValue("[data-b=kind]"), "vorrat"); assert.match(await dialog.innerText(), /zusammen 32,84[\s\S]*stehen 34,34/); assert.equal(await page.locator("dialog .guess").count(), 1); assert.match(await dialog.innerText(), /REIS <b>BASMATI<\/b>/);
    assert.equal((await (await fetch(`${URL_}/api/state`)).json()).buys.length, 1); await fits("Kassenbon"); await page.setViewportSize({ width: 390, height: 1700 }); await shot("kassenbon"); await page.setViewportSize({ width: 390, height: 700 });
    // Artikel per Wort suchen, neuen Artikel ansehen, Anzahl ändern
    const row = (i) => page.locator("dialog .buy").nth(i), find = (i) => row(i).locator("[data-find]");
    await find(2).fill("mohr"); assert.match(await row(2).locator(".hits").innerText(), /Möhren[\s\S]*„mohr“ neu anlegen/); await fits("Suche"); await shot("suche"); await page.setViewportSize({ width: 320, height: 700 }); await fits("Suche schmal"); await page.setViewportSize({ width: 390, height: 700 });
    await find(2).press("Enter"); assert.equal(await find(2).inputValue(), "Möhren"); await find(2).fill("<b>Tüte</b>"); await row(2).locator("[data-do=hit-new]").click(); assert.equal(await row(2).locator("[data-new=name]").inputValue(), "<b>Tüte</b>"); await fits("Neuer Artikel"); await row(2).locator("[data-do=new-drop]").click();
    await find(0).fill("xyz"); await page.locator("[data-b=shop]").focus(); await page.waitForFunction(() => document.querySelector("[data-find]").value === "Haferflocken");
    assert.match(await row(3).innerText(), /KOKOSFETT PLATTE\s+6 × 2,39/); await row(1).locator("[data-bi=count]").fill("2"); await page.locator("[data-b=shop]").focus(); await page.waitForFunction(() => /2 × 4,75/.test(document.querySelectorAll("dialog .buy")[1].innerText));
    await page.locator("[data-bi=n]").nth(1).fill("10000"); await page.locator("[data-bi=price]").nth(2).fill("2"); await page.setViewportSize({ width: 390, height: 1700 }); await shot("kassenbon-fertig"); await page.setViewportSize({ width: 390, height: 700 }); await page.locator("[data-form=buy] .btn.main").click(); await closed();
    const now = await (await fetch(`${URL_}/api/state`)).json(); const fat = Object.values(now.articles).find((a) => a.name === "Kokosfett"); assert.deepEqual(now.stock.map((x) => [x.a, x.n]), [["haferflocken", 5000], ["reis", 10000], [fat.id, 1500]]); assert.deepEqual(now.names.map((x) => [x.text, x.a]).sort(), [["HAFERFL. 5KG", "haferflocken"], ["KOKOSFETT PLATTE", fat.id], ["REIS <b>BASMATI</b>", "reis"], ["TRAGETASCHE", ""]]); assert.equal(now.buys.find((b) => b.kind === "vorrat").items[2].price, 2); assert.ok(now.ai.spent > 0);
    await page.click("[data-tab=einkauf]"); await page.click("#next, [data-do=next]").catch(() => {}); clean(await main()); await page.evaluate(() => scrollTo(0, 1e6)); await shot("einkauf-ende");
    await page.click("[data-tab=mehr]"); await page.click("[data-do=bulk]"); await page.locator("[name=on]").check(); await page.locator("[data-form=bulk] .btn.main").click(); await page.waitForSelector("text=Vergleich pro Monat"); clean(await dialog.innerText()); await fits("Großmarkt"); await page.setViewportSize({ width: 390, height: 1100 }); await shot("grossmarkt"); await page.setViewportSize({ width: 390, height: 700 });
    await page.locator("dialog [data-do=bulk-price]").first().click(); await fits("Großmarktpreis"); await page.fill("[name=price]", "7"); await page.selectOption("[name=tax]", "7"); await page.locator("[data-form=bulkPrice] .btn.main").click(); await page.waitForSelector("text=Vergleich pro Monat");
    await page.locator("dialog [data-do=stock]").first().click(); await page.fill("[name=n]", "4000"); await page.locator("[data-form=stock] .btn.main").click(); await page.waitForSelector("text=Vergleich pro Monat"); await page.click("[data-do=close]");
    await page.click("[data-do=buys]"); await page.click("dialog [data-do=names]"); await fits("Gelernte Kürzel"); await shot("kuerzel"); await page.click("[data-key=TRAGETASCHE]"); await page.click("[data-do=name-del]"); await page.waitForFunction(() => /Gelernte Kürzel/.test(document.querySelector("dialog h2").innerText) && !/TRAGETASCHE/.test(document.querySelector("dialog").innerText));
    await page.locator("[data-do=name]", { hasText: "KOKOSFETT" }).click(); await page.fill("[data-name-find]", "raps"); await fits("Kürzel zuordnen"); await shot("kuerzel-zuordnen"); await page.locator("#name-hits [data-do=name-set]").first().click(); await page.waitForFunction(() => /Gelernte Kürzel[^]*KOKOSFETT[^]*Rapsöl/.test(document.querySelector("dialog").innerText)); assert.match(await page.locator("#toast").innerText(), /Neu zugeordnet/); await page.click("[data-do=close]");
    await page.click("[data-do=buys]"); await page.locator("dialog [data-do=buy-show]").last().click(); assert.match(await dialog.innerText(), /6 × 2,39/); await fits("Monatsvorrat ansehen"); await shot("vorrat-ansehen"); await page.click("[data-do=buy-edit]"); await page.waitForSelector("text=Einkauf ändern"); assert.equal(await page.locator("dialog [data-find]").nth(3).inputValue(), "Kokosfett"); await page.click("[data-do=close]");
    await page.click("[data-do=buys]"); await page.locator("dialog [data-do=buy-show]").first().click(); clean(await dialog.innerText().then((t) => t.replace("<b>", ""))); await fits("Einkauf ansehen"); await shot("einkauf-ansehen");
    await page.click("[data-do=buy-edit]"); await page.waitForSelector("text=Einkauf ändern"); const sum = await page.inputValue("[data-b=total]"); await page.fill("[data-b=total]", "91,30"); await fits("Einkauf ändern"); await shot("einkauf-aendern"); await page.locator("[data-form=buy] .btn.main").click(); await page.waitForSelector("dialog [data-do=buy-edit]"); assert.match(await dialog.innerText(), /91,30/); assert.notEqual(sum, "91,30"); assert.match(await page.locator("#toast").innerText(), /Änderung ist gespeichert/);
    assert.equal((await (await fetch(`${URL_}/api/state`)).json()).buys.length, 2); await page.click("[data-do=close]");

    // Auswertung: bewerten, auswerten lassen, Vorschlag annehmen und ablehnen
    await page.click("[data-tab=auswertung]"); while (await page.locator("main .rate").count() && (await page.locator("main .taste").count()) && (await (await fetch(`${URL_}/api/state`)).json().then((s) => Object.keys(s.ratings).length)) < 2) { const name = await page.locator("main .rate b").first().innerText(); await page.locator("main .rate [data-v=gut]").first().click(); await page.waitForFunction((n) => document.querySelector("main .rate b")?.innerText !== n, name); }
    for (const [i, value] of [[0, "schlecht"], [1, "ok"], [2, "gut"]]) await post("rate", { id: Object.keys(now.recipes)[i], value });
    await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange"))); await page.waitForSelector("[data-do=report]:enabled"); await page.click("[data-do=report]"); await page.waitForSelector("text=kommen gut an");
    assert.doesNotMatch(JSON.stringify(asked.at(-1)), /Person 1/); assert.equal(await page.locator("[data-do=proposal]").count(), 2); clean(await main()); await page.setViewportSize({ width: 390, height: 2000 }); await page.evaluate(() => scrollTo(0, 0)); await shot("auswertung"); await page.setViewportSize({ width: 390, height: 700 });
    await page.locator("[data-do=proposal]").first().click(); clean(await dialog.innerText()); await fits("Vorschlag"); await page.click("[data-do=proposal-yes]"); await closed(); await page.locator("[data-do=proposal]").first().click(); await page.click("[data-do=proposal-no]"); await closed(); assert.equal(await page.locator("[data-do=proposal]").count(), 0);
    const after = await (await fetch(`${URL_}/api/state`)).json(); assert.equal(Object.keys(after.recipes).length, Object.keys(now.recipes).length + 1); assert.doesNotMatch(JSON.stringify(after), /nur-ein-test/);
    await page.click("[data-tab=woche]"); await page.waitForSelector(".day");
    await page.click("[data-do=who]"); assert.equal(await page.getAttribute("[data-m=noon]", "aria-pressed"), "true"); await page.click("[data-do=close]");

    // Sicherung: anlegen, herunterladen, zurückholen vom Server und aus einer Datei
    const budget = async () => (await (await fetch(`${URL_}/api/state`)).json()).settings.budget, start = await budget();
    await page.click("[data-tab=mehr]"); await page.click("[data-do=backups]"); await page.click("[data-do=backup-now]");
    await page.locator(".backup", { hasText: "Selbst gesichert" }).waitFor(); await shot("sicherung");
    assert.ok(await page.locator("dialog").evaluate((d) => d.scrollWidth <= d.clientWidth));
    const [file] = await Promise.all([page.waitForEvent("download"), page.locator(".backup", { hasText: "Selbst gesichert" }).locator("a").click()]);
    const saved = path.join(dir, "geladen.json"); await file.saveAs(saved); assert.equal(JSON.parse(fs.readFileSync(saved, "utf8")).settings.budget, start);
    const change = async (n) => { const { settings } = await (await fetch(`${URL_}/api/state`)).json(); await post("settings", { ...settings, budget: n, mail: { ...settings.mail, to: "" } }); assert.equal(await budget(), n); };
    await change(77); await page.locator(".backup", { hasText: "Selbst gesichert" }).locator("[data-do=backup-ask]").click(); await shot("zurueckholen");
    await page.click("[data-do=backup-restore]"); await page.waitForFunction(() => !document.querySelector("dialog").open); assert.equal(await budget(), start);
    await change(78); await page.click("[data-do=backups]"); await page.setInputFiles("[data-backup]", saved); await page.click("[data-do=backup-restore]");
    await page.waitForFunction(() => !document.querySelector("dialog").open); assert.equal(await budget(), start);
    fs.writeFileSync(saved, "{}"); await page.click("[data-do=backups]"); await page.setInputFiles("[data-backup]", saved); await page.click("[data-do=backup-restore]");
    await page.waitForFunction(() => /keine Sicherung/.test(document.querySelector("#toast").innerText)); assert.equal(await budget(), start); await page.click("[data-do=close]");
    await page.click("[data-tab=woche]"); await page.waitForSelector(".day");

    // Schmale Handys: Nährwerttabelle und Seiten passen in die Breite
    for (const width of [320, 360, 390]) {
      await page.setViewportSize({ width, height: 700 });
      await page.click("[data-tab=rezepte]"); await page.locator("#recipes .link").first().click();
      const [need, room] = await page.locator("table.nutri").evaluate((t) => [t.scrollWidth, t.parentElement.clientWidth]);
      assert.ok(need <= room, `Nährwerttabelle bei ${width} px: ${need} > ${room}`);
      if (process.env.SHOT && width === 320) { await page.locator("table.nutri").scrollIntoViewIfNeeded(); await page.screenshot({ path: process.env.SHOT }); }
      await page.click("[data-do=close]");
      for (const tab of ["woche", "einkauf", "rezepte", "auswertung", "mehr"]) {
        await page.click(`[data-tab=${tab}]`);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${tab} bei ${width} px zu breit`);
        assert.ok(await page.evaluate(() => [...document.querySelectorAll("nav button")].every((b) => b.scrollWidth <= b.clientWidth)), `Reiter bei ${width} px zu breit`);
      }
    }

    // Preisverlauf: Übersicht, ein Artikel und zurück
    await page.click("[data-tab=auswertung]"); await page.click("main [data-do=history]"); await page.waitForSelector("[data-do=history-show]"); assert.match(await dialog.innerText(), /Noch ohne Vergleich[^]*Haferflocken/); clean(await dialog.innerText()); await fits("Preisverlauf");
    await page.locator("[data-do=history-show]", { hasText: "Haferflocken" }).click(); assert.match(await dialog.innerText(), /je kg[^]*Selgros/); await fits("Preisverlauf Artikel"); await page.click("[data-do=history-back]"); await page.waitForSelector("[data-do=history-show]"); await page.click("[data-do=close]");

    // Abgebrochene Verbindungen gehören nicht ins Protokoll
    for (let i = 0; i < 20; i++) { const s = require("net").connect(PORT, "localhost"); s.on("error", () => {}); s.write("GET /app.js HTTP/1.0\r\n\r\n", () => s.resetAndDestroy()); }
    await page.waitForTimeout(500);
    assert.equal(log, ""); assert.deepEqual(errors, []);
    console.log("Browsertest bestanden");
  } finally { await browser.close(); server.kill(); claude.close(); fs.rmSync(dir, { recursive: true, force: true }); }
})().catch((e) => { console.error(e); process.exit(1); });

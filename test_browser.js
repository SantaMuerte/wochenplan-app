// Browsertest: node test_browser.js (braucht Playwright mit Chromium). Startet einen eigenen Server mit leeren Daten.
const { chromium, devices } = require(process.env.PLAYWRIGHT || "playwright");
const { spawn } = require("child_process");
const assert = require("assert"), fs = require("fs"), os = require("os"), path = require("path");
const PORT = 8599, URL_ = `http://localhost:${PORT}`;
const post = (p, b) => fetch(`${URL_}/api/${p}`, { method: "POST", headers: { "X-Wochenplan": "1" }, body: JSON.stringify(b) }).then((r) => r.json());

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wp-"));
  const server = spawn("python3", [path.join(__dirname, "app/app.py")], { env: { ...process.env, DATA_DIR: dir, PORT, TZ: "Europe/Berlin", https_proxy: "http://127.0.0.1:9", HTTPS_PROXY: "http://127.0.0.1:9" }, stdio: ["ignore", "ignore", "pipe"] });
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
    for (const [tab, broken] of [["mehr"], ["woche"], ["einkauf"], ["rezepte"], ["mehr", true]]) {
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
    await page.click("[data-tab=woche]"); const day = page.locator(".day").nth(2);
    assert.match(await day.innerText(), /Abends: /); assert.doesNotMatch(await page.locator("main .card").first().innerText(), /Mittags|Reste/); await page.evaluate(() => scrollTo(0, 0)); await shot("woche-mittags");
    await day.click(); const text = await page.locator("dialog").innerText();
    assert.match(text, /am Mittag/); assert.match(text, /Abends: [\s\S]*Zutaten für/); assert.doesNotMatch(text, /Reste|NaN|undefined|Kleinst/);
    await page.locator("dialog h2").nth(1).scrollIntoViewIfNeeded(); 
    const supper = () => page.locator("dialog h2:has-text('Brotzeit') + p").innerText(), first = await supper();
    await page.click("[data-do=supper-swap]"); await page.waitForFunction((t) => document.querySelector("dialog").open && !document.querySelector("dialog").innerText.includes(t), first);
    const second = await supper(); await shot("brotzeit"); await page.route("**/api/plan/supper", (r) => r.abort()); await page.click("[data-do=supper-swap]");
    await page.waitForFunction(() => /Keine Verbindung/.test(document.querySelector("#toast").innerText)); assert.equal(await supper(), second); await page.unroute("**/api/plan/supper");
    await page.click("[data-do=close]"); assert.ok((await day.innerText()).includes(second.slice(0, 20)));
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
      for (const tab of ["woche", "einkauf", "rezepte", "mehr"]) {
        await page.click(`[data-tab=${tab}]`);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${tab} bei ${width} px zu breit`);
      }
    }

    // Abgebrochene Verbindungen gehören nicht ins Protokoll
    for (let i = 0; i < 20; i++) { const s = require("net").connect(PORT, "localhost"); s.on("error", () => {}); s.write("GET /app.js HTTP/1.0\r\n\r\n", () => s.resetAndDestroy()); }
    await page.waitForTimeout(500);
    assert.equal(log, ""); assert.deepEqual(errors, []);
    console.log("Browsertest bestanden");
  } finally { await browser.close(); server.kill(); fs.rmSync(dir, { recursive: true, force: true }); }
})().catch((e) => { console.error(e); process.exit(1); });

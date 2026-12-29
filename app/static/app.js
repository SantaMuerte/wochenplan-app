"use strict";
const DAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"];
const KINDS = { veg: "Vegetarisch", fleisch: "Mit Fleisch", fisch: "Fisch", suess: "Süß" };
const TASTE = { gut: "Lecker", ok: "Geht so", schlecht: "Schmeckt nicht" };
const BILLING = "https://platform.claude.com/spending/billing";
const AVOID = { laktose: "keine Laktose", milcheiweiss: "kein Kuhmilcheiweiß" };
const WARM = { noon: "Mittags", evening: "Abends" };
const SIZES = { erwachsen: "Erwachsen", schulkind: "Schulkind", kleinkind: "Kleinkind" };
const MONTHS = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const view = $("#view"), sheet = $("#sheet"), toastBox = $("#toast");
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const euro = (n) => n.toLocaleString("de-DE", { style: "currency", currency: "EUR" });
const usd = (n) => n && n < 0.01 ? "unter 1 Cent ($)" : n.toLocaleString("de-DE", { style: "currency", currency: "USD" });
const num = (n) => String(n).replace(".", ",");
// Menge fürs Kochen: g und ml auf 5 oder 10 gerundet, Stückzahlen bis 3 auf Viertel.
function amount(n, unit) {
  if (unit === "Stk") return `${num(n < 3 ? Math.max(0.25, Math.round(n * 4) / 4) : Math.round(n))} ×`;
  const x = n >= 100 ? Math.round(n / 10) * 10 : Math.max(5, Math.round(n / 5) * 5);
  return x >= 1000 ? `${num(Math.round(x / 10) / 100)} ${unit === "g" ? "kg" : "l"}` : `${x} ${unit}`;
}

// ---------- Speicher auf dem Gerät: letzter Stand und noch nicht übertragene Häkchen ----------
const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
const keep = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* Speicher voll oder gesperrt */ } };
// Nach einem Update kann der gespeicherte Stand noch aus einer älteren Version stammen: fehlende Felder ergänzen.
const complete = (s) => s && { fixed: [], nutrition: {}, portions: {}, dislikes: [], auto_state: {}, avoid: [], avoided: [], markets: {}, price_state: {}, backups: [], ratings: {}, eaten: {}, stock: [], buys: [], months: [], bulk_rows: [], names: [], ...s,
  insights: { reports: [], proposals: [], ...s.insights }, ai: { spent: 0, month: 0, left: null, topups: [], calls: [], ...s.ai },
  settings: { ...s.settings, bulk: { on: false, name: "Selgros", ...s.settings?.bulk }, ai: { model: "", auto: true, ...s.settings?.ai } } };
let state = complete(load("state", null)), views = load("views", {}), queue = load("queue", []), synced = load("synced", 0);
let tab = load("tab", "woche"), week = null, online = true, hideDone = load("hideDone", false), search = "";

class Offline extends Error {}
class ServerError extends Error {}
async function api(path, body) {
  const stop = new AbortController(), timer = setTimeout(() => stop.abort(), /^ai\//.test(path) ? 260000 : /^(mail|backup|plan\/create|plan\/day|dislikes|rate|members|warm|presence)/.test(path) ? 60000 : 6000);
  let res;
  try {
    res = await fetch("/api/" + path, body === undefined ? { signal: stop.signal } : {
      method: "POST", signal: stop.signal, body: JSON.stringify(body),
      headers: { "Content-Type": "application/json", "X-Wochenplan": "1" } });
    const data = await res.json();
    online = true;
    if (res.status >= 500) throw new ServerError(data.error);
    if (!res.ok) throw new Error(data.error);
    return data;
  } catch (e) {
    if (res && !(e instanceof SyntaxError) && e.name !== "AbortError") throw e;
    online = false;
    throw new Offline(body === undefined ? "Keine Verbindung zum Server. Das geht erst wieder mit Verbindung." : "Keine Verbindung zum Server. Diese Änderung geht erst wieder mit Verbindung.");
  } finally { clearTimeout(timer); }
}

function setState(s) { state = complete(s); keep("state", s); }
function applyOp(v, op) {
  if (!v?.plan) return;
  if (op.path === "plan/check") {
    const set = new Set(v.plan.checked);
    op.body.on ? set.add(op.body.key) : set.delete(op.body.key);
    v.plan.checked = [...set];
    const row = [...v.shopping.main, ...v.shopping.mid].find((r) => r.key === op.body.key);
    // Ein Häkchen gilt für die Menge, die beim Abhaken auf der Liste stand.
    if (row && op.body.on && row.amount > op.body.amount) v.plan.checked = v.plan.checked.filter((k) => k !== row.key);
    else if (row) delete row.missing;
  } else if (!v.shopping.extras.some((e) => e.id === op.body.id)) {
    const price = parseFloat(String(op.body.price || 0).replace(",", ".")) || 0;
    v.shopping.extras.push({ key: "x:" + op.body.id, id: op.body.id, name: op.body.name, price });
    v.shopping.total += price;
  }
}
function setView(v) {
  queue.filter((op) => op.body.week === v.week).forEach((op) => applyOp(v, op));
  views[v.week] = v;
  // Nur die Wochen rund um heute auf dem Gerät halten.
  const needed = [v.week, week, thisWeek(), nextWeek()];
  for (const w of Object.keys(views).sort().slice(0, -8)) if (!needed.includes(w)) delete views[w];
  synced = Date.now();
  keep("views", views); keep("synced", synced);
}

// Zählt eigene Änderungen, damit eine ältere Antwort des Servers sie nicht überschreibt.
let changes = 0;
let flushing = false;
async function flush() {
  if (flushing) return;
  flushing = true;
  try {
    while (queue.length) {
      const op = queue[0];
      let result = null;
      try { result = await api(op.path, op.body); }
      catch (e) {
        // Ohne Netz oder bei einem Fehler im Server bleibt der Eintrag stehen und geht später noch einmal raus.
        if (e instanceof Offline || e instanceof ServerError) return;
        toast(e.message);
      }
      queue.shift(); keep("queue", queue);
      if (result && !queue.length) setView(result);
    }
  } finally { flushing = false; }
}
function later(path, body) {
  const op = { path, body };
  changes++;
  queue.push(op); keep("queue", queue);
  applyOp(views[body.week], op); keep("views", views);
  render();
  flush().then(softRender);
}

async function refresh() {
  try {
    await flush();
    setState(await api("state"));
    week ??= startWeek();
    const wanted = new Set([week, thisWeek(), nextWeek()]);
    for (const w of wanted) {
      const before = changes, v = await api("plan?week=" + w);
      if (before === changes) setView(v);
    }
  } catch (e) { if (!(e instanceof Offline)) toast(e.message); }
  if (state) week ??= startWeek();
}
// Welche Woche gerade läuft, sagt die Uhr des Geräts. Der gespeicherte Stand kann Tage alt sein.
const iso = (x) => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`;
const dateOf = (w, d = 0) => { const x = new Date(w + "T12:00"); x.setDate(x.getDate() + d); return x; };
const today = () => iso(new Date());
const thisWeek = () => iso(dateOf(today(), -((new Date().getDay() + 6) % 7)));
const nextWeek = () => iso(dateOf(thisWeek(), 7));
function startWeek() {
  const weekend = [0, 6].includes(new Date().getDay());
  if (weekend && (online || views[nextWeek()]?.plan)) return nextWeek();
  return views[thisWeek()]?.plan || !views[nextWeek()]?.plan ? thisWeek() : nextWeek();
}
let shownDay = today();
function newDay() {
  if (shownDay === today()) return;
  shownDay = today();
  week = startWeek();
}
async function run(work, ok) {
  try { const r = await work(); if (ok) toast(ok); return r ?? true; }
  catch (e) { toast(e.message); return null; }
}
const planCall = async (path, body, ok) => {
  const v = await run(() => api(path, { week, ...body }), ok);
  changes++;
  if (v) { setView(v); render(); }
  return v;
};

let toastTimer;
function toast(text) {
  // Ein offener Dialog liegt über allem, deshalb zieht die Meldung dorthin um.
  (sheet.open ? sheet : document.body).append(toastBox);
  toastBox.textContent = text; toastBox.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastBox.classList.remove("show"), 3000 + text.length * 45);
}

// ---------- Was jemand nicht verträgt, wird in gemeinsamen Gerichten ersetzt (wie cooked() in planner.py) ----------
function cooked(i) {
  const a = state.articles[i.a], milk = a?.milk, has = (x) => state.avoided.includes(x);
  // Ein Ersatz zählt nur, wenn er nicht selbst enthält, was er ersetzen soll.
  const to = (s, ...unfit) => s && state.articles[s.a] && !unfit.includes(state.articles[s.a].milk) ? { a: s.a, n: i.n * s.ratio, from: i.a } : null;
  if (has("milcheiweiss") && ["kuh", "laktosefrei"].includes(milk)) return to(a.swap, "kuh", "laktosefrei");
  if (has("laktose") && milk === "kuh") return to(a.swap_lf, "kuh") || to(a.swap, "kuh", "laktosefrei");
  return { a: i.a, n: i.n };
}
const gone = (i) => { const c = cooked(i); return !c || state.dislikes.includes(i.a) || state.dislikes.includes(c.a); };

// Wann es warm gibt: aus der gespeicherten Woche, ältere kennen nur abends.
const warmAt = (v) => v?.warm || state.settings.warm || "evening";
const otherMeal = (meal) => meal === "noon" ? "evening" : "noon";

// ---------- Seiten ----------
const short = (x) => x.toLocaleDateString("de-DE", { day: "numeric", month: "numeric" });
function header(title) {
  const name = week === thisWeek() ? "Diese Woche" : week === nextWeek() ? "Nächste Woche" : title;
  return `<div class="head"><button class="arrow" data-do="week" data-by="-7" aria-label="Eine Woche zurück">‹</button>
    <h1>${name}<br><span class="span">${short(dateOf(week))} bis ${short(dateOf(week, 6))}</span></h1>
    <button class="arrow" data-do="week" data-by="7" aria-label="Eine Woche weiter">›</button></div>`;
}
// Wie auf dem Preisschild: große Euro, hochgestellte Cent.
const tag = (n) => euro(n).replace(/,(\d\d)/, "<sup>,$1</sup>");
function priceTag(v) {
  const left = state.settings.budget - v.shopping.total;
  return `<div class="price ${left < 0 ? "over" : ""}"><b>${tag(v.shopping.total)}</b>
    <span>geschätzt, ${euro(Math.abs(left))}<br>${left < 0 ? "über" : "unter"} dem Budget</span></div>`;
}
function netLine() {
  if (!online) return `<p class="net off">Offline. Häkchen werden später übertragen${queue.length ? ` (${queue.length} offen)` : ""}.</p>`;
  if (!isSecureContext || !("serviceWorker" in navigator))
    return `<p class="net off">Über diese Adresse startet die Liste ohne WLAN nicht. <button class="btn" data-do="offline-help">Offline einrichten</button></p>`;
  if (queue.length) return `<p class="net off">${queue.length} Änderungen sind noch nicht beim Server angekommen. Die App versucht es weiter.</p>`;
  const at = new Date(synced).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  return `<p class="net">Offline verfügbar, Stand ${at} Uhr</p>`;
}
const noPlan = () => `<p class="empty">Für diese Woche gibt es noch keinen Plan.</p>
  <div class="row"><button class="btn main" data-do="create">Plan erstellen</button><button class="btn" data-do="who">Wer ist da?</button></div>`;

const pages = {
  woche() {
    const v = views[week];
    if (!v) return header("Woche") + `<p class="empty">Diese Woche ist auf dem Gerät noch nicht gespeichert.</p>`;
    if (!v.plan) return header("Woche") + noPlan();
    const all = state.members.length, auto = state.auto_state, warm = warmAt(v), second = otherMeal(warm);
    // Seit 0.4 gibt es abends nur noch einen Betrag. Ältere, schon eingekaufte Wochen haben feste Brotzeiten.
    const supper = v.shopping.supper?.[0], free = warm === "noon" && !v.suppers?.some(Boolean);
    const days = v.plan.days.map((id, i) => {
      const r = state.recipes[id], here = v.people[warm][i], date = dateOf(week, i);
      const without = r ? r.items.filter((x) => x.opt && gone(x)).map((x) => state.articles[x.a]?.name) : [];
      const now = iso(date) === today();
      return `<button class="day ${now ? "today" : iso(date) < today() ? "past" : ""}" data-do="day" data-i="${i}">
        <span class="wd">${DAYS[i].slice(0, 2)}<small>${short(date)}</small></span>
        <span><span class="dish">${r ? esc(r.name) : here ? "Kein Gericht geplant" : `${WARM[warm]} niemand da`}</span>
        ${now && r ? `<span class="how">${KINDS[r.kind]}, ${r.minutes} Minuten</span>` : ""}
        ${here && here !== all ? `<span class="badge">für ${here}</span>` : ""}
        ${r?.items.some((x) => !x.opt && !cooked(x)) ? `<span class="soft"><b>Nicht für alle verträglich</b>, für eine Zutat fehlt der Ersatz</span>` : ""}
        ${without.length ? `<span class="soft">Ohne ${esc(without.join(", "))}</span>` : ""}
        ${free && v.people[second][i] === v.people[warm][i] ? "" : `<span class="soft">${WARM[second]}: ${esc(v.lunches[i])}${v.people[second][i] && v.people[second][i] !== all ? ` (für ${v.people[second][i]})` : ""}</span>`}</span></button>`;
    }).join("");
    return `${header("Woche")}
      ${auto.error ? `<p class="net off">Der Mailversand hat nicht geklappt: ${esc(auto.error)}</p>` : ""}
      ${online ? "" : netLine()}${priceTag(v)}
      ${state.avoid_known === false ? `<p class="net off">Verträgt bei euch jemand keine Laktose oder kein Kuhmilcheiweiß? <button class="btn" data-do="members">Einstellen</button></p>` : ""}
      <div class="card days">${days}</div>
      ${supper ? `<p class="soft">Abends gibt es Brotzeit, was ihr mögt. Dafür sind ${euro(supper.price)} eingeplant.</p>` : ""}
      <div class="row"><button class="btn" data-do="who">Wer ist da?</button>
        <button class="btn" data-do="again">Neu zusammenstellen</button>
        <button class="btn" data-do="send">Per Mail schicken</button></div>
      <h2>So ausgewogen ist die Woche</h2>
      <div class="card">${v.balance.map((b) => `<div class="bal ${b.ok ? "" : "miss"}"><span class="mark" aria-label="${b.ok ? "passt" : "passt nicht"}">${b.ok ? "✓" : "!"}</span><span>${esc(b.name)}</span><span class="val">${esc(b.value)}</span></div>`).join("")}</div>
      <p class="soft">Angelehnt an die Empfehlungen der Deutschen Gesellschaft für Ernährung. 550 g Obst und Gemüse am Tag gelten für Erwachsene, Kinder brauchen weniger.</p>
      ${v.boxes.length ? `<h2>Ideen für Pausenbox und Snack</h2><div class="card"><ul class="plain">${v.boxes.map((b) => `<li>${esc(b)}</li>`).join("")}</ul></div><p class="soft">Alles dafür steht schon im Grundeinkauf.${state.avoided.includes("milcheiweiss") ? " Wer kein Kuhmilcheiweiß verträgt, nimmt Käse, Joghurt, Quark, Milch und Butter in der pflanzlichen Variante." : ""}</p>` : ""}`;
  },

  einkauf() {
    const v = views[week];
    if (!v) return header("Einkauf") + `<p class="empty">Diese Liste ist auf dem Gerät noch nicht gespeichert.</p>`;
    if (!v.plan) return header("Einkauf") + noPlan();
    const done = new Set(v.plan.checked), s = v.shopping;
    const buy = (rows) => rows.filter((r) => !r.stock);
    const row = (r) => done.has(r.key) && hideDone ? "" : `<label class="item ${done.has(r.key) ? "done" : ""}">
      <input type="checkbox" data-check="${esc(r.key)}" data-amount="${r.amount ?? ""}" ${done.has(r.key) ? "checked" : ""}>
      <span class="nm">${esc(r.name)}<small>${esc([r.missing && !done.has(r.key) ? `noch ${r.missing}, insgesamt ${r.qty}` : r.qty, r.for?.filter((x) => x !== "Grundeinkauf").join(", "), r.key === "s:brotzeit" && "Brot, Belag, Gemüse und Knabberei nach Wahl", r.check && "Zutaten auf Milch prüfen"].filter(Boolean).join(" · "))}</small></span>
      <span class="pr">${r.price ? euro(r.price) : ""}</span>
      ${r.id ? `<button data-do="drop-extra" data-id="${esc(r.id)}" aria-label="${esc(r.name)} löschen">✕</button>` : ""}</label>`;
    const groups = (rows) => {
      const cats = [...new Set(rows.map((r) => r.cat))];
      return cats.map((c) => {
        const html = rows.filter((r) => r.cat === c).map(row).join("");
        return html ? `<section class="aisle" data-aisle="${state.categories?.indexOf(c)}"><h3>${esc(c)}</h3><div class="card">${html}</div></section>` : "";
      }).join("");
    };
    const fresh = buy(s.main).filter((r) => !r.staple), staples = buy(s.main).filter((r) => r.staple), fixed = s.fixed || [];
    const supper = s.supper || [], paid = s.shares || [], stocked = s.stocked || [];
    const all = [...buy(s.main), ...buy(s.mid), ...supper, ...fixed, ...s.extras], count = all.filter((r) => done.has(r.key)).length;
    const stock = [...new Set([...s.main, ...s.mid].filter((r) => r.stock).map((r) => r.name))];
    return `${header("Einkauf")}${netLine()}${priceTag(v)}
      <div class="meter"><i data-w="${all.length ? 100 * count / all.length : 0}"></i></div>
      <p class="soft">${count} von ${all.length} im Wagen</p>
      ${v.paid != null ? `<p>Laut Kassenbon bezahlt: <b>${euro(v.paid)}</b></p>` : ""}
      <label class="check"><input type="checkbox" data-hide ${hideDone ? "checked" : ""}> Erledigtes ausblenden</label>
      ${groups(fresh)}
      ${staples.length ? `<h2>Grundzutaten</h2><p class="soft">So viel braucht ihr diese Woche. Hake ab, was noch reicht. Zum Preis zählt nur dieser Anteil, nicht die ganze Packung.</p><div class="card">${staples.map(row).join("")}</div>` : ""}
      ${buy(s.mid).length ? `<h2>Nachkauf zur Wochenmitte</h2>${groups(buy(s.mid))}` : ""}
      <h2>Außerdem</h2>
      ${supper.length + fixed.length + s.extras.length ? `<div class="card">${[...supper, ...fixed, ...s.extras].map(row).join("")}</div>` : ""}
      <form data-form="extra"><div class="edit"><input name="name" placeholder="Zum Beispiel Windeln" aria-label="Artikel" maxlength="120" required>
        <input name="price" inputmode="decimal" placeholder="€" aria-label="Preis"><button class="btn" aria-label="Hinzufügen">+</button></div></form>
      ${paid.length ? `<h2>Schon bezahlt</h2><p class="soft">Der Anteil dieser Woche an euren Großeinkäufen zählt oben mit.</p><div class="card">${paid.map((x) => `<div class="line"><span>${esc(x.name)}</span><span>${euro(x.price)}</span></div>`).join("")}</div>` : ""}
      ${stocked.length ? `<p class="soft">Vom Monatsvorrat: ${esc(stocked.map((x) => `${x.name} ${x.qty}`).join(", "))}</p>` : ""}
      ${stock.length ? `<p class="soft">Aus dem Vorrat: ${esc(stock.join(", "))}</p>` : ""}
      <h2>Nach dem Einkauf</h2>
      ${v.plan.done ? `<p>Der Einkauf ist erledigt. Die App ändert diese Woche nicht mehr von allein.</p><button class="btn" data-do="shop-done">Doch noch nicht erledigt</button>`
        : `<p class="soft">Danach bleibt die Woche, wie sie ist, auch wenn sich Preise oder Vorlieben ändern. Von Hand kannst du weiter alles ändern.</p><button class="btn main" data-do="shop-done" data-on="1">Einkauf erledigt</button>`}
      ${buyButtons()}`;
  },

  rezepte() {
    const q = search.toLowerCase();
    const list = Object.values(state.recipes).filter((r) => r.name.toLowerCase().includes(q) ||
      r.items.some((i) => state.articles[i.a]?.name.toLowerCase().includes(q))).sort((a, b) => a.name.localeCompare(b.name, "de"));
    return `<div class="head"><h1>Rezepte</h1><button class="btn main" data-do="recipe-edit">Neu</button></div>
      <p class="soft">${state.usable} von ${Object.keys(state.recipes).length} Gerichten kommen für die Planung infrage.</p>
      <input type="search" data-search placeholder="Gericht oder Zutat suchen" aria-label="Suche" value="${esc(search)}">
      <h2></h2><div class="card" id="recipes">${list.map((r) => `<button class="link ${usable(r) ? "" : "off"}" data-do="recipe" data-id="${esc(r.id)}">
        <span><span class="t">${esc(r.name)}</span><span class="soft">${KINDS[r.kind]}, ${r.minutes} Minuten${kcal(r)}${usable(r) ? "" : ", wird nicht eingeplant"}</span></span></button>`).join("") || `<p class="empty">&nbsp; Nichts gefunden.</p>`}</div>`;
  },

  auswertung() {
    const known = (id) => state.recipes[id], at = (id) => state.ratings[id]?.v, name = (id) => esc(known(id).name);
    const times = (id) => state.eaten[id] ? `${state.eaten[id].n}× gegessen` : "noch nicht gegessen";
    const list = (v) => Object.keys(state.ratings).filter((id) => at(id) === v && known(id)).sort((a, b) => (state.eaten[b]?.n || 0) - (state.eaten[a]?.n || 0));
    const rows = (ids) => `<div class="card">${ids.map((id) => `<button class="link" data-do="recipe" data-id="${esc(id)}"><span>${name(id)}<span class="soft">${times(id)}</span></span></button>`).join("")}</div>`;
    const open_ = Object.keys(state.eaten).filter((id) => known(id) && !at(id)).sort((a, b) => state.eaten[b].last.localeCompare(state.eaten[a].last)).slice(0, 7);
    const good = list("gut"), flops = list("schlecht"), { reports, proposals, error } = state.insights, last = reports.at(-1), m = state.months[0], ai = state.ai, key = state.settings.ai.has_key;
    const rated = Object.keys(state.ratings).length;
    return `<h1>Auswertung</h1>
      ${open_.length ? `<h2>Wie hat es geschmeckt?</h2><div class="card">${open_.map((id) => `<div class="rate"><b>${name(id)}</b><span class="soft"> am ${when(state.eaten[id].last)}</span>${tasteButtons(id)}</div>`).join("")}</div>`
        : rated ? "" : `<p class="empty">Hier erscheinen eure Gerichte, sobald der erste geplante Tag vorbei ist. Bewerten kannst du auch jedes Rezept und jeden Tag im Plan.</p>`}
      ${good.length ? `<h2>Lieblingsgerichte</h2>${rows(good.slice(0, 10))}` : ""}
      ${flops.length ? `<h2>Schmeckt uns nicht</h2><p class="soft">Diese Gerichte plant die App nicht mehr ein.</p>${rows(flops.slice(0, 10))}` : ""}
      ${m ? `<h2>Ausgaben</h2><div class="card">${state.months.filter((x, i) => !i || x.total).map((x) => `<div class="line sum"><span>${new Date(x.month + "-15T12:00").toLocaleDateString("de-DE", { month: "long", year: "numeric" })}</span><span>${euro(x.total)} von ${euro(x.budget)}</span></div>${Object.entries(x.shops).sort((a, b) => b[1] - a[1]).map(([shop, sum]) => `<div class="line"><span>${esc(shop)}</span><span>${euro(sum)}</span></div>`).join("")}`).join("")}
        ${state.buys.length ? `<button class="link" data-do="buys"><span>Alle Einkäufe ansehen</span></button>
        <button class="link" data-do="history"><span><span class="t">Preisverlauf</span><span class="soft">Was teurer oder günstiger geworden ist</span></span></button>` : ""}</div>
      <p class="soft">Gezählt wird, was du als Kassenbon oder Einkauf einträgst.</p>${buyButtons()}` : ""}
      <h2>Monatsauswertung</h2>
      ${last ? `<div class="card pad"><p>${esc(last.text)}</p><p class="soft">Vom ${when(last.at)}, Kosten ${usd(last.usd)}</p></div>` : `<p class="soft">Einmal im Monat schaut sich Claude eure Bewertungen an, beschreibt, was gut ankommt, und schlägt neue Gerichte vor.</p>`}
      ${error ? `<p class="net off">Die letzte automatische Auswertung hat nicht geklappt: ${esc(error)}</p>` : ""}
      ${key ? `<div class="row"><button class="btn" data-do="report" ${rated < 3 ? "disabled" : ""}>Jetzt auswerten</button></div>${rated < 3 ? `<p class="soft">Dafür braucht es mindestens drei bewertete Gerichte.</p>` : ""}` : `<div class="row"><button class="btn" data-do="ai">KI-Zugang einrichten</button></div>`}
      ${proposals.length ? `<h2>Neue Vorschläge</h2><div class="card">${proposals.map((x) => `<button class="link" data-do="proposal" data-id="${esc(x.id)}"><span><span class="t">${esc(x.recipe.name)}</span><span class="soft">${KINDS[x.recipe.kind]}, ${x.recipe.minutes} Minuten. ${esc(x.why)}</span></span></button>`).join("")}</div>` : ""}
      ${key ? `<h2>KI-Kosten</h2>${creditLine()}<div class="card"><div class="line"><span>Diesen Monat</span><span>${usd(ai.month)}</span></div>
        <div class="line"><span>Restguthaben, berechnet</span><span>${ai.left == null ? "noch keine Aufladung" : usd(Math.max(0, ai.left))}</span></div>
        <button class="link" data-do="credit"><span>Aufladung eintragen oder Stand abgleichen</span></button></div>` : ""}`;
  },

  mehr() {
    const { auto, mail, budget } = state.settings, last = state.auto_state;
    const link = (act, title, text) => `<button class="link" data-do="${act}"><span>${title}<span class="soft">${esc(text)}</span></span></button>`;
    const names = state.dislikes.map((a) => state.articles[a]?.name).filter(Boolean);
    return `<h1>Mehr</h1><h2>Eure Familie</h2><div class="card">
      ${link("dislikes", "Was nicht schmeckt", names.join(", ") || "Noch nichts ausgewählt")}
      ${link("members", "Haushalt und Unverträglichkeiten", [state.members.map((m) => m.name).join(", "), ...state.avoided.map((x) => AVOID[x])].join(", "))}</div>
      <h2>Planung</h2><div class="card">
      ${link("rules", "Budget und Regeln", `${euro(budget)} pro Woche, höchstens ${state.settings.max_meat}× Fleisch, ${state.settings.fish}× Fisch`)}
      ${link("warm", "Warme Hauptmahlzeit", state.settings.warm === "noon" ? "Mittags, abends gibt es Brotzeit" : "Abends, mittags gibt es Reste")}
      ${state.settings.warm === "noon" ? link("supper", "Brotzeit am Abend", state.settings.supper_own == null ? `Mittelwert, ${euro(state.supper || 0)} pro Woche, wenn alle da sind` : `Eigener Betrag, ${euro(state.settings.supper_own)} pro Woche, wenn alle da sind`) : ""}
      ${link("auto", "Automatisch planen", auto.on ? `Jeden ${DAYS[auto.weekday]} um ${auto.time} Uhr` : "Aus")}
      ${link("mail", "Mailversand", mail.on ? `An ${mail.to.join(", ")}` : "Noch nicht eingerichtet")}
      ${link("offline-help", "Offline im Laden", isSecureContext ? "Auf diesem Gerät möglich" : "Noch nicht eingerichtet")}</div>
      ${last.last ? `<p class="soft">Letzter automatischer Lauf: ${new Date(last.last).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" })}${last.mailed ? ", Mail verschickt" : last.error ? ", Mail fehlgeschlagen" : ", ohne Mail"}.</p>` : ""}
      <h2>Einkauf</h2><div class="card">
      ${link("fixed", "Feste Posten", state.fixed.filter((f) => f.on).map((f) => `${f.name} ${euro(f.price)}`).join(", ") || "Keine")}
      ${link("base", "Grundeinkauf", `${state.base.main.length} Artikel jede Woche, ${state.base.mid.length} zur Wochenmitte`)}
      ${link("bulk", "Großmarkt und Monatsvorrat", state.settings.bulk.on ? `Vergleich mit ${state.settings.bulk.name}` : "Vergleich ist aus")}
      ${link("buys", "Einkäufe und Kassenbons", state.buys.length ? `${state.buys.length} eingetragen` : "Noch keiner eingetragen")}
      ${link("prices", "Preise der Märkte", priceLine())}
      ${link("articles", "Artikel, Preise und Vorrat", `${Object.keys(state.articles).length} Artikel`)}</div>
      <h2>KI</h2><div class="card">${link("ai", "KI-Zugang", state.settings.ai.has_key ? `${state.ai_models?.[state.settings.ai.model] || ""}, eingerichtet` : "Aus. Für Kassenbon und Monatsauswertung")}</div>
      <h2>Daten</h2><div class="card">
      ${link("backups", "Sicherung", state.backups.length ? `Zuletzt am ${stamp(state.backups[0].at)}` : "Noch keine Sicherung")}</div>
      <p class="soft">Nährwerte: Max Rubner-Institut (2025), <a href="https://www.blsdb.de" target="_blank" rel="noopener">Bundeslebensmittelschlüssel 4.0</a>, DOI 10.25826/Data20251217-134202-0, Lizenz <a href="https://creativecommons.org/licenses/by/4.0/deed.de" target="_blank" rel="noopener">CC BY 4.0</a>. Auszug, gerundet und auf Portionen umgerechnet.</p>
      <p class="soft">Preise: Aldi Süd von aldi-sued.de, übrige Märkte von <a href="https://prices.openfoodfacts.org" target="_blank" rel="noopener">Open Prices</a>, © Open Food Facts und Mitwirkende, Lizenz <a href="https://opendatacommons.org/licenses/odbl/1-0/" target="_blank" rel="noopener">ODbL</a>.</p>
      <p class="soft">Schrift: Sofia Sans, Lizenz <a href="https://openfontlicense.org" target="_blank" rel="noopener">OFL 1.1</a>.</p>
      <p class="soft">Wochenplan ${esc(state.version || "")}</p>`;
  },
};
const tasteButtons = (id) => `<div class="taste" role="group" aria-label="Bewertung">${Object.entries(TASTE).map(([v, t]) => `<button data-do="rate" data-id="${esc(id)}" data-v="${v}" aria-pressed="${state.ratings[id]?.v === v}">${t}</button>`).join("")}</div>`;
const buyButtons = () => `<div class="row"><label class="btn file">Kassenbon fotografieren<input type="file" accept="image/*" multiple data-receipt></label><button class="btn" data-do="buy">Einkauf eintragen</button></div>`;
const creditLine = () => state.ai.left != null && state.ai.left < 1 ? `<p class="net off">Das KI-Guthaben ist fast aufgebraucht. <a href="${BILLING}" target="_blank" rel="noopener">Bei Anthropic aufladen</a></p>` : "";
const unitName = (a) => a.unit === "Stk" ? "Stück" : a.unit;
const kcal = (r) => state.nutrition?.[r.id] ? `, ca. ${Math.round(state.nutrition[r.id].adult[0] / 10) * 10} kcal` : "";
const usable = (r) => r.active && !r.items.some((i) => !i.opt && gone(i));
const when = (x) => new Date(x.length > 10 ? x : x + "T12:00").toLocaleDateString("de-DE", { day: "numeric", month: "numeric", year: "2-digit" });
const stamp = (x) => new Date(x).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" });
function priceLine() {
  const p = state.price_state;
  if (p.running) return "Preise werden gerade geprüft";
  return p.last ? `Zuletzt geprüft am ${when(p.last)}` : "Noch nicht geprüft";
}

const drawBars = (root) => $$("[data-w]", root).forEach((x) => { x.style.width = x.dataset.w + "%"; });
function render() {
  if (!state) {
    view.innerHTML = `<p class="empty">Keine Verbindung zum Server, und auf diesem Gerät ist noch kein Plan gespeichert.</p><button class="btn main" data-do="reload">Erneut versuchen</button>`;
    return;
  }
  week ??= startWeek();
  view.innerHTML = pages[tab]();
  drawBars(view);
  $$("#tabs button").forEach((b) => b.dataset.tab === tab ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
}
// Beim Hintergrundabgleich nichts neu zeichnen, während jemand tippt.
function softRender() {
  if (!sheet.open) newDay();
  if (!sheet.open && !view.contains(document.activeElement?.closest?.("input:not([type=checkbox])"))) render();
}

// ---------- Dialoge ----------
let form = null; // Arbeitsstand des offenen Dialogs
function open(title, html) {
  sheet.innerHTML = `<div class="top"><h2>${esc(title)}</h2><button class="btn" data-do="close">Schließen</button></div>${html}`;
  if (!sheet.open) sheet.showModal();
  sheet.scrollTop = 0;
}
const field = (label, name, value, attrs = "") => `<label class="field"><span>${label}</span><input name="${name}" value="${esc(value)}" ${attrs}></label>`;
const options = (map, chosen) => Object.entries(map).map(([k, v]) => `<option value="${esc(k)}" ${k === String(chosen) ? "selected" : ""}>${esc(v)}</option>`).join("");
const save = `<div class="row"><button class="btn main">Speichern</button></div>`;
const values = (f) => Object.fromEntries(new FormData(f));

function nutritionTable(n, title) {
  if (!n) return "";
  const show = (x, i, w) => i ? Math.round(x * w) : Math.round(x * w / 10) * 10;
  return `<h3>${title}</h3>
    <div class="card"><table class="nutri"><tr><th></th>${Object.values(SIZES).map((s) => `<th>${s}</th>`).join("")}</tr>
    ${["Energie", "Eiweiß", "Kohlenhydrate", "Fett", "Ballaststoffe"].map((name, i) => `<tr><th>${name} <small>${i ? "g" : "kcal"}</small></th>${Object.keys(SIZES).map((k) => `<td>${show(n.adult[i], i, state.portions[k])}</td>`).join("")}</tr>`).join("")}</table></div>
    <p class="soft">Richtwerte, berechnet aus den rohen Zutaten. ${n.missing.length ? `Ohne ${esc(n.missing.join(", "))}, dafür fehlen Werte.` : "Je nach Marke und Portion weicht das ab."}</p>`;
}
const people = (n) => n === 1 ? "eine Person" : `${n} Personen`;
const ingredient = (i, factor) => {
  const a = state.articles[i.a]; if (!a) return "";
  const use = cooked(i), b = state.articles[use?.a] || a, skip = i.opt && gone(i);
  const text = `${amount((use?.n ?? i.n) * factor, b.unit)} ${esc(b.name)}`;
  if (skip) return `<li><s>${text}</s> weglassen</li>`;
  return `<li>${text}${use ? use.from ? ` <span class="soft">statt ${esc(a.name)}</span>` : "" : " <b>wird nicht vertragen, Ersatz fehlt</b>"}${use && state.avoided.length && b.milk === "pruefen" ? ` <span class="soft">(Zutaten auf Milch prüfen)</span>` : ""}</li>`;
};
// Feste Brotzeit aus einer Woche, die schon vor Version 0.4 eingekauft war.
function supperBody(s, factor, count) {
  return `<h2>Abends: Brotzeit</h2><p>${esc(s.name)}</p><h3>Zutaten für ${people(count)}</h3>
    <div class="card"><ul class="plain">${s.items.map((i) => { const a = state.articles[i.a]; return a ? `<li>${amount(i.n * factor, a.unit)} ${esc(a.name)}${state.avoided.length && a.milk === "pruefen" ? ` <span class="soft">(Zutaten auf Milch prüfen)</span>` : ""}</li>` : ""; }).join("")}</ul></div>
    ${nutritionTable(s.nutrition, "Nährwerte pro Portion Brotzeit")}`;
}
// at: {factor, people, rest} rechnet die Mengen auf die Esser eines Tages um, ohne at gelten sie für alle.
function recipeBody(r, at, nutrition = state.nutrition?.[r.id]) {
  const home = state.members.reduce((sum, m) => sum + (state.portions[m.kind] || 1), 0) / 4.2; // Rezepte gelten für 4,2 Portionen
  const sweet = r.kind === "suess", noon = (at?.warm || state.settings.warm) === "noon";
  // Mittags gibt es keine Reste, deshalb reichen zwei Drittel. Süße Gerichte sind immer ohne Reste gerechnet.
  const factor = at?.factor || home * (noon && !sweet ? 2 / 3 : 1);
  const steps = esc(r.steps).replace(/\{(\d+(?:[.,]\d+)?) (g|ml)\}/g, (_, n, unit) => amount(parseFloat(n.replace(",", ".")) * factor, unit));
  const who = at?.factor ? `Zutaten für ${people(at.people)} am ${noon ? "Mittag" : "Abend"}${sweet || !at.rest ? "" : ` und Reste für ${at.rest === 1 ? "eine" : at.rest} am nächsten Mittag`}`
    : `Zutaten, wenn alle da sind${sweet || noon ? "" : ", samt Resten für mittags"}`;
  return `<p class="soft">${KINDS[r.kind]}, ${r.minutes} Minuten${r.months.length ? `, Saison: ${r.months.map((m) => MONTHS[m - 1]).join(", ")}` : ""}</p>
    <h3>${who}</h3>
    <div class="card"><ul class="plain">${r.items.map((i) => ingredient(i, factor)).join("")}</ul></div>
    ${r.items.some((i) => cooked(i)?.from) ? `<p class="soft">In der Zubereitung sind mit Milch, Butter, Sahne, Quark und Käse die Ersatzprodukte aus der Liste gemeint.</p>` : ""}
    ${r.steps ? `<h3>Zubereitung</h3><p>${steps}</p>` : ""}
    ${nutritionTable(nutrition, `Nährwerte pro Portion am ${noon ? "Mittag" : "Abend"}`)}`;
}

function drawWho() {
  const { table, meal } = form;
  open("Wer ist da?", `<p class="soft">Woche vom ${short(dateOf(week))} bis ${short(dateOf(week, 6))} Danach richten sich Mengen und Preise. Ein Tipp auf Namen oder Tag schaltet die ganze Reihe um.</p>
    <div class="seg"><button data-do="who-meal" data-m="noon" aria-pressed="${meal === "noon"}">Mittags</button><button data-do="who-meal" data-m="evening" aria-pressed="${meal === "evening"}">Abends</button></div>
    <table class="who"><tr><th></th>${state.members.map((m) => `<th><button data-do="who-col" data-id="${m.id}">${esc(m.name)}</button></th>`).join("")}<th><button disabled>Gäste</button></th></tr>
    ${DAYS.map((d, i) => `<tr><th><button data-do="who-row" data-i="${i}" aria-label="${d} umschalten">${d.slice(0, 2)}</button></th>${state.members.map((m) => {
      const here = !table[meal][i].includes(m.id);
      return `<td><button data-do="who-cell" data-i="${i}" data-id="${m.id}" aria-pressed="${here}" aria-label="${esc(m.name)}, ${d}">${here ? "✓" : "–"}</button></td>`;
    }).join("")}<td><button data-do="who-guest" data-i="${i}" aria-label="Gäste am ${d}: ${table[meal + "_guests"][i]}">${table[meal + "_guests"][i] ? "+" + table[meal + "_guests"][i] : "0"}</button></td></tr>`).join("")}</table>
    <div class="row"><button class="btn main" data-do="who-save">Für diese Woche speichern</button>
    <button class="btn" data-do="who-standard">Als Standardwoche speichern</button>
    ${views[week]?.own_presence ? `<button class="btn" data-do="who-reset">Zurück zur Standardwoche</button>` : ""}</div>`);
}

const lists = {
  recipe: { rows: () => form.items, extra: true },
  main: { rows: () => form.main }, mid: { rows: () => form.mid },
};
function rowsHtml(kind) {
  const names = Object.fromEntries(Object.values(state.articles).sort((a, b) => a.name.localeCompare(b.name, "de")).map((a) => [a.id, a.name]));
  return `<div data-list="${kind}">${lists[kind].rows().map((r, i) => `<div class="edit" data-i="${i}">
    <select data-f="a" aria-label="Artikel">${options(names, r.a)}</select>
    <input data-f="n" inputmode="decimal" value="${esc(num(r.n))}" aria-label="Menge"><button type="button" data-do="row-del" aria-label="Zeile löschen">✕</button>
    <span class="unit soft">${unitText(r.a)}${lists[kind].extra ? ` <label><input type="checkbox" data-f="opt" ${r.opt ? "checked" : ""}> kann man weglassen</label>` : ""}</span></div>`).join("")}</div>
    <button type="button" class="btn" data-do="row-add" data-kind="${kind}">Artikel hinzufügen</button>`;
}
const unitText = (a) => { const x = state.articles[a]; return x ? `Menge in ${x.unit === "Stk" ? "Stück" : x.unit}, Packung: ${num(x.pack)} ${x.unit === "Stk" ? "Stück" : x.unit}` : ""; };

function drawMembers() {
  open("Haushalt und Unverträglichkeiten", `<p class="soft">Die Portionsgröße bestimmt, wie viel eingeplant wird.</p><form data-form="members">
    ${form.members.map((m, i) => `<div class="edit" data-i="${i}"><input data-m="name" value="${esc(m.name)}" maxlength="30" aria-label="Name" class="wide" required>
      <button type="button" data-do="member-del" aria-label="${esc(m.name)} löschen">✕</button><span class="unit two"><select data-m="kind" aria-label="Portionsgröße">${options(SIZES, m.kind)}</select><select data-m="avoid" aria-label="Unverträglichkeit">${options({ "": "verträgt alles", ...AVOID }, m.avoid || "")}</select></span></div>`).join("")}
    <button type="button" class="btn" data-do="member-add">Person hinzufügen</button>
    <h3>Unverträglichkeiten, die für alle Gerichte gelten</h3>
    ${Object.entries(AVOID).map(([k, v]) => `<label class="check"><input type="checkbox" data-avoid="${k}" ${form.avoid.includes(k) ? "checked" : ""}> Jemand verträgt ${v}</label>`).join("")}
    <p class="soft">Gemeinsame Gerichte werden dann so geplant, dass sie für alle passen. Bei Kuhmilcheiweiß heißt das: pflanzlicher Ersatz für jedes Milchprodukt, denn laktosefreie Milch enthält weiter Milcheiweiß.</p>
    ${field("Pflanzlicher Anteil bei Milch, Joghurt, Käse und Co. im Grundeinkauf, in %", "plant_share", form.plant_share, "inputmode=numeric required")}
    <p class="soft">Der Anteil gilt, wenn jemand kein Kuhmilcheiweiß verträgt. Ersatz ersetzt Milch bei Kleinkindern nicht vollwertig. Besprecht das bei einer Allergie mit der Kinderarztpraxis und nehmt Drinks mit Calcium.</p>${save}</form>`);
}

function drawFixed() {
  open("Feste Posten", `<p class="soft">Diese Beträge zählen jede Woche ins Budget, und die Gerichte werden passend dazu ausgesucht. Die voreingestellten Beträge sind geschätzt.</p><form data-form="fixed">
    ${form.fixed.map((f, i) => `<div class="edit" data-i="${i}"><input data-x="name" value="${esc(f.name)}" maxlength="120" aria-label="Name" required>
      <input data-x="price" value="${esc(num(f.price))}" inputmode="decimal" placeholder="€" aria-label="Betrag in Euro" required>
      <button type="button" data-do="fixed-del" aria-label="${esc(f.name)} löschen">✕</button>
      <label class="unit check"><input type="checkbox" data-x="on" ${f.on ? "checked" : ""}> Jede Woche einrechnen</label></div>`).join("")}
    <button type="button" class="btn" data-do="fixed-add">Posten hinzufügen</button>${save}</form>`);
}

function drawBackups() {
  open("Sicherung", `<p class="soft">Die App sichert jeden Tag alle Pläne, Rezepte, Preise und Einstellungen auf deinem Server. Die letzten 14 Tage bleiben erhalten, danach eine Sicherung pro Woche für zwei Monate. Das Mailpasswort ist nicht dabei.</p>
    <p class="soft">Lade ab und zu eine Sicherung auf deinen PC herunter. Geht die Festplatte im Server kaputt, sind sonst auch die Sicherungen weg.</p>
    <div class="row"><button class="btn main" data-do="backup-now">Jetzt sichern</button><label class="btn file">Datei vom Gerät zurückholen<input type="file" accept=".json,application/json" data-backup></label></div>
    <div class="card">${state.backups.map((b) => `<div class="backup"><span>${stamp(b.at)}<span class="soft">${esc(b.kind)}</span></span>
      <button class="btn" data-do="backup-ask" data-name="${esc(b.name)}">Zurückholen</button><a class="btn" href="/api/backup/${esc(b.name)}" download="wochenplan_${esc(b.name)}">Herunterladen</a></div>`).join("") || `<p class="empty">&nbsp; Noch keine Sicherung.</p>`}</div>`);
}
function askRestore(what, body) {
  form = { restore: body };
  open("Sicherung zurückholen?", `<p>Pläne, Häkchen, Rezepte, Preise und Einstellungen werden durch den Stand aus ${esc(what)} ersetzt. Was danach geändert wurde, ist dann weg.</p>
    <p class="soft">Vorher sichert die App den jetzigen Stand, du kannst also zurück. Ein eingerichteter Mailversand bleibt, wie er ist.</p>
    <div class="row"><button class="btn main" data-do="backup-restore">Zurückholen</button><button class="btn" data-do="backups">Abbrechen</button></div>`);
}

async function saveState(path, body, ok) {
  const s = await run(() => api(path, body), ok);
  if (!s) return null;
  setState(s); await refresh(); render();
  return s;
}
function tasteResult(r) {
  if (!r) return;
  const text = r.changed.length ? `Umgeplant: ${r.changed.join(", ")}.` : "Gespeichert. An den nächsten Tagen passt schon alles.";
  toast(r.kept ? "Gespeichert. Wo schon Artikel abgehakt sind, bleibt der Plan unverändert." : text);
}
const settingsBody = (change) => {
  const s = structuredClone(state.settings);
  s.mail.to = s.mail.to.join(", ");
  change(s);
  return s;
};

const actions = {
  reload: async () => { await refresh(); render(); },
  close: () => sheet.close(),
  week: async (b) => {
    week = iso(dateOf(week, Number(b.dataset.by)));
    render();
    try { setView(await api("plan?week=" + week)); } catch (e) { if (!(e instanceof Offline)) toast(e.message); }
    render();
  },
  create: () => planCall("plan/create", {}),
  again: () => {
    open("Neu zusammenstellen?", `<p>Alle sieben Gerichte werden neu ausgewählt. Häkchen auf der Einkaufsliste bleiben, solange die Menge reicht. Einzelne Tage tauschst du mit einem Tipp auf den Tag.</p><div class="row"><button class="btn main" data-do="again-yes">Neu zusammenstellen</button></div>`);
  },
  "again-yes": async () => { if (await planCall("plan/create", { replace: true })) sheet.close(); },
  send: async (b) => {
    b.disabled = true;
    if (!state.settings.mail.has_password) { b.disabled = false; return actions.mail(); }
    await run(() => api("mail/plan", { week }), "Der Plan ist verschickt."); b.disabled = false;
  },
  day: (b) => {
    const i = Number(b.dataset.i), id = views[week].plan.days[i], r = state.recipes[id];
    const v = views[week], factors = v.factors?.[r?.kind === "suess" ? "full" : "with_rest"], supper = v.suppers?.[i];
    const past = iso(dateOf(week, i)) < today(), missed = v.plan.missed?.includes(i);
    form = { day: i };
    open(r ? r.name : DAYS[i], `${r ? `<h3>Wie schmeckt es euch?</h3>${tasteButtons(id)}` : ""}${r && past ? `<label class="check"><input type="checkbox" data-missed ${missed ? "checked" : ""}> Das gab es an dem Tag nicht</label>` : ""}
      <div class="row"><button class="btn main" data-do="day-swap">Anderes Gericht</button><button class="btn" data-do="day-pick">Selbst aussuchen</button></div>
      ${r ? recipeBody(r, factors && { factor: factors[i], people: v.people[warmAt(v)][i], warm: warmAt(v), rest: v.people.rest[i] }) : ""}
      ${supper && v.factors.supper[i] ? supperBody(supper, v.factors.supper[i], v.people.evening[i]) : ""}
      <label class="field"><span>Mit einem anderen Tag tauschen</span><select data-move><option value="">${DAYS[i]}</option>${DAYS.map((d, k) => k === i ? "" : `<option value="${k}">${d}</option>`).join("")}</select></label>
      ${r ? `<div class="row"><button class="btn" data-do="day-none">Nicht kochen</button></div>` : ""}`);
  },
  "day-swap": async () => { if (await planCall("plan/day", { day: form.day })) actions.day({ dataset: { i: form.day } }); },
  "day-none": async () => { if (await planCall("plan/day", { day: form.day, recipe: "" })) sheet.close(); },
  "day-pick": () => {
    const list = Object.values(state.recipes).sort((a, b) => a.name.localeCompare(b.name, "de"));
    open(`Gericht für ${DAYS[form.day]}`, `<div class="card">${list.map((r) => `<button class="link ${usable(r) ? "" : "off"}" data-do="day-set" data-id="${esc(r.id)}"><span><span class="t">${esc(r.name)}</span><span class="soft">${KINDS[r.kind]}, ${r.minutes} Minuten${kcal(r)}</span></span></button>`).join("")}</div>`);
  },
  "day-set": async (b) => { if (await planCall("plan/day", { day: form.day, recipe: b.dataset.id })) sheet.close(); },
  rate: async (b) => {
    const { id, v } = b.dataset, value = state.ratings[id]?.v === v ? "" : v, inSheet = sheet.contains(b);
    const r = await saveState("rate", { id, value });
    if (!r) return;
    if (inSheet && value === "schlecht") sheet.close();
    else if (inSheet) b.closest(".taste").outerHTML = tasteButtons(id);
    if (value === "schlecht") tasteResult(r);
    else toast(value ? "Bewertung gespeichert." : "Bewertung entfernt.");
  },
  "shop-done": (b) => planCall("plan/done", { on: Boolean(b.dataset.on) }, b.dataset.on ? "Die Woche bleibt jetzt, wie sie ist." : "Die App passt die Woche wieder an."),
  "drop-extra": (b) => planCall("plan/extra", { remove: b.dataset.id }),

  who: () => { form = { table: structuredClone(views[week].presence), meal: warmAt(views[week]) }; drawWho(); },
  "who-meal": (b) => { form.meal = b.dataset.m; drawWho(); },
  "who-cell": (b) => {
    const t = form.table[form.meal], i = b.dataset.i, id = b.dataset.id;
    t[i] = t[i].includes(id) ? t[i].filter((x) => x !== id) : [...t[i], id];
    drawWho();
  },
  "who-col": (b) => {
    const t = form.table[form.meal], id = b.dataset.id, here = t.some((d) => !d.includes(id));
    t.forEach((d, i) => { t[i] = d.filter((x) => x !== id).concat(here ? id : []); });
    drawWho();
  },
  "who-row": (b) => {
    const t = form.table[form.meal], i = b.dataset.i, ids = state.members.map((m) => m.id);
    t[i] = t[i].length < ids.length ? ids : [];
    drawWho();
  },
  "who-guest": (b) => { const g = form.table[form.meal + "_guests"], i = b.dataset.i; g[i] = (g[i] + 1) % 9; drawWho(); },
  "who-save": async () => { if (await planCall("presence", { presence: form.table }, "Gespeichert. Mengen und Preise sind angepasst.")) sheet.close(); },
  "who-standard": async () => { if (await planCall("presence", { presence: form.table, standard: true }, "Das gilt jetzt für jede Woche ohne eigene Angaben.")) { sheet.close(); await refresh(); render(); } },
  "who-reset": async () => { if (await planCall("presence", { reset: true })) sheet.close(); },

  recipe: (b) => {
    const r = state.recipes[b.dataset.id];
    open(r.name, `<h3>Wie schmeckt es euch?</h3>${tasteButtons(r.id)}${r.active ? "" : `<p class="soft">Wird nicht eingeplant. Mit einer anderen Bewertung kommt es wieder dran.</p>`}
      ${recipeBody(r)}<div class="row"><button class="btn" data-do="recipe-edit" data-id="${esc(r.id)}">Bearbeiten</button></div>`);
  },
  "recipe-edit": (b) => {
    const r = state.recipes[b.dataset.id] || { name: "", kind: "veg", side: "", minutes: 30, months: [], items: [], steps: "", hint: "", active: true };
    form = structuredClone(r);
    open(r.id ? "Rezept bearbeiten" : "Neues Rezept", `<form data-form="recipe">${field("Name", "name", r.name, "required maxlength=120")}
      <div class="two"><label class="field"><span>Art</span><select name="kind">${options(KINDS, r.kind)}</select></label>${field("Minuten", "minutes", r.minutes, "inputmode=numeric required")}</div>
      ${field("Beilage (für die Abwechslung, z. B. nudeln)", "side", r.side, "maxlength=40")}
      <h3>Zutaten für 4,2 Erwachsenenportionen, mit Resten für eine zweite Mahlzeit</h3>${state.settings.warm === "noon" ? `<p class="soft">Weil es bei euch mittags warm gibt, plant die App ohne Reste und nimmt zwei Drittel davon, bei süßen Gerichten alles.</p>` : ""}${rowsHtml("recipe")}
      <label class="field"><span>Zubereitung (Mengen wie {800 g} oder {500 ml} rechnen sich um)</span><textarea name="steps">${esc(r.steps)}</textarea></label>
      ${save}
      ${r.id ? `<button type="button" class="btn bad" data-do="recipe-del" data-id="${esc(r.id)}">Rezept löschen</button>` : ""}</form>`);
  },
  "recipe-del": async (b) => { if (confirmTwice(b) && await saveState("recipe/delete", { id: b.dataset.id }, "Gelöscht.")) sheet.close(); },
  "row-add": (b) => { lists[b.dataset.kind].rows().push({ a: Object.values(state.articles)[0].id, n: 1 }); redrawRows(b.dataset.kind); },
  "row-del": (b) => { const k = b.closest("[data-list]").dataset.list; lists[k].rows().splice(b.closest("[data-i]").dataset.i, 1); redrawRows(k); },

  dislikes: () => {
    form = { dislikes: new Set(state.dislikes) };
    const skip = ["gemuese_angebot"];
    open("Was nicht schmeckt", `<p class="soft">Tippe an, was ihr nicht mögt. Gerichte, die ohne die Zutat nicht funktionieren, werden nicht mehr eingeplant. Bei den anderen wird sie weggelassen.</p>
      ${state.categories.map((c) => { const list = Object.values(state.articles).filter((a) => a.cat === c && !a.staple && !skip.includes(a.id)).sort((a, b) => a.name.localeCompare(b.name, "de"));
        return list.length ? `<h3>${esc(c)}</h3><div class="chips">${list.map((a) => `<button class="chip" data-do="dislike" data-id="${esc(a.id)}" aria-pressed="${form.dislikes.has(a.id)}">${esc(a.name)}</button>`).join("")}</div>` : ""; }).join("")}
      <p class="soft">Einzelne Gerichte sortierst du unter Rezepte mit „Schmeckt nicht“ aus.</p>
      <div class="row"><button class="btn main" data-do="dislikes-save">Speichern und Pläne anpassen</button></div>`);
  },
  dislike: (b) => { const s = form.dislikes, id = b.dataset.id; s.has(id) ? s.delete(id) : s.add(id); b.setAttribute("aria-pressed", s.has(id)); },
  "dislikes-save": async () => { const r = await saveState("dislikes", { articles: [...form.dislikes] }); if (r) { sheet.close(); tasteResult(r); } },

  members: () => { form = { members: structuredClone(state.members), avoid: [...state.avoid], plant_share: state.settings.plant_share }; drawMembers(); },
  "member-add": () => { form.members.push({ name: "", kind: "erwachsen", avoid: "" }); drawMembers(); },
  "member-del": (b) => { form.members.splice(b.closest("[data-i]").dataset.i, 1); drawMembers(); },

  fixed: () => { form = { fixed: structuredClone(state.fixed) }; drawFixed(); },
  "fixed-add": () => { form.fixed.push({ name: "", price: "", on: true }); drawFixed(); },
  "fixed-del": (b) => { form.fixed.splice(b.closest("[data-i]").dataset.i, 1); drawFixed(); },

  rules: () => { const s = state.settings; open("Budget und Regeln", `<form data-form="rules">${field("Budget pro Woche in €, samt fester Posten", "budget", num(s.budget), "inputmode=decimal required")}
    <div class="two">${field("Fleisch, höchstens pro Woche", "max_meat", s.max_meat, "inputmode=numeric required")}${field("Fisch pro Woche", "fish", s.fish, "inputmode=numeric required")}</div>
    <p class="soft">Außerdem achtet die App auf mindestens zwei Gerichte mit Hülsenfrüchten, höchstens ein süßes Hauptgericht und höchstens ein Fertigprodukt pro Woche. Einfache Gerichte bis 35 Minuten und alles, was ihr mit „Lecker“ bewertet, kommen öfter dran.</p>${save}</form>`); },
  warm: () => open("Warme Hauptmahlzeit", `<form data-form="warm">
    <label class="check"><input type="radio" name="warm" value="noon" ${state.settings.warm === "noon" ? "checked" : ""}> <span>Mittags<span class="soft"><br>Gekocht wird für den Mittag, abends gibt es Brotzeit nach Wahl. Dafür rechnet die App einen Betrag ein.</span></span></label>
    <label class="check"><input type="radio" name="warm" value="evening" ${state.settings.warm === "noon" ? "" : "checked"}> <span>Abends<span class="soft"><br>Gekocht wird für den Abend, die Reste gibt es am nächsten Mittag.</span></span></label>
    <p class="soft">Die geplanten Gerichte bleiben an ihren Tagen. Mengen, Einkaufsliste und Preise rechnen sich um.</p>${save}</form>`),
  auto: () => { const a = state.settings.auto; open("Automatisch planen", `<form data-form="auto"><label class="check"><input type="checkbox" name="on" ${a.on ? "checked" : ""}> Jede Woche automatisch planen</label>
    <div class="two"><label class="field"><span>Tag</span><select name="weekday">${options(Object.fromEntries(DAYS.map((d, i) => [i, d])), a.weekday)}</select></label>${field("Uhrzeit", "time", a.time, "type=time required")}</div>
    <p class="soft">Geplant wird die Woche ab dem nächsten Montag. Einen Plan, den du schon angelegt oder geändert hast, lässt die Automatik stehen. Ist der Mailversand an, geht der Plan danach raus.</p>${save}</form>`); },
  mail: () => { const m = state.settings.mail; open("Mailversand über iCloud", `<form data-form="mail">
    <p class="soft">Du brauchst ein app-spezifisches Passwort. Das erstellst du auf account.apple.com unter „Anmeldung und Sicherheit“. Es bleibt auf deinem Server.</p>
    ${field("Deine iCloud-Mailadresse", "user", m.user, "type=email autocomplete=off autocapitalize=off")}
    ${field("App-spezifisches Passwort", "password", "", `type=password autocomplete=new-password placeholder="${m.has_password ? "Gespeichert, leer lassen" : "xxxx-xxxx-xxxx-xxxx"}"`)}
    ${field("Empfänger (mehrere mit Komma)", "to", m.to.join(", "), "autocapitalize=off autocomplete=off")}
    ${field("Adresse der App für den Link in der Mail", "url", m.url || location.origin, "autocapitalize=off")}
    <label class="check"><input type="checkbox" name="on" ${m.on || !m.has_password ? "checked" : ""}> Plan automatisch per Mail schicken</label>
    <details><summary class="soft">Anderer Mailserver</summary><div class="two">${field("Server", "host", m.host)}${field("Port", "port", m.port, "inputmode=numeric")}</div></details>
    <div class="row"><button class="btn main">Speichern</button><button class="btn" name="test" value="1">Speichern und Testmail senden</button></div></form>`); },
  "offline-help": () => open("Offline im Laden", isSecureContext ? `<p>Diese Adresse ist sicher, die Liste funktioniert also auch ohne Netz.</p>
      <ol><li>Tippe in Safari auf „Teilen“ und dann auf „Zum Home-Bildschirm“.</li><li>Öffne die App einmal vom Home-Bildschirm, solange du Verbindung hast.</li><li>Öffne sie vor jedem Einkauf kurz mit Verbindung, damit der neueste Stand gespeichert ist.</li></ol>
      <p>Häkchen, die du ohne Netz setzt, werden übertragen, sobald die App den Server wieder erreicht.</p>`
    : `<p>iPhones speichern eine App nur, wenn sie über eine sichere Adresse mit https geöffnet wird. Diese Adresse hier ist nur im Heimnetz und ohne https.</p>
      <p>Die Lösung ist Tailscale auf dem Unraid-Server und auf dem iPhone. Die Schritte stehen in der <a href="https://github.com/SantaMuerte/wochenplan-app/blob/main/ANLEITUNG.md#2-einkaufsliste-offline-im-laden" target="_blank" rel="noopener">Anleitung unter „Einkaufsliste offline im Laden“</a>. Danach öffnest du die App über die Adresse, die mit https beginnt.</p>`),

  base: () => { form = structuredClone(state.base); open("Grundeinkauf", `<form data-form="base"><p class="soft">Mengen, wenn alle die ganze Woche da sind.</p><h3>Jede Woche</h3>${rowsHtml("main")}<h3>Nachkauf zur Wochenmitte</h3>${rowsHtml("mid")}${save}</form>`); },
  articles: () => open("Artikel und Preise", `<p class="soft">Artikel im Vorrat, zum Beispiel aus dem Großmarkt, stehen nicht auf der Einkaufsliste und kosten nichts.</p>
    <button class="btn main" data-do="article">Neuer Artikel</button>${state.categories.map((c) => { const l = Object.values(state.articles).filter((a) => a.cat === c).sort((a, b) => a.name.localeCompare(b.name, "de"));
      return l.length ? `<h3>${esc(c)}</h3><div class="card">${l.map((a) => `<button class="link" data-do="article" data-id="${esc(a.id)}"><span>${esc(a.name)}<span class="soft">${num(a.pack)} ${a.unit === "Stk" ? "Stück" : a.unit}${a.staple ? ", Grundzutat" : ""}${a.stock ? ", im Vorrat" : ""}, ${priceSource(a)}</span></span><span>${euro(a.price)}</span></button>`).join("")}</div>` : ""; }).join("")}`),
  article: (b) => {
    const a = state.articles[b.dataset.id] || { id: "", name: "", unit: "Stk", pack: 1, price: 0, cat: state.categories[0], milk: "pruefen" };
    form = { id: a.id };
    open(a.id ? a.name : "Neuer Artikel", `<form data-form="article">${field("Name", "name", a.name, "required maxlength=120")}
      <div class="two">${field("Packungsgröße", "pack", num(a.pack), "inputmode=decimal required")}<label class="field"><span>Einheit</span><select name="unit">${options({ Stk: "Stück", g: "Gramm", ml: "Milliliter" }, a.unit)}</select></label></div>
      <div class="two">${field("Preis pro Packung in €", "price", num(a.price), "inputmode=decimal required")}<label class="field"><span>Abteilung</span><select name="cat">${options(Object.fromEntries(state.categories.map((c) => [c, c])), a.cat)}</select></label></div>
      ${a.id ? `<label class="check"><input type="checkbox" name="auto" ${a.auto ? "checked" : ""}> Preis aus dem Mittelwert der Märkte</label>
      <button type="button" class="btn" data-do="article-prices" data-id="${esc(a.id)}">Preise je Markt ansehen und eintragen</button>` : ""}
      <label class="check"><input type="checkbox" name="stock" ${a.stock ? "checked" : ""}> Haben wir im Vorrat</label>
      <label class="check"><input type="checkbox" name="staple" ${a.staple ? "checked" : ""}> Grundzutat, eine Packung hält mehrere Wochen</label>
      <details ${a.id ? "" : "open"}><summary class="soft">Milch und Ersatz</summary><div class="two"><label class="field"><span>Enthält</span><select name="milk">${options({ "": "keine Milch", pruefen: "vielleicht Milch, prüfen", laktosefrei: "Kuhmilch, laktosefrei", kuh: "Kuhmilch mit Laktose" }, a.milk || "")}</select></label>
      <label class="field"><span>Pflanzlicher Ersatz</span><select name="swap">${options({ "": "keiner", ...Object.fromEntries(Object.values(state.articles).filter((x) => x.id !== a.id && !["kuh", "laktosefrei"].includes(x.milk)).sort((x, y) => x.name.localeCompare(y.name, "de")).map((x) => [" " + x.id, x.name])) }, a.swap ? " " + a.swap.a : "")}</select></label></div></details>
      <details><summary class="soft">Nährwerte je 100 g</summary><div class="two">${["Gramm je Stück, bei g und ml 1", "Kalorien (kcal)", "Eiweiß (g)", "Kohlenhydrate (g)", "Fett (g)", "Ballaststoffe (g)"].map((label, i) => field(label, "n" + i, a.nutri ? num(a.nutri[i]) : i || a.unit === "Stk" ? "" : 1, "inputmode=decimal")).join("")}</div></details>${save}
      ${a.id ? `<button type="button" class="btn bad" data-do="article-del" data-id="${esc(a.id)}">Artikel löschen</button>` : ""}</form>`);
  },
  supper: () => open("Brotzeit am Abend", `<p>Was abends auf den Tisch kommt, sucht ihr selbst aus. Ins Wochenbudget zählt dafür ein Betrag, passend zu den Personen, die abends da sind.</p>
    <p class="soft">Der Mittelwert liegt zurzeit bei ${euro(state.supper || 0)} pro Woche, wenn alle da sind. Er rechnet mit den aktuellen Preisen von Brot, Käse, Aufschnitt, Hummus, Eiern, Gemüse und Knabberei. Kleine Portionen zählen weniger. Obst kommt aus dem Grundeinkauf.</p>
    <form data-form="supper">${field("Eigener Betrag pro Woche in €, leer für den Mittelwert", "own", state.settings.supper_own == null ? "" : num(state.settings.supper_own), "inputmode=decimal")}${save}</form>`),

  buy: () => { newBuy(); drawBuy(); },
  "buy-row": () => { form.items.push({ a: "", name: "", price: "", count: 1, n: "" }); drawBuy(true); },
  "buy-row-del": (b) => { form.items.splice(b.closest("[data-i]").dataset.i, 1); drawBuy(true); },
  hit: (b) => {
    const row = form.items[b.closest("[data-i]").dataset.i], a = state.articles[b.dataset.id];
    Object.assign(row, { a: a?.id || "", new: null, skip: !a, n: a ? Math.round(a.pack * (toNumber(row.count) || 1) * 1000) / 1000 : "", guess: false });
    drawBuy(true);
  },
  "hit-new": (b) => { Object.assign(form.items[b.closest("[data-i]").dataset.i], { a: "", skip: false, new: { name: b.dataset.name, unit: "Stk", pack: 1, cat: state.categories[5] } }); drawBuy(true); },
  "new-drop": (b) => { Object.assign(form.items[b.closest("[data-i]").dataset.i], { new: null, skip: true }); drawBuy(true); },
  "shot-del": (b) => { form.shots.splice(b.dataset.i, 1); if (form.shots.length) return drawShots(); form = null; sheet.close(); },
  "shots-send": () => readReceipt(form.shots.map((c) => c.toDataURL("image/jpeg", 0.85))),
  names: () => open("Gelernte Kürzel", `<p class="soft">So heißen eure Artikel auf den Kassenbons. Beim nächsten Bon trägt die App sie von allein ein. Stimmt eines nicht, tippe es an und wähle den richtigen Artikel.</p>
    <div class="card">${state.names.map((x) => `<button class="link" data-do="name" data-shop="${esc(x.shop)}" data-key="${esc(x.key)}"><span>${esc(x.text)}<span class="soft">${esc(x.label)}: ${esc(state.articles[x.a]?.name || "kein Artikel")}</span></span></button>`).join("") || `<p class="empty">&nbsp; Noch nichts gelernt.</p>`}</div>`),
  name: (b) => {
    const { shop, key } = b.dataset, x = state.names.find((y) => y.shop === shop && y.key === key);
    form = { name: { shop, key }, top: sheet.scrollTop };
    open(x.text, `<p>Auf Bons von ${esc(x.label)} steht das für: <b>${esc(state.articles[x.a]?.name || "keinen Artikel")}</b></p>
      <p class="soft">Eine neue Zuordnung gilt ab dem nächsten Bon. Gespeicherte Einkäufe bleiben, wie sie sind, dort änderst du den Artikel im Einkauf selbst.</p>
      <label class="field"><span>Richtigen Artikel suchen</span><input type="search" data-name-find autocomplete="off" autocorrect="off" spellcheck="false"></label>
      <div class="card" id="name-hits">${nameHits("")}</div>
      <div class="row">${x.a ? `<button class="btn" data-do="name-set" data-id="">Keinem Artikel zuordnen</button>` : ""}<button class="btn bad" data-do="name-del">Kürzel löschen</button></div>`);
  },
  "name-set": (b) => nameSaved("names/set", { a: b.dataset.id }, "Neu zugeordnet."),
  "name-del": () => nameSaved("names/delete", {}, "Gelöscht."),
  history: async () => {
    const all = await run(() => api("prices/history"));
    if (all) { form = { history: all }; drawHistory(); }
  },
  "history-back": () => { const top = form.top; drawHistory(); sheet.scrollTop = top; },
  "history-show": (b) => {
    const a = state.articles[b.dataset.id], rows = form.history[a.id], most = Math.max(...rows.map((r) => r.unit));
    form.top = sheet.scrollTop;
    open(a.name, `<p class="soft">Bezahlter Preis je ${baseUnit(a)}, neuester Einkauf zuerst.</p>
      <div class="card">${[...rows].reverse().map((r) => `<div class="paid"><span>${esc(r.label)}<span class="soft">${when(r.date)}, ${euro(r.price)} für ${amountOf(r.pack, a)}</span></span><b>${unitEuro(r.unit, a)}</b><div class="meter"><i data-w="${100 * r.unit / most}"></i></div></div>`).join("")}</div>
      <div class="row"><button class="btn" data-do="history-back">Zurück zur Übersicht</button></div>`);
    drawBars(sheet);
  },
  "receipt-again": () => readReceipt(form.images),
  buys: () => open("Einkäufe und Kassenbons", `${buyButtons()}<div class="card">${state.buys.map((x) => `<button class="link" data-do="buy-show" data-id="${esc(x.id)}"><span>${esc(x.shop)}<span class="soft">${when(x.date)}, ${x.kind === "vorrat" ? `Monatsvorrat für ${x.weeks} Wochen` : "Wocheneinkauf"}</span></span><span>${euro(x.total)}</span></button>`).join("") || `<p class="empty">&nbsp; Noch kein Einkauf eingetragen.</p>`}</div>
    ${state.names.length ? `<button class="btn" data-do="names">Gelernte Kürzel (${state.names.length})</button>` : ""}`),
  "buy-show": (b) => {
    const x = state.buys.find((y) => y.id === b.dataset.id);
    open(`${x.shop}, ${when(x.date)}`, `<p><b>${euro(x.total)}</b>, ${x.kind === "vorrat" ? `verteilt auf ${x.weeks} Wochen ab ${short(dateOf(x.from))}` : `für die Woche ab ${short(dateOf(x.week))}`}</p>
      ${x.items.length ? `<div class="card">${x.items.map((i) => `<div class="line"><span>${esc(i.name)}${i.a && state.articles[i.a] ? `<span class="soft">${esc(state.articles[i.a].name)}${i.n ? `, ${amount(i.n, state.articles[i.a].unit)}` : ""}</span>` : ""}${each(i) ? `<span class="soft">${each(i)}</span>` : ""}</span><span>${euro(i.price)}</span></div>`).join("")}</div>` : ""}
      <div class="row"><button class="btn" data-do="buy-edit" data-id="${esc(x.id)}">Ändern</button><button class="btn bad" data-do="buy-del" data-id="${esc(x.id)}">Einkauf löschen</button></div>${x.kind === "vorrat" ? `<p class="soft">Was davon noch im Monatsvorrat ist, verschwindet mit.</p>` : ""}`);
  },
  "buy-edit": (b) => {
    const x = structuredClone(state.buys.find((y) => y.id === b.dataset.id));
    for (const i of x.items) { if (!state.articles[i.a]) i.a = ""; i.counted = i.count; }
    newBuy({ ...x, edit: true });
    drawBuy();
  },
  "buy-done": async (b) => {
    const v = await run(() => api("plan/done", { week: b.dataset.week, on: true }), "Die Woche bleibt jetzt, wie sie ist.");
    changes++;
    if (v) { setView(v); render(); sheet.close(); }
  },
  "buy-del": async (b) => { if (confirmTwice(b) && await saveState("buy/delete", { id: b.dataset.id }, "Gelöscht.")) actions.buys(); },

  bulk: drawBulk,
  "bulk-price": (b) => {
    const a = state.articles[b.dataset.id];
    form = { id: a.id };
    open(a.name, `<p class="soft">In normalen Märkten rechnet die App mit ${euro(a.price)} für ${num(a.pack)} ${unitName(a)}.</p><form data-form="bulkPrice">
      <div class="two">${field(`Preis bei ${esc(state.settings.bulk.name)} in €`, "price", a.bulk ? num(a.bulk.price) : "", "inputmode=decimal")}${field(`Inhalt der Packung in ${unitName(a)}`, "pack", num(a.bulk ? a.bulk.pack : a.pack), "inputmode=decimal required")}</div>
      <label class="field"><span>Mehrwertsteuer</span><select name="tax">${options({ 0: "Ist im Preis enthalten", 7: "Kommt dazu, 7 % (die meisten Lebensmittel)", 19: "Kommt dazu, 19 % (zum Beispiel Getränke)" }, 0)}</select></label>
      <p class="soft">Zum Löschen das Preisfeld leeren.</p>${save}</form>`);
  },
  "bulk-pick": () => open("Welcher Artikel?", `<div class="card">${Object.values(state.articles).sort((a, b) => a.name.localeCompare(b.name, "de")).map((a) => `<button class="link" data-do="bulk-price" data-id="${esc(a.id)}"><span>${esc(a.name)}</span><span>${a.bulk ? euro(a.bulk.price) : ""}</span></button>`).join("")}</div>`),
  stock: (b) => {
    const a = state.articles[b.dataset.id], row = state.stock.find((x) => x.a === a.id);
    form = { id: a.id };
    open(a.name, `<form data-form="stock">${field(`Noch da, in ${unitName(a)}`, "n", num(row?.n ?? 0), "inputmode=decimal required")}<p class="soft">Mit 0 ist der Vorrat aufgebraucht, und der Artikel steht wieder ganz auf der Einkaufsliste.</p>${save}</form>`);
  },

  ai: () => { const s = state.settings.ai; open("KI-Zugang", `<p>Claude liest für euch Kassenbons aus und wertet einmal im Monat eure Bewertungen aus. Alles andere in der App läuft ohne KI.</p>
    <ol><li>Melde dich auf <a href="https://platform.claude.com" target="_blank" rel="noopener">platform.claude.com</a> an.</li><li>Lade unter <a href="${BILLING}" target="_blank" rel="noopener">Billing</a> Guthaben auf, mindestens 5 Dollar.</li><li>Erstelle unter „API keys“ einen Schlüssel und trage ihn hier ein.</li></ol>
    <form data-form="ai">${field("API-Schlüssel", "key", "", `type=password autocomplete=new-password placeholder="${s.has_key ? "Gespeichert, leer lassen" : "sk-ant-…"}"`)}
    <label class="field"><span>Modell</span><select name="model">${options(state.ai_models || {}, s.model)}</select></label>
    <p class="soft">Haiku ist am günstigsten. Sonnet ist gründlicher und kostet etwa das Zwanzigfache. Beides sind meist nur Cent-Beträge.</p>
    <label class="check"><input type="checkbox" name="auto" ${s.auto ? "checked" : ""}> Jeden Monatsanfang automatisch auswerten</label>${save}</form>
    <p class="soft">Der Schlüssel bleibt auf deinem Server und steht in keiner Sicherung. An Anthropic gehen nur das Foto des Bons mit allem, was darauf steht, die Artikelliste, gelernte Kürzel und zur Auswertung Gerichte, Bewertungen, Unverträglichkeiten und Abneigungen, aber keine Namen aus der App.</p>
    ${s.has_key ? `<div class="row"><button class="btn" data-do="credit">Guthaben und Kosten</button><button class="btn bad" data-do="ai-remove">Schlüssel löschen</button></div>` : ""}`); },
  "ai-remove": async (b) => { if (confirmTwice(b) && await saveState("ai/key", { ...state.settings.ai, remove: true }, "Der Schlüssel ist gelöscht.")) sheet.close(); },
  credit: () => { const ai = state.ai; open("Guthaben und Kosten", `${creditLine()}<div class="card"><div class="line sum"><span>Restguthaben, berechnet</span><span>${ai.left == null ? "unbekannt" : usd(Math.max(0, ai.left))}</span></div>
      <div class="line"><span>Kosten diesen Monat</span><span>${usd(ai.month)}</span></div><div class="line"><span>Kosten insgesamt</span><span>${usd(ai.spent)}</span></div></div>
    <p class="soft">Anthropic verrät der App den Kontostand nicht. Sie zieht deshalb von deinen Aufladungen ab, was jede Anfrage gekostet hat. Den echten Stand siehst du auf der <a href="${BILLING}" target="_blank" rel="noopener">Abrechnungsseite</a>. Dort lädst du auch auf.</p>
    <form data-form="topup">${field("Betrag in Dollar, ohne Steuer", "usd", "", "inputmode=decimal required")}<div class="row"><button class="btn main">Als Aufladung dazuzählen</button><button class="btn" name="exact" value="1">Das ist der echte Stand</button></div></form>
    ${ai.calls.length ? `<h3>Letzte Anfragen</h3><div class="card">${[...ai.calls].reverse().map((c) => `<div class="line"><span>${esc(c.what)}<span class="soft">${stamp(c.at)}, ${esc(state.ai_models?.[c.model] || c.model)}</span></span><span>${usd(c.usd)}</span></div>`).join("")}</div>` : ""}`); },
  report: async (b) => {
    b.disabled = true; b.textContent = "Claude denkt nach, das dauert bis zu zwei Minuten …";
    if (await saveState("ai/report", {}, "Die Auswertung ist fertig.")) return;
    b.disabled = false; b.textContent = "Jetzt auswerten";
  },
  proposal: (b) => {
    const x = state.insights.proposals.find((y) => y.id === b.dataset.id);
    form = { id: x.id };
    open(x.recipe.name, `<p>${esc(x.why)}</p>${recipeBody(x.recipe, undefined, x.nutrition)}<p class="soft">Vorschlag von Claude. Prüfe Mengen und Zubereitung, bevor du ihn übernimmst. Danach kannst du das Rezept bearbeiten.</p>
      <div class="row"><button class="btn main" data-do="proposal-yes">In die Rezepte übernehmen</button><button class="btn bad" data-do="proposal-no">Ablehnen</button></div>`);
  },
  "proposal-yes": async () => { if (await saveState("proposal", { id: form.id, accept: true }, "Das Gericht ist jetzt in euren Rezepten.")) sheet.close(); },
  "proposal-no": async () => { if (await saveState("proposal", { id: form.id }, "Abgelehnt. Das schlägt Claude nicht noch einmal vor.")) sheet.close(); },

  backups: drawBackups,
  "backup-now": async () => { if (await saveState("backup/create", {}, "Gesichert.")) drawBackups(); },
  "backup-ask": (b) => askRestore(`der Sicherung vom ${stamp(state.backups.find((x) => x.name === b.dataset.name).at)}`, { name: b.dataset.name }),
  "backup-restore": async (b) => {
    b.disabled = true;
    // Offline Abgehaktes gehört zum alten Stand und muss vorher ankommen, sonst landet es in der Sicherung.
    await flush();
    if (queue.length) { b.disabled = false; return toast("Es sind noch Änderungen offen, die nicht beim Server sind. Bitte mit Verbindung noch einmal versuchen."); }
    changes++;
    const ok = await saveState("backup/restore", form.restore);
    if (!ok) { b.disabled = false; return; }
    views = {}; keep("views", views);
    await refresh(); render(); sheet.close(); toast("Die Sicherung ist zurückgeholt.");
  },
  prices: () => { form = { prices: true }; drawPrices(); if (state.price_state.running) watchPrices(); },
  "prices-check": async () => {
    if (!await run(() => api("prices/check", {}))) return;
    state.price_state = { ...state.price_state, running: true, errors: [] };
    form = { prices: true }; drawPrices(); watchPrices();
  },
  "prices-note": () => {
    form = {};
    open("Welcher Artikel?", `<div class="card">${Object.values(state.articles).sort((a, b) => a.name.localeCompare(b.name, "de")).map((a) => `<button class="link" data-do="article-prices" data-id="${esc(a.id)}"><span>${esc(a.name)}<span class="soft">${priceSource(a)}</span></span><span>${euro(a.price)}</span></button>`).join("")}</div>`);
  },
  "article-prices": (b) => {
    const a = state.articles[b.dataset.id];
    form = { id: a.id };
    open(a.name, `<p class="soft">${euro(a.price)} für ${num(a.pack)} ${a.unit === "Stk" ? "Stück" : a.unit}, ${priceSource(a)}. Trage ein, was am Regal steht. Dein Preis gilt 90 Tage vor dem aus dem Netz. Zum Löschen das Feld leeren.</p>
      <form data-form="articlePrices">${Object.entries(state.markets).map(([m, name]) => { const q = a.quotes?.[m];
        return `<div class="two">${field(`${esc(name)}, Preis in €`, "p_" + m, q ? num(q.price) : "", "inputmode=decimal")}${field(`Packung in ${a.unit === "Stk" ? "Stück" : a.unit}`, "s_" + m, num(q ? q.pack : a.pack), "inputmode=decimal")}</div>
          ${q ? `<p class="soft">${esc([q.source === "hand" ? "Selbst eingetragen" : q.name, perUnit(a, q), `Stand ${when(q.date)}`].filter(Boolean).join(", "))}</p>` : ""}`; }).join("")}${save}</form>`);
  },
  "article-del": async (b) => { if (confirmTwice(b) && await saveState("article/delete", { id: b.dataset.id }, "Gelöscht.")) actions.articles(); },
};
// ---------- Gelernte Kürzel und Preisverlauf ----------
const nameHits = (text) => (text.trim() ? findArticles(text) : Object.values(state.articles).sort((a, b) => a.name.localeCompare(b.name, "de")))
  .map((a) => `<button class="link" data-do="name-set" data-id="${esc(a.id)}"><span>${esc(a.name)}</span></button>`).join("") || `<p class="empty">&nbsp; Nichts gefunden.</p>`;
async function nameSaved(path, change, ok) {
  const { name, top } = form;
  const mine = form;
  if (await saveState(path, { ...name, ...change }, ok) && form === mine) { actions.names(); sheet.scrollTop = top; toast(ok); } // das neue Fenster hat die Meldung ersetzt
}
const baseUnit = (a) => ({ g: "kg", ml: "l" })[a.unit] || "Stück";
const unitEuro = (x, a) => euro(a.unit === "Stk" ? x : x * 1000);
const amountOf = (n, a) => a.unit === "Stk" ? `${num(n)} Stück` : n >= 1000 ? `${num(n / 1000)} ${baseUnit(a)}` : `${num(n)} ${a.unit}`;
// Verglichen wird nur im selben Geschäft, sonst sähe ein Wechsel des Markts wie eine Preiserhöhung aus:
// der letzte Einkauf gegen den ältesten der zwölf Monate davor.
function priceChange(rows) {
  for (const last of [...rows].reverse()) {
    const since = iso(dateOf(last.date, -365)), first = rows.find((r) => r.shop === last.shop && r.date >= since);
    if (first.date < last.date) return { first, last, by: Math.round(100 * (last.unit / first.unit - 1)) };
  }
  return null;
}
function drawHistory() {
  const list = Object.entries(form.history).filter(([id]) => state.articles[id]).map(([id, rows]) => ({ a: state.articles[id], rows, c: priceChange(rows) }))
    .sort((x, y) => x.a.name.localeCompare(y.a.name, "de"));
  const row = ({ a, rows, c }) => `<button class="link" data-do="history-show" data-id="${esc(a.id)}"><span>${esc(a.name)}<span class="soft">${c
    ? `${esc(c.last.label)}, seit ${when(c.first.date)}<br>${unitEuro(c.first.unit, a)} → ${unitEuro(c.last.unit, a)} je ${baseUnit(a)}`
    : `${esc(rows.at(-1).label)}, ${when(rows.at(-1).date)}`}</span></span>${c ? `<b class="change ${c.by > 0 ? "up" : c.by < 0 ? "down" : ""}">${c.by > 0 ? "+" : c.by < 0 ? "−" : ""}${Math.abs(c.by)} %</b>` : `<span class="cost">${unitEuro(rows.at(-1).unit, a)}<br><span class="soft">je ${baseUnit(a)}</span></span>`}</button>`;
  const part = (title, rows, text = "") => rows.length ? `<h2>${title}</h2>${text}<div class="card">${rows.map(row).join("")}</div>` : "";
  open("Preisverlauf", list.length ? `<p class="soft">Was ihr laut euren Kassenbons bezahlt habt. Verglichen wird der letzte Einkauf mit dem ältesten der zwölf Monate davor, immer im selben Geschäft.</p>
    ${part("Teurer geworden", list.filter((x) => x.c?.by > 0).sort((x, y) => y.c.by - x.c.by))}
    ${part("Günstiger geworden", list.filter((x) => x.c?.by < 0).sort((x, y) => x.c.by - y.c.by))}
    ${part("Gleich geblieben", list.filter((x) => x.c?.by === 0))}
    ${part("Noch ohne Vergleich", list.filter((x) => !x.c), `<p class="soft">Der Vergleich kommt, sobald ihr den Artikel im selben Geschäft noch einmal kauft.</p>`)}`
    : `<p class="empty">Noch keine Preise. Sie kommen aus Kassenbons und Einkäufen, bei denen Artikel mit Menge und Preis eingetragen sind.</p>`);
}

// ---------- Einkäufe, Kassenbon und Großmarkt ----------
const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), (x) => x.toString(16).padStart(2, "0")).join("");
function newBuy(change = {}) {
  form = { id: newId(), shop: "", date: today(), kind: "woche", week: week || thisWeek(), weeks: 4, total: "", items: [], prices: true, ...change };
}
const isBulk = (shop) => shop.trim().toLowerCase() === state.settings.bulk.name.trim().toLowerCase();
// Artikel per Wortsuche: Umlaute und Großschreibung sind egal, jedes Wort muss vorkommen.
const fold = (x) => x.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ß/g, "ss");
function findArticles(text) {
  const parts = fold(text).split(/\s+/).filter(Boolean);
  if (!parts.length) return [];
  const rank = (a) => { const at = fold(a.name).indexOf(parts[0]); return at && fold(a.name)[at - 1] !== " " ? 2 : at ? 1 : 0; };
  return Object.values(state.articles).filter((a) => parts.every((p) => fold(a.name).includes(p))).sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name, "de")).slice(0, 8);
}
const each = (r) => { const n = toNumber(r.count) || 1; return n === 1 ? "" : `${num(n)} × ${euro(toNumber(r.price) / n)}`; };
const toNumber = (x) => parseFloat(String(x).replace(",", ".")) || 0;
function buyRow(r, i) {
  const a = state.articles[r.a], name = a?.name || "", fresh = !a && r.new;
  return `<div class="buy" data-i="${i}">${r.name ? `<b>${esc(r.name)}</b> ` : ""}<span class="soft each">${each(r)}</span><div class="edit">
    <input data-find value="${esc(name)}" placeholder="${fresh ? "Oder Artikel suchen" : "Artikel suchen"}" aria-label="Artikel suchen" autocomplete="off" autocorrect="off" spellcheck="false" enterkeyhint="search">
    <input data-bi="price" value="${esc(num(r.price))}" inputmode="decimal" placeholder="€" aria-label="Preis in Euro"><button type="button" data-do="buy-row-del" aria-label="Zeile löschen">✕</button>
    <div class="hits" hidden></div>
    ${fresh ? `<fieldset class="new"><legend>Wird als neuer Artikel angelegt</legend><input data-new="name" value="${esc(fresh.name)}" maxlength="60" aria-label="Name des neuen Artikels" required>
      <span class="unit"><span class="soft">Packung</span><input data-new="pack" value="${esc(num(fresh.pack))}" inputmode="decimal" aria-label="Inhalt einer Packung" required><select data-new="unit" aria-label="Einheit">${options({ g: "g", ml: "ml", Stk: "Stück" }, fresh.unit)}</select></span>
      <select data-new="cat" aria-label="Abteilung">${options(Object.fromEntries(state.categories.map((c) => [c, c])), fresh.cat)}</select><button type="button" class="btn" data-do="new-drop">Nicht anlegen</button></fieldset>` : ""}
    <span class="unit soft">Anzahl <input class="count" data-bi="count" value="${esc(num(r.count || 1))}" inputmode="decimal" aria-label="Anzahl">${a ? ` Menge <input class="${r.guess ? "guess" : ""}" data-bi="n" value="${esc(num(r.n))}" inputmode="decimal" aria-label="Menge insgesamt"> ${unitName(a)}` : ""}</span></div></div>`;
}
function showHits(input) {
  const box = $(".hits", input.closest(".buy")), row = form.items[input.closest("[data-i]").dataset.i], text = input.value.trim(), typed = text && text !== state.articles[row.a]?.name;
  const hits = typed ? findArticles(text) : [], exact = hits.some((a) => fold(a.name) === fold(text));
  box.innerHTML = hits.map((a) => `<button type="button" data-do="hit" data-id="${esc(a.id)}">${esc(a.name)}</button>`).join("")
    + (typed && !exact ? `<button type="button" data-do="hit-new" data-name="${esc(text)}">„${esc(text)}“ neu anlegen</button>` : "")
    + (row.a ? `<button type="button" data-do="hit" data-id="">Keinem Artikel zuordnen</button>` : "");
  box.hidden = !box.innerHTML;
}
function drawBuy(stay) {
  const top = sheet.scrollTop, f = form, shops = [...new Set([...Object.values(state.markets), state.settings.bulk.name, ...state.buys.map((b) => b.shop)])];
  const weeks = [...new Set([iso(dateOf(thisWeek(), -7)), thisWeek(), nextWeek(), f.week])].sort();
  const sum = f.items.reduce((x, i) => x + (parseFloat(String(i.price).replace(",", ".")) || 0), 0), total = parseFloat(String(f.total).replace(",", ".")) || 0;
  open(f.scanned ? "Stimmt das so?" : f.edit ? "Einkauf ändern" : "Einkauf eintragen", `${f.scanned ? `<p>Claude hat den Bon gelesen. Schau kurz drüber, gespeichert wird erst mit „Speichern“.</p>${Math.abs(sum - total) >= 0.02 ? `<p class="net off">Die Posten ergeben zusammen ${euro(sum)}, auf dem Bon stehen ${euro(total)}. Da fehlt etwas oder ist falsch gelesen.</p>` : ""}` : ""}
    <form data-form="buy"><div class="two"><label class="field"><span>Geschäft</span><input data-b="shop" value="${esc(f.shop)}" list="shops" maxlength="40" required></label><label class="field"><span>Datum</span><input type="date" data-b="date" value="${esc(f.date)}" max="${today()}" required></label></div>
    <datalist id="shops">${shops.map((x) => `<option value="${esc(x)}">`).join("")}</datalist>
    <div class="two"><label class="field"><span>Bezahlt in €</span><input data-b="total" value="${esc(num(f.total))}" inputmode="decimal" required></label>
    <label class="field"><span>Wofür</span><select data-b="kind">${options({ woche: "Eine Woche", vorrat: "Monatsvorrat" }, f.kind)}</select></label></div>
    ${f.kind === "woche" ? `<label class="field"><span>Für welche Woche</span><select data-b="week">${weeks.map((w) => `<option value="${w}" ${w === f.week ? "selected" : ""}>${short(dateOf(w))} bis ${short(dateOf(w, 6))}</option>`).join("")}</select></label>`
      : `<label class="field"><span>Kosten auf so viele Wochen verteilen</span><input data-b="weeks" value="${esc(f.weeks)}" inputmode="numeric" required></label><p class="soft">Die Artikel mit Menge kommen in den Monatsvorrat. Die nächsten Einkaufslisten ziehen sie ab, bis sie aufgebraucht sind.${f.edit ? " Was schon verbraucht ist, bleibt abgezogen." : ""}</p>`}
    <h3>Artikel${f.kind === "woche" ? ", wenn du die Preise festhalten willst" : ""}</h3>
    ${f.items.some((i) => i.guess) ? `<p class="soft">Rot umrandete Mengen standen nicht auf dem Bon. Dort steht die übliche Packung, bitte prüfen.</p>` : ""}
    ${f.scanned ? `<p class="soft">Tippe auf einen Artikel und gib ein Wort ein, um einen anderen zu suchen. Beim Speichern merkt sich die App die Kürzel für dieses Geschäft.</p>` : ""}
    ${f.items.map(buyRow).join("")}
    <button type="button" class="btn" data-do="buy-row">Artikel hinzufügen</button>
    <label class="check"><input type="checkbox" data-b="prices" ${f.prices ? "checked" : ""}> <span>Preise übernehmen<span class="soft"><br>Als Preis dieses Markts oder als Großpackung bei ${esc(state.settings.bulk.name)}.</span></span></label>${save}</form>`);
  if (stay) sheet.scrollTop = top;
}
// Fotos verkleinern: größer als etwa 3,6 Megapixel wertet Claude ohnehin nicht aus.
async function shrink(file) {
  const image = await createImageBitmap(file), { width: w, height: h } = image;
  const scale = Math.min(1, 2500 / Math.max(w, h), Math.sqrt(3.6e6 / (w * h)));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(w * scale); canvas.height = Math.round(h * scale);
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  image.close();
  return canvas;
}
async function startReceipt(files) {
  if (!state.settings.ai.has_key) { actions.ai(); return toast("Zum Auslesen braucht die App erst einen KI-Zugang."); }
  if (files.length > 4) return toast("Höchstens vier Fotos pro Bon.");
  const mine = form?.shots ? form : null;
  if (mine && mine.shots.length + files.length > 4) return toast("Höchstens vier Fotos pro Bon.");
  let shots;
  try { shots = await Promise.all(files.map(shrink)); } catch { return toast("Dieses Foto lässt sich nicht öffnen. Bitte als JPEG oder PNG versuchen."); }
  if (mine && form !== mine) return; // Der Dialog wurde inzwischen geschlossen.
  form = { shots: [...(mine?.shots || []), ...shots] };
  drawShots();
}
// Erst ansehen, dann senden. Die Fotos bleiben nur im Speicher, bis der Bon gelesen ist.
function drawShots() {
  const n = form.shots.length;
  open(n > 1 ? "Fotos prüfen" : "Foto prüfen", `<p>Ist alles gut zu lesen? Erst wenn du auf „Senden“ tippst, geht ${n > 1 ? "der Bon mit allen Fotos" : "das Foto"} an Claude. Gespeichert wird kein Foto.</p>
    <div class="shots"></div>
    <div class="row"><button class="btn main" data-do="shots-send">Senden</button>${n < 4 ? `<label class="btn file">Weiterer Abschnitt<input type="file" accept="image/*" multiple data-receipt></label>` : ""}</div>`);
  form.shots.forEach((canvas, i) => {
    const box = document.createElement("div");
    box.innerHTML = `<button class="btn bad" data-do="shot-del" data-i="${i}">Foto ${n > 1 ? `${i + 1} ` : ""}verwerfen</button>`;
    canvas.setAttribute("role", "img"); canvas.setAttribute("aria-label", `Foto ${i + 1} vom Kassenbon`);
    box.prepend(canvas); $(".shots").append(box);
  });
}
async function readReceipt(images) {
  const mine = form = { images };
  open("Kassenbon lesen", `<p>Claude liest den Bon. Das dauert meist unter einer Minute, lass die App so lange offen.</p>`);
  const r = await run(() => api("ai/receipt", { images }));
  if (form !== mine) return; // Der Dialog wurde inzwischen geschlossen.
  if (!r) {
    return open("Kassenbon lesen", `<p>${esc(toastBox.textContent)}</p><div class="row"><button class="btn main" data-do="receipt-again">Noch einmal versuchen</button><button class="btn" data-do="buy">Von Hand eintragen</button></div>`);
  }
  const shop = [...Object.values(state.markets), state.settings.bulk.name].find((x) => r.shop.toLowerCase().includes(x.split(" ")[0].toLowerCase())) || r.shop;
  for (const i of r.items) i.counted = i.count;
  newBuy({ ...r, shop, scanned: true, kind: isBulk(shop) ? "vorrat" : "woche" });
  drawBuy();
  try { setState(await api("state")); } catch { /* die Kosten erscheinen beim nächsten Abgleich */ }
}
function drawBulk() {
  const b = state.settings.bulk, rows = state.bulk_rows.filter((r) => state.articles[r.a]), good = rows.filter((r) => r.verdict === "lohnt"), rest = rows.filter((r) => r.verdict !== "lohnt");
  const month = (n) => `${num(n < 1 ? n : Math.round(n * 2) / 2)} ${n === 1 ? "Monat" : "Monate"}`, total = (k) => good.reduce((x, r) => x + r[k], 0);
  const why = { teurer: "nicht günstiger", unbenutzt: "zurzeit in keinem Plan" };
  const line = (r) => { const a = state.articles[r.a]; return `<button class="link" data-do="bulk-price" data-id="${esc(r.a)}"><span>${esc(a.name)}<span class="soft">${r.verdict === "lohnt" ? `${r.packs} × ${amount(a.bulk.pack, a.unit)}${r.lasts > 1.2 ? `, reicht für ${month(r.lasts)}` : " im Monat"}. Monatsbedarf ${esc(r.qty)}` : r.verdict === "zu_gross" ? `günstiger, aber die Packung reicht für ${month(r.lasts)}` : why[r.verdict]}</span></span><span class="cost">${r.verdict === "unbenutzt" ? "" : `${euro(r.bulk)}<span class="soft">statt ${euro(r.normal)}</span>`}</span></button>`; };
  form = null;
  open("Großmarkt und Monatsvorrat", `<form data-form="bulk"><label class="check"><input type="checkbox" name="on" ${b.on ? "checked" : ""}> Großpackungen mit normalen Märkten vergleichen</label>${field("Name des Großmarkts", "name", b.name, "maxlength=40 required")}${save}</form>
    ${b.on ? `<h3>Vergleich pro Monat</h3>
      ${good.length ? `<p>Für diese Artikel zahlt ihr bei ${esc(b.name)} etwa <b>${euro(total("bulk"))}</b> statt ${euro(total("normal"))} im Monat. Das spart <b>${euro(total("normal") - total("bulk"))}</b>.</p><div class="card">${good.map(line).join("")}</div>` : `<p class="soft">${rows.length ? "Bisher lohnt sich keine Großpackung." : `Trage Preise von ${esc(b.name)} ein, zum Beispiel vom Regal oder aus dem Prospekt. Mit einem eingelesenen Kassenbon geht es von allein.`}</p>`}
      ${rest.length ? `<h3>Lohnt sich nicht</h3><div class="card">${rest.map(line).join("")}</div>` : ""}
      <p class="soft">Der Bedarf ist aus Grundeinkauf und Gerichten der letzten Wochen geschätzt. Verglichen wird der Preis für die gleiche Menge.</p>
      <button class="btn" data-do="bulk-pick">Preis eintragen</button>` : ""}
    <h3>Monatsvorrat</h3>${state.stock.length ? `<div class="card">${state.stock.map((x) => { const a = state.articles[x.a]; return `<button class="link" data-do="stock" data-id="${esc(x.a)}"><span>${esc(a.name)}<span class="soft">${x.weeks == null ? "zurzeit in keinem Plan" : `reicht noch etwa ${num(Math.round(x.weeks))} Wochen`}</span></span><span>${amount(x.n, a.unit)}</span></button>`; }).join("")}</div><p class="soft">Stand vom Wochenanfang. Tippe zum Berichtigen auf einen Artikel.</p>` : `<p class="soft">Noch leer. Trage einen Großeinkauf als „Monatsvorrat“ ein, dann ziehen ihn die Einkaufslisten der nächsten Wochen ab, und die Kosten verteilen sich.</p>`}
    ${buyButtons()}`);
}
// ---------- Preise der Märkte ----------
const priceSource = (a) => {
  const n = Object.keys(a.quotes || {}).filter((m) => state.settings.markets?.includes(m)).length;
  return !a.auto ? "eigener Preis" : n > 1 ? `Mittel aus ${n} Märkten` : n ? "Preis aus einem Markt" : "geschätzt";
};
const perUnit = (a, q) => a.unit === "Stk" ? (q.pack > 1 ? `${num(q.pack)} Stück` : "") : `${num(q.pack)} ${a.unit}, ${euro(q.price / q.pack * 1000)} je ${a.unit === "g" ? "kg" : "l"}`;
function drawPrices() {
  const p = state.price_state, list = Object.values(state.articles), changes = (p.changes || []).filter((c) => state.articles[c.a]);
  const count = (m) => list.filter((a) => a.quotes?.[m]).length, guessed = list.filter((a) => a.auto && priceSource(a) === "geschätzt");
  open("Preise der Märkte", `<p class="soft">Das Budget rechnet mit dem Mittelwert der ausgewählten Märkte. Von Aldi Süd kommen die meisten Preise aus dem Netz, nur Obst und Gemüse fehlt dort. Bei den anderen Märkten gibt es nur Preise, die Freiwillige gemeldet haben. Lücken füllst du mit Preisen aus dem Laden.</p>
    <p>${esc(priceLine())}${p.running ? ". Das dauert etwa fünf Minuten, du kannst die App solange schließen." : "."}</p>
    ${(p.errors || []).map((e) => `<p class="net off">${esc(e)}</p>`).join("")}
    <div class="row"><button class="btn main" data-do="prices-check" ${p.running ? "disabled" : ""}>Preise jetzt prüfen</button><button class="btn" data-do="prices-note">Preis aus dem Laden eintragen</button></div>
    <form data-form="prices"><h3>Diese Märkte zählen mit</h3>
    ${Object.entries(state.markets).map(([m, name]) => `<label class="check"><input type="checkbox" name="market" value="${m}" ${state.settings.markets.includes(m) ? "checked" : ""}> <span>${esc(name)} <span class="soft">${count(m)} Preise</span></span></label>`).join("")}
    <label class="check"><input type="checkbox" name="auto" ${state.settings.price_auto ? "checked" : ""}> Jede Woche automatisch prüfen</label>${save}</form>
    ${changes.length ? `<h3>Bei der letzten Prüfung geändert</h3><div class="card">${changes.map((c) => `<button class="link" data-do="article-prices" data-id="${esc(c.a)}"><span>${esc(state.articles[c.a].name)}</span><span>${euro(c.old)} → ${euro(c.new)}</span></button>`).join("")}</div>` : p.last && !p.running ? `<p class="soft">Bei der letzten Prüfung hat sich nichts geändert.</p>` : ""}
    ${guessed.length ? `<h3>Noch ohne Marktpreis, nur geschätzt</h3><div class="card">${guessed.map((a) => `<button class="link" data-do="article-prices" data-id="${esc(a.id)}"><span>${esc(a.name)}</span><span>${euro(a.price)}</span></button>`).join("")}</div>` : ""}`);
}
async function watchPrices() {
  // Solange der Dialog offen ist, alle paar Sekunden nachsehen, ob die Prüfung fertig ist.
  while (sheet.open && form?.prices) {
    await new Promise((r) => setTimeout(r, 4000));
    if (!sheet.open || !form?.prices) return;
    try { setState(await api("state")); } catch { continue; }
    if (state.price_state.running) continue;
    drawPrices(); toast("Die Preise sind geprüft."); await refresh(); render();
    return;
  }
}
function confirmTwice(b) {
  if (b.dataset.sure) return true;
  b.dataset.sure = "1"; b.textContent = "Wirklich löschen?";
  return false;
}
function redrawRows(kind) {
  const box = $(`[data-list="${kind}"]`), wrap = document.createElement("div");
  wrap.innerHTML = rowsHtml(kind);
  box.replaceWith($("[data-list]", wrap));
}

const submits = {
  extra: (f) => {
    const { name, price } = values(f);
    if (price && !/^\d+([.,]\d+)?$/.test(price.trim())) return toast("Bitte den Preis als Zahl eintragen, zum Beispiel 12,50.");
    f.reset(); document.activeElement?.blur();
    later("plan/extra", { week, id: newId(), name, price: price.trim() });
  },
  recipe: async (f) => { if (await saveState("recipe", { ...form, ...values(f), items: form.items }, "Gespeichert.")) sheet.close(); },
  base: async () => { if (await saveState("base", form, "Gespeichert.")) sheet.close(); },
  fixed: async () => { if (await saveState("fixed", form, "Gespeichert.")) sheet.close(); },
  members: async () => { const r = await saveState("members", form); if (r) { sheet.close(); tasteResult(r); } },
  article: async (f) => { if (await saveState("article", { ...values(f), id: form.id, stock: f.stock.checked, staple: f.staple.checked, auto: Boolean(f.auto?.checked), swap: f.swap.value.trim(), nutri: [0, 1, 2, 3, 4, 5].map((i) => f["n" + i].value) }, "Gespeichert.")) actions.articles(); },
  prices: async (f) => {
    const s = await saveState("prices/settings", { markets: $$("[name=market]:checked", f).map((x) => x.value), price_auto: f.auto.checked }, "Gespeichert.");
    if (s) drawPrices();
  },
  articlePrices: async (f) => {
    const v = values(f), quotes = Object.fromEntries(Object.keys(state.markets).map((m) => [m, { price: v["p_" + m], pack: v["s_" + m] }]));
    if (await saveState("prices/article", { id: form.id, quotes }, "Gespeichert. Der Mittelwert ist neu berechnet.")) { form = { prices: true }; drawPrices(); }
  },
  supper: async (f) => { if (await saveState("supper", values(f), "Gespeichert.")) sheet.close(); },
  buy: async () => {
    const { images, scanned, sum, ...body } = form;
    body.items = body.items.map(({ counted, guess, ...row }) => row.new && !row.a ? { ...row, n: 0 } : { ...row, new: null });
    const r = await saveState("buy", body, "Der Einkauf ist gespeichert.");
    if (!r) return;
    // Der neue Fensterinhalt ersetzt auch die Meldung, deshalb kommt sie danach noch einmal.
    if (body.edit) { actions["buy-show"]({ dataset: { id: body.id } }); return toast("Die Änderung ist gespeichert."); }
    if (!r.ask_done) return sheet.close();
    form = null;
    open("Ist der Einkauf erledigt?", `<p>Der Einkauf für die Woche ab ${short(dateOf(r.ask_done))} ist gespeichert. Habt ihr damit alles?</p>
      <p class="soft">Bei „Ja“ bleibt die Woche, wie sie ist, auch wenn sich Preise oder Vorlieben ändern. Das kannst du auf der Einkaufsliste zurücknehmen.</p>
      <div class="row"><button class="btn main" data-do="buy-done" data-week="${esc(r.ask_done)}">Ja, erledigt</button><button class="btn" data-do="close">Noch nicht</button></div>`);
  },
  bulk: async (f) => { if (await saveState("bulk", { name: f.name.value, on: f.on.checked }, "Gespeichert.")) drawBulk(); },
  bulkPrice: async (f) => { if (await saveState("bulk/price", { ...values(f), id: form.id }, "Gespeichert.")) drawBulk(); },
  stock: async (f) => { if (await saveState("stock", { ...values(f), a: form.id }, "Gespeichert.")) drawBulk(); },
  topup: async (f, button) => { if (await saveState("ai/topup", { ...values(f), exact: button?.name === "exact" }, "Gespeichert.")) actions.credit(); },
  ai: async (f) => {
    const button = $(".btn.main", f);
    button.disabled = true;
    if (await saveState("ai/key", { ...values(f), auto: f.auto.checked }, "Gespeichert.")) return sheet.close();
    button.disabled = false;
  },
  rules: async (f) => { if (await saveState("settings", settingsBody((s) => Object.assign(s, values(f))), "Gespeichert.")) sheet.close(); },
  warm: async (f) => { if (await saveState("warm", values(f), "Gespeichert. Mengen und Preise sind angepasst.")) sheet.close(); },
  auto: async (f) => { if (await saveState("settings", settingsBody((s) => { s.auto = { ...values(f), on: f.on.checked }; }), "Gespeichert.")) sheet.close(); },
  mail: async (f, button) => {
    const body = settingsBody((s) => { s.mail = { ...values(f), on: f.on.checked }; });
    $$("button", f).forEach((b) => { b.disabled = true; });
    const ok = await saveState("settings", body, button?.name === "test" ? "Gespeichert. Die Testmail geht raus …" : "Gespeichert.");
    if (ok && button?.name === "test") await run(() => api("mail/test", {}), "Die Testmail ist verschickt. Schau in dein Postfach.");
    else if (ok) return sheet.close();
    $$("button", f).forEach((b) => { b.disabled = false; });
  },
};

// ---------- Ereignisse ----------
document.addEventListener("click", (e) => {
  if (e.target === sheet) {
    // Nur ein Tipp neben den Dialog schließt ihn, nicht einer auf seinen leeren Rand.
    const box = sheet.getBoundingClientRect(), inside = e.clientX >= box.left && e.clientX <= box.right && e.clientY >= box.top && e.clientY <= box.bottom;
    return inside ? undefined : sheet.close();
  }
  const t = e.target.closest("[data-tab]");
  if (t) { tab = t.dataset.tab; keep("tab", tab); render(); scrollTo(0, 0); view.focus({ preventScroll: true }); return; }
  const b = e.target.closest("[data-do]");
  if (b) { if (b.closest("label")) e.preventDefault(); actions[b.dataset.do](b); }
});
document.addEventListener("submit", (e) => { e.preventDefault(); submits[e.target.dataset.form](e.target, e.submitter); });
document.addEventListener("change", (e) => {
  const t = e.target;
  if (t.dataset.check) later("plan/check", { week, key: t.dataset.check, on: t.checked, amount: t.dataset.amount ? Number(t.dataset.amount) : undefined });
  else if ("hide" in t.dataset) { hideDone = t.checked; keep("hideDone", hideDone); render(); }
  else if ("backup" in t.dataset && t.files[0]) { const f = t.files[0]; if (f.size > 9e6) { t.value = ""; return toast("Die Datei ist zu groß für eine Sicherung vom Wochenplan."); } f.text().then((data) => askRestore(`der Datei ${f.name}`, { data })); }
  else if ("receipt" in t.dataset && t.files.length) { const files = [...t.files]; t.value = ""; startReceipt(files); }
  else if ("missed" in t.dataset) saveState("plan/missed", { week, day: form.day, on: t.checked }, t.checked ? "Zählt nicht als gegessen." : "Zählt wieder als gegessen.");
  else if (t.dataset.b === "kind") drawBuy(true);
  else if (t.dataset.b === "shop" && !form.scanned && !form.edit && isBulk(t.value) && form.kind !== "vorrat") { form.kind = "vorrat"; drawBuy(true); }
  else if (t.dataset.bi === "count") {
    // Die Gesamtmenge wächst mit der Anzahl. Nicht neu zeichnen, sonst ginge ein Tipp auf „Speichern“ verloren.
    const box = t.closest(".buy"), row = form.items[box.dataset.i], now = toNumber(t.value) || 1, n = $("[data-bi=n]", box);
    if (n && toNumber(row.n)) { row.n = Math.round(toNumber(row.n) / (row.counted || 1) * now * 1000) / 1000; n.value = num(row.n); }
    row.counted = now;
  }
  else if ("move" in t.dataset && t.value !== "") planCall("plan/move", { day: form.day, to: Number(t.value) }).then((ok) => ok && sheet.close());
});
document.addEventListener("input", (e) => {
  const t = e.target;
  if ("search" in t.dataset) {
    search = t.value; const at = t.selectionStart; render();
    const n = $("[data-search]"); n.focus(); n.setSelectionRange(at, at);
  } else if (t.dataset.f) {
    const row = lists[t.closest("[data-list]").dataset.list].rows()[t.closest("[data-i]").dataset.i];
    row[t.dataset.f] = t.type === "checkbox" ? t.checked : t.value;
    if (t.dataset.f === "a") $(".unit", t.closest(".edit")).firstChild.textContent = unitText(t.value);
  } else if (t.dataset.b) form[t.dataset.b] = t.type === "checkbox" ? t.checked : t.value;
  else if (t.dataset.bi) form.items[t.closest("[data-i]").dataset.i][t.dataset.bi] = t.value.trim(), $(".each", t.closest(".buy")).textContent = each(form.items[t.closest("[data-i]").dataset.i]);
  else if (t.dataset.new) form.items[t.closest("[data-i]").dataset.i].new[t.dataset.new] = t.value;
  else if ("find" in t.dataset) showHits(t);
  else if ("nameFind" in t.dataset) $("#name-hits").innerHTML = nameHits(t.value);
  else if (t.dataset.avoid) form.avoid = form.avoid.filter((x) => x !== t.dataset.avoid).concat(t.checked ? t.dataset.avoid : []);
  else if (t.name === "plant_share") form.plant_share = t.value;
  else if (t.name === "price" && t.form?.auto) t.form.auto.checked = false; // ein eigener Preis soll stehen bleiben
  else if (t.dataset.x) form.fixed[t.closest("[data-i]").dataset.i][t.dataset.x] = t.type === "checkbox" ? t.checked : t.value;
  else if (t.dataset.m && t.closest("[data-form=members]")) form.members[t.closest("[data-i]").dataset.i][t.dataset.m] = t.value;
});
document.addEventListener("focusin", (e) => { if ("find" in e.target.dataset) { e.target.select(); showHits(e.target); e.target.closest(".buy").scrollIntoView({ block: "start" }); } });
document.addEventListener("focusout", (e) => {
  const t = e.target;
  // Kurz warten, damit ein Tipp auf einen Treffer noch ankommt. Danach steht wieder der gewählte Artikel da.
  if ("find" in t.dataset) setTimeout(() => {
    if (!t.isConnected || document.activeElement === t || t.closest(".buy").contains(document.activeElement)) return;
    t.value = state.articles[form?.items?.[t.closest("[data-i]").dataset.i]?.a]?.name || ""; $(".hits", t.closest(".buy")).hidden = true;
  }, 300);
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && "find" in e.target.dataset) {
    // Die Eingabetaste wählt den ersten Treffer, löst aber nie eine Zuordnung.
    e.preventDefault(); const best = $(".hits button:not([data-id=''])", e.target.closest(".buy"));
    if (best) best.click(); else e.target.blur();
  }
});
sheet.addEventListener("close", () => { document.body.append(toastBox); form = null; });
const wake = () => { if (!document.hidden) refresh().then(softRender); };
document.addEventListener("visibilitychange", wake);
addEventListener("online", wake);
addEventListener("offline", () => { online = false; softRender(); });
setInterval(() => { if (!document.hidden && !sheet.open) wake(); }, 20000);
if ("serviceWorker" in navigator && isSecureContext) navigator.serviceWorker.register("/sw.js");
// Lässt sich ein alter Stand trotzdem nicht zeichnen, holt refresh() gleich den neuen vom Server.
try { if (state) render(); } catch (e) { console.warn("Gespeicherter Stand ist nicht lesbar", e); }
refresh().then(softRender);

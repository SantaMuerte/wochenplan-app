// Legt die Oberfläche auf dem Handy ab, damit sie ohne Netz startet. Die Daten selbst hält app.js im Speicher.
const CACHE = "wochenplan-1";
const SHELL = ["/", "/app.js", "/style.css", "/manifest.webmanifest", "/icon.png", "/sofia-sans.woff2", "/sofia-sans-condensed.woff2"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || !SHELL.includes(url.pathname)) return;
  const fresh = fetch(e.request).then(async (r) => {
    if (r.ok) await (await caches.open(CACHE)).put(url.pathname, r.clone());
    return r;
  });
  e.waitUntil(fresh.catch(() => {}));
  e.respondWith(caches.match(url.pathname).then((hit) => hit || fresh));
});

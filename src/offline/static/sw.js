// Stale-while-revalidate: serve from cache instantly (subway), refresh in the
// background when online so deploys land on the next open without a version bump.
const CACHE = "offline-v13";
const FILES = ["./", "index.html", "style.css", "zetamac.html", "math24.html", "quant.html", "market.html", "book.html", "book.js", "pad.js", "orbit.html", "mines.html",
               "countdown.html", "evens.html", "set.html", "unlock.html", "gen.js", "puzzle.js", "evens_board.js", "unlock_board.js",
               "manifest.json", "icon-180.png", "icon-512.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith("offline-") && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  e.respondWith(caches.open(CACHE).then(async cache => {
    const hit = await cache.match(e.request, { ignoreSearch: true });
    const net = fetch(e.request).then(r => {
      if (r.ok) cache.put(e.request, r.clone());
      return r;
    }).catch(() => hit);
    return hit || net;
  }));
});

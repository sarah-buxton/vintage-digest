// Always ask the website first; use the saved copy only when there's no connection. Covers the digest and museum/.
const CACHE = "digest-v1";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  const key = url.origin + url.pathname; // the page adds ?<time> to its data files; keep one copy of each
  e.respondWith(fetch(e.request).then(r => {
    if (r.status === 200) { const copy = r.clone(); e.waitUntil(caches.open(CACHE).then(c => c.put(key, copy)).catch(() => {})); }
    return r;
  }).catch(async err => { const saved = await caches.match(key); if (saved) return saved; throw err; }));
});

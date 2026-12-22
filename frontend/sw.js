// Kintore's service worker: keeps the app usable in a gym with no signal.
// The app's files come from the cache straight away and are refreshed in the background. Data (routines,
// exercises, history) comes from the server when it answers within a few seconds, otherwise from the last
// copy. Saving a workout while offline is handled in app.js, which queues it and sends it later.
const VERSION = 'kintore-v3';
const SHELL = ['/', '/app.js', '/styles.css', '/suite.js', '/suite.css', '/manifest.webmanifest', '/icon-192.png', '/icon-512.png', '/exercises/index.json'];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).catch(() => {}).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== VERSION && k !== `${VERSION}-data`).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

function timeout(ms) { return new Promise((_, reject) => setTimeout(() => reject(new Error('slow')), ms)); }

async function networkFirst(req, cacheName, wait) {
  const cache = await caches.open(cacheName);
  try {
    const res = await Promise.race([fetch(req), timeout(wait)]);
    if (res.ok) cache.put(req, res.clone());
    return res;
  } catch {
    const hit = await cache.match(req, { ignoreVary: true });
    if (hit) return hit;
    return new Response(JSON.stringify({ error: 'You\'re offline.', offline: true }),
      { status: 503, headers: { 'Content-Type': 'application/json' } });
  }
}

async function staleWhileRevalidate(req) {
  const cache = await caches.open(VERSION);
  const hit = await cache.match(req, { ignoreSearch: req.url.includes('/app.js') || req.url.includes('/styles.css') });
  const fresh = fetch(req).then((res) => { if (res.ok) cache.put(req, res.clone()); return res; }).catch(() => hit);
  return hit || fresh;
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== location.origin) return;
  if (url.pathname.startsWith('/api/photos/') || url.pathname === '/api/export.csv' || url.pathname === '/api/reset-check') return;  // private, large or one-off
  if (url.pathname.startsWith('/api/')) {
    event.respondWith(networkFirst(req, `${VERSION}-data`, 5000));
    return;
  }
  if (req.mode === 'navigate') {
    // The page itself: fresh if possible (it may redirect to the login), otherwise the saved copy.
    event.respondWith(fetch(req).then((res) => {
      if (res.ok && !res.redirected && url.pathname === '/') caches.open(VERSION).then((c) => c.put('/', res.clone()));
      return res;
    }).catch(async () => (await caches.match('/')) || Response.error()));
    return;
  }
  if (url.pathname.startsWith('/exercises/')) {
    event.respondWith(caches.open(VERSION).then(async (c) => {
      const hit = await c.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) c.put(req, res.clone());
      return res;
    }));
    return;
  }
  event.respondWith(staleWhileRevalidate(req));
});

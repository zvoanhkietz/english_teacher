/* Emma's service worker: makes the app installable and opens fast. It never touches live data:
   /api, /token, /health and the WebSocket always go to the server. */
const CACHE = "emma-v1";
const SHELL = ["/", "/manifest.webmanifest", "/icon-192.png", "/emma.jpg"];
const LIVE = /^\/(api|token|health|ws)(\/|$)/;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin || LIVE.test(url.pathname)) {
    return;
  }
  if (event.request.mode === "navigate") {
    // the page: always the newest when the server is up, the cached one otherwise
    event.respondWith(
      fetch(event.request)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put("/", copy));
          return res;
        })
        .catch(() => caches.match("/")),
    );
    return;
  }
  // built files have hashed names and models/characters never change: cache them on first use
  event.respondWith(
    caches.match(event.request).then(
      (hit) =>
        hit ||
        fetch(event.request).then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(CACHE).then((c) => c.put(event.request, copy));
          }
          return res;
        }),
    ),
  );
});

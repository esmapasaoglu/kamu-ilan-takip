// Kamu İlan Takip: çevrimdışı açılış ve doğrudan bildirim (Web Push)
const ONBELLEK = "kit-v1";
const KABUK = ["./", "index.html", "manifest.json", "apple-touch-icon.png", "simge-192.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(ONBELLEK).then(c => c.addAll(KABUK)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(adlar => Promise.all(adlar.filter(a => a !== ONBELLEK).map(a => caches.delete(a))))
    .then(() => self.clients.claim()));
});

// Önce ağ, olmazsa önbellek (sonuçlar her zaman taze gelsin)
self.addEventListener("fetch", e => {
  const istek = e.request;
  if (istek.method !== "GET" || new URL(istek.url).origin !== location.origin) return;
  e.respondWith(fetch(istek).then(yanit => {
    if (yanit.ok) {
      const kopya = yanit.clone();
      const anahtar = new URL(istek.url); anahtar.search = "";
      caches.open(ONBELLEK).then(c => c.put(anahtar.href, kopya));
    }
    return yanit;
  }).catch(() => {
    const anahtar = new URL(istek.url); anahtar.search = "";
    return caches.match(anahtar.href).then(r => r || caches.match("index.html"));
  }));
});

self.addEventListener("push", e => {
  let v = {};
  try { v = e.data ? e.data.json() : {}; } catch (_) { v = {govde: e.data && e.data.text()}; }
  e.waitUntil(self.registration.showNotification(v.baslik || "Kamu İlan Takip", {
    body: v.govde || "Yeni ilanlar var.",
    icon: "simge-192.png",
    badge: "simge-192.png",
    data: {url: v.url || "./"},
  }));
});

self.addEventListener("notificationclick", e => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({type: "window", includeUncontrolled: true}).then(liste => {
    for (const c of liste) if ("focus" in c) return c.focus();
    return self.clients.openWindow(e.notification.data.url || "./");
  }));
});

// Guarda l'aplicació al telèfon perquè s'obri sense cobertura. Les dades són a IndexedDB.
var VERSIO = "gestor-v1";
var FITXERS = ["./", "index.html", "estil.css", "config.js", "canvis.js", "drive.js", "magatzem.js", "app.js",
               "manifest.webmanifest", "img/icona-192.png", "img/icona-512.png"];

self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(VERSIO).then(function (c) { return c.addAll(FITXERS); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (e) {
  e.waitUntil(caches.keys().then(function (ks) {
    return Promise.all(ks.filter(function (k) { return k !== VERSIO; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

// Primer la xarxa (per tenir sempre l'última versió); sense cobertura, la còpia guardada.
self.addEventListener("fetch", function (e) {
  var url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin) return;
  e.respondWith(fetch(e.request).then(function (r) {
    var copia = r.clone();
    caches.open(VERSIO).then(function (c) { c.put(e.request, copia); });
    return r;
  }).catch(function () {
    return caches.match(e.request, { ignoreSearch: true }).then(function (r) { return r || caches.match("index.html"); });
  }));
});

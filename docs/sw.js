var CACHE = "mapro-v1";
var ARQUIVOS = ["./", "./index.html", "./manifest.webmanifest", "./icon.svg"];
self.addEventListener("install", function(ev){
  ev.waitUntil(caches.open(CACHE).then(function(c){ return c.addAll(ARQUIVOS); })
    .then(function(){ return self.skipWaiting(); }));
});
self.addEventListener("activate", function(ev){
  ev.waitUntil(caches.keys().then(function(chaves){
    return Promise.all(chaves.filter(function(k){ return k !== CACHE; })
      .map(function(k){ return caches.delete(k); }));
  }).then(function(){ return self.clients.claim(); }));
});
self.addEventListener("fetch", function(ev){
  if(ev.request.method !== "GET") return;
  var url = new URL(ev.request.url);
  if(url.origin !== self.location.origin) return;
  ev.respondWith(caches.match(ev.request).then(function(guardado){
    var rede = fetch(ev.request).then(function(resp){
      if(resp && resp.ok){
        var copia = resp.clone();
        caches.open(CACHE).then(function(c){ c.put(ev.request, copia); });
      }
      return resp;
    }).catch(function(){ return guardado; });
    return guardado || rede;
  }));
});

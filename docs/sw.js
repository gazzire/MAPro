var CACHE = "mapro-v4";
var ARQUIVOS = ["./manifest.webmanifest", "./icon.svg"];
self.addEventListener("install", function(ev){
  ev.waitUntil(caches.open(CACHE).then(function(c){ return c.addAll(ARQUIVOS); })
    .then(function(){ return self.skipWaiting(); }));
});
self.addEventListener("message", function(ev){
  if(ev.data && ev.data.tipo === "assumir-agora") self.skipWaiting();
});
self.addEventListener("activate", function(ev){
  ev.waitUntil(caches.keys().then(function(chaves){
    var tinhaAntiga = chaves.some(function(k){ return k !== CACHE; });
    return Promise.all(chaves.filter(function(k){ return k !== CACHE; })
      .map(function(k){ return caches.delete(k); }))
      .then(function(){ return self.clients.claim(); })
      .then(function(){
        if(!tinhaAntiga) return null;
        return self.clients.matchAll({type: "window", includeUncontrolled: true})
          .then(function(telas){
            return Promise.all(telas.map(function(tela){
              return tela.navigate(tela.url).catch(function(){ return null; });
            }));
          });
      });
  }));
});
self.addEventListener("fetch", function(ev){
  if(ev.request.method !== "GET") return;
  var url = new URL(ev.request.url);
  if(url.origin !== self.location.origin) return;
  if(url.pathname.endsWith("versao.json")){
    ev.respondWith(fetch(ev.request, {cache: "no-store"}));
    return;
  }
  var pagina = ev.request.mode === "navigate"
    || url.pathname.endsWith("/") || url.pathname.endsWith("index.html");
  if(pagina){
    ev.respondWith(fetch(ev.request, {cache: "no-store"}).then(function(resp){
      if(resp && resp.ok){
        var copia = resp.clone();
        caches.open(CACHE).then(function(c){ c.put("./index.html", copia); });
      }
      return resp;
    }).catch(function(){
      return caches.match("./index.html").then(function(g){
        return g || caches.match(ev.request);
      });
    }));
    return;
  }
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

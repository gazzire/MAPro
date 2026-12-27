// Guarda aposentada: esta versao so existe para tirar a guarda antiga
// da frente, apagar o que ela guardou e levar as telas abertas para a
// pagina nova, sem a pessoa fechar aba, usar atalho ou limpar nada.
self.addEventListener("install", function(ev){
  ev.waitUntil(self.skipWaiting());
});
self.addEventListener("activate", function(ev){
  ev.waitUntil(
    caches.keys()
      .then(function(chaves){
        return Promise.all(chaves.map(function(k){ return caches.delete(k); }));
      })
      .then(function(){ return self.registration.unregister(); })
      .then(function(){
        return self.clients.matchAll({type: "window", includeUncontrolled: true});
      })
      .then(function(telas){
        return Promise.all(telas.map(function(tela){
          var url = new URL(tela.url);
          url.searchParams.set("atualizado", String(Date.now()));
          return tela.navigate(url.toString()).catch(function(){ return null; });
        }));
      })
  );
});

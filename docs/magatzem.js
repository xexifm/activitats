// Magatzem del telèfon (IndexedDB): les fitxes baixades, els canvis per enviar i les fotos per pujar.
// Així es pot treballar sense cobertura: tot queda aquí fins que hi ha connexió.
(function () {
  "use strict";
  var db = null;

  function obrir() {
    if (db) return Promise.resolve(db);
    return new Promise(function (ok, ko) {
      var r = indexedDB.open("gestor-llicencies", 1);
      r.onupgradeneeded = function () {
        var d = r.result;
        d.createObjectStore("fitxes", { keyPath: "codi" });
        d.createObjectStore("canvis", { keyPath: "id", autoIncrement: true });
        d.createObjectStore("fotos", { keyPath: "id", autoIncrement: true });
      };
      r.onsuccess = function () { db = r.result; ok(db); };
      r.onerror = function () { ko(r.error); };
    });
  }

  function tx(store, mode, fer) {
    return obrir().then(function (d) {
      return new Promise(function (ok, ko) {
        var t = d.transaction(store, mode), s = t.objectStore(store), res;
        var r = fer(s);
        if (r) r.onsuccess = function () { res = r.result; };
        t.oncomplete = function () { ok(res); };
        t.onerror = t.onabort = function () { ko(t.error); };
      });
    });
  }

  var M = {
    fitxes: function () { return tx("fitxes", "readonly", function (s) { return s.getAll(); }); },
    fitxa: function (codi) { return tx("fitxes", "readonly", function (s) { return s.get(codi); }); },
    desarFitxa: function (f) { return tx("fitxes", "readwrite", function (s) { return s.put(f); }); },
    canvis: function (codi) {
      return tx("canvis", "readonly", function (s) { return s.getAll(); }).then(function (cs) {
        return codi ? cs.filter(function (c) { return c.codi === codi; }) : cs;
      });
    },
    afegirCanvi: function (c) { return tx("canvis", "readwrite", function (s) { return s.add(c); }); },
    treureCanvis: function (ids) {
      return tx("canvis", "readwrite", function (s) { ids.forEach(function (id) { s.delete(id); }); });
    },
    fotos: function (codi) {
      return tx("fotos", "readonly", function (s) { return s.getAll(); }).then(function (fs) {
        return codi ? fs.filter(function (f) { return f.codi === codi; }) : fs;
      });
    },
    afegirFoto: function (f) { return tx("fotos", "readwrite", function (s) { return s.add(f); }); },
    treureFoto: function (id) { return tx("fotos", "readwrite", function (s) { return s.delete(id); }); }
  };
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(function () {});
  window.Magatzem = M;
})();

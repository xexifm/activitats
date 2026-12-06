// Google Drive des del navegador: inici de sessió (Google Identity Services) i API REST v3.
// Mateix sistema que informes-Cornella: el token dura ~1 h i es renova en silenci si ja
// s'ha donat permís. Es desa a sessionStorage (no queda al telèfon en tancar l'app).
(function () {
  "use strict";
  var SCOPE = "https://www.googleapis.com/auth/drive";
  var API = "https://www.googleapis.com/drive/v3/files";
  var UPLOAD = "https://www.googleapis.com/upload/drive/v3/files";
  var tokenClient = null, token = null, caduca = 0, gis = null;

  function lsGet(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }

  (function recuperar() {
    try {
      var o = JSON.parse(sessionStorage.getItem("gl_token") || "null");
      if (o && o.t && o.exp - Date.now() > 120000) { token = o.t; caduca = o.exp; }
    } catch (e) {}
  })();

  function desar(t, segons) {
    token = t; caduca = Date.now() + (Number(segons) || 3600) * 1000;
    try { sessionStorage.setItem("gl_token", JSON.stringify({ t: token, exp: caduca })); } catch (e) {}
  }
  function oblidar() { token = null; caduca = 0; try { sessionStorage.removeItem("gl_token"); } catch (e) {} }
  function connectat() { return !!token && Date.now() < caduca - 60000; }

  function carregarGis() {
    if (gis) return gis;
    gis = new Promise(function (ok, ko) {
      var s = document.createElement("script");
      s.src = "https://accounts.google.com/gsi/client"; s.async = true;
      s.onload = ok; s.onerror = function () { gis = null; ko(new Error("No s'ha pogut carregar l'inici de sessió de Google (sense connexió?).")); };
      document.head.appendChild(s);
    });
    return gis;
  }

  function demanar(prompt) {
    return carregarGis().then(function () {
      return new Promise(function (ok, ko) {
        if (!tokenClient) {
          tokenClient = google.accounts.oauth2.initTokenClient({ client_id: CONFIG.GOOGLE_CLIENT_ID, scope: SCOPE, callback: function () {} });
        }
        tokenClient.callback = function (r) {
          if (r && r.access_token) {
            desar(r.access_token, r.expires_in); lsSet("gl_autoritzat", "1");
            if (!lsGet("gl_compte")) recordarCompte();
            ok(token);
          } else ko(new Error("Google no ha donat permís."));
        };
        tokenClient.error_callback = function (e) { ko(new Error((e && e.message) || "Inici de sessió cancel·lat.")); };
        var op = { prompt: prompt };
        if (lsGet("gl_compte")) op.hint = lsGet("gl_compte");
        tokenClient.requestAccessToken(op);
      });
    });
  }

  function recordarCompte() {
    api("https://www.googleapis.com/drive/v3/about?fields=user(emailAddress)").then(function (r) { return r.json(); })
      .then(function (d) { if (d.user && d.user.emailAddress) lsSet("gl_compte", d.user.emailAddress); }).catch(function () {});
  }

  // Des d'un toc de l'usuari.
  function connectar() { return connectat() ? Promise.resolve(token) : demanar(""); }
  // A l'arrencada: mai mostra res.
  function reconnectarSilenci() {
    if (connectat()) return Promise.resolve(true);
    if (lsGet("gl_autoritzat") !== "1" || !navigator.onLine) return Promise.resolve(false);
    return demanar("none").then(function () { return true; }, function () { return false; });
  }

  function api(url, opcions) {
    if (!connectat()) return Promise.reject(new Error("Cal iniciar sessió a Google."));
    opcions = opcions || {};
    opcions.headers = Object.assign({ Authorization: "Bearer " + token }, opcions.headers || {});
    return fetch(url, opcions).then(function (r) {
      if (r.status === 401) oblidar();
      if (!r.ok) return r.text().then(function (t) { throw new Error("Drive " + r.status + ": " + t.slice(0, 200)); });
      return r;
    });
  }

  function q(s) { return "'" + String(s).replace(/\\/g, "\\\\").replace(/'/g, "\\'") + "'"; }

  function llistar(query, camps) {
    var url = API + "?pageSize=1000&fields=files(" + (camps || "id,name,modifiedTime,version,mimeType") + ")&q=" +
      encodeURIComponent(query + " and trashed=false");
    return api(url).then(function (r) { return r.json(); }).then(function (d) { return d.files || []; });
  }

  // Fitxes: AANN.json directament dins la carpeta d'expedients.
  function llistarFitxes() {
    return llistar(q(CONFIG.DRIVE_EXPEDIENTS_FOLDER_ID) + " in parents and mimeType='application/json'").then(function (fs) {
      return fs.filter(function (f) { return /^\d{4}\.json$/.test(f.name); });
    });
  }

  function info(id) {
    return api(API + "/" + id + "?fields=id,name,modifiedTime,version").then(function (r) { return r.json(); });
  }

  function llegirJson(id) {
    return Promise.all([info(id), api(API + "/" + id + "?alt=media").then(function (r) { return r.text(); })])
      .then(function (v) { return { meta: v[0], dades: JSON.parse(v[1]) }; });
  }

  function escriureJson(id, dades) {
    var text = JSON.stringify(dades, null, 2) + "\n";
    return api(UPLOAD + "/" + id + "?uploadType=media&fields=id,name,modifiedTime,version", {
      method: "PATCH", headers: { "Content-Type": "application/json; charset=UTF-8" }, body: text
    }).then(function (r) { return r.json(); });
  }

  function carpeta(nom, pare) {
    return llistar(q(pare) + " in parents and name=" + q(nom) + " and mimeType='application/vnd.google-apps.folder'")
      .then(function (fs) { return fs.length ? fs[0].id : null; });
  }

  function crearCarpeta(nom, pare) {
    return api(API + "?fields=id", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: nom, mimeType: "application/vnd.google-apps.folder", parents: [pare] })
    }).then(function (r) { return r.json(); }).then(function (d) { return d.id; });
  }

  function existeix(nom, pare) {
    return llistar(q(pare) + " in parents and name=" + q(nom), "id").then(function (fs) { return fs.length > 0; });
  }

  function pujarFitxer(nom, pare, blob) {
    var meta = new Blob([JSON.stringify({ name: nom, parents: [pare] })], { type: "application/json" });
    var form = new FormData();
    form.append("metadata", meta);
    form.append("file", blob);
    return api(UPLOAD + "?uploadType=multipart&fields=id,name", { method: "POST", body: form })
      .then(function (r) { return r.json(); });
  }

  window.Drive = {
    connectar: connectar, reconnectarSilenci: reconnectarSilenci, connectat: connectat,
    llistarFitxes: llistarFitxes, info: info, llegirJson: llegirJson, escriureJson: escriureJson,
    carpeta: carpeta, crearCarpeta: crearCarpeta, existeix: existeix, pujarFitxer: pujarFitxer,
    compte: function () { return lsGet("gl_compte"); }
  };
})();

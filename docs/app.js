// Gestor de llicències · mòbil. Fitxes del Drive, canvis sense cobertura i fotos de la visita.
(function () {
  "use strict";
  var C = window.Canvis, D = window.Drive, M = window.Magatzem;
  var CLAU_CONFLICTES = "gl_conflictes";

  var estat = { fitxes: {}, canvis: [], fotos: [], missatge: "", enviant: false, filtre: "insitu" };

  // ------------------------------------------------------------------ utilitats
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  // [[...]] = pendent (en groc, com al PC)
  function textRic(s) {
    return esc(s).replace(/\[\[(.*?)\]\]/g, '<mark>$1</mark>').replace(/\n/g, "<br>");
  }
  function $(sel) { return document.querySelector(sel); }
  function conflictes() { try { return JSON.parse(localStorage.getItem(CLAU_CONFLICTES) || "[]"); } catch (e) { return []; } }
  function desarConflictes(l) { try { localStorage.setItem(CLAU_CONFLICTES, JSON.stringify(l)); } catch (e) {} }
  function avisa(t) { estat.missatge = t; pintarBarra(); }
  function numero(t) {
    t = String(t || "").trim().replace(/\s/g, "");
    if (!t) return null;
    if (t.indexOf(",") >= 0) t = t.replace(/\./g, "").replace(",", ".");
    var n = Number(t);
    return isNaN(n) ? undefined : n;
  }

  // La fitxa tal com es veu: la del Drive amb els canvis pendents aplicats.
  function vista(codi) {
    var f = estat.fitxes[codi];
    if (!f) return null;
    var exp = JSON.parse(JSON.stringify(f.exp));
    C.aplicarTots(exp, estat.canvis.filter(function (c) { return c.codi === codi; }));
    return exp;
  }

  function recarregarLocal() {
    return Promise.all([M.fitxes(), M.canvis(), M.fotos()]).then(function (v) {
      estat.fitxes = {};
      v[0].forEach(function (f) { estat.fitxes[f.codi] = f; });
      estat.canvis = v[1]; estat.fotos = v[2];
    });
  }

  // ------------------------------------------------------------------ canvis
  function ferCanvi(codi, ruta, valor, desc) {
    var f = estat.fitxes[codi];
    var clau = JSON.stringify(ruta);
    var previ = estat.canvis.filter(function (c) { return c.codi === codi && c.tipus === "set" && JSON.stringify(c.ruta) === clau; })[0];
    // el valor de referència és el de la fitxa amb els altres canvis pendents (p. ex. un pendent afegit sense cobertura)
    var base = JSON.parse(JSON.stringify(f.exp));
    C.aplicarTots(base, estat.canvis.filter(function (c) { return c.codi === codi && JSON.stringify(c.ruta) !== clau; }));
    var abans = previ ? previ.abans : C.llegir(base, ruta);
    var fer = previ ? M.treureCanvis([previ.id]) : Promise.resolve();
    return fer.then(function () {
      if (C.igual(valor, abans)) return;  // ha tornat al valor del Drive: no cal enviar res
      return M.afegirCanvi({ codi: codi, tipus: "set", ruta: ruta, valor: valor, abans: abans, ts: Date.now(), desc: desc });
    }).then(recarregarLocal).then(function () { pintarBarra(); enviarAviat(); });
  }

  function afegir(codi, ruta, valor, desc) {
    return M.afegirCanvi({ codi: codi, tipus: "afegir", ruta: ruta, valor: valor, ts: Date.now(), desc: desc })
      .then(recarregarLocal).then(function () { pintar(); enviarAviat(); });
  }

  // ------------------------------------------------------------------ sincronització
  var temporitzador = null;
  function enviarAviat() { clearTimeout(temporitzador); temporitzador = setTimeout(sincronitzar, 2500); }

  function sincronitzar() {
    if (estat.enviant) return Promise.resolve();
    if (!navigator.onLine) { avisa("Sense connexió: els canvis es guarden al telèfon."); return Promise.resolve(); }
    if (!D.connectat()) { pintarBarra(); return Promise.resolve(); }
    estat.enviant = true; pintarBarra();
    return enviarCanvis().then(baixarFitxes).then(pujarFotos).then(function () {
      estat.missatge = "Al dia · " + new Date().toLocaleTimeString("ca", { hour: "2-digit", minute: "2-digit" });
    }).catch(function (e) {
      estat.missatge = "No s'ha pogut sincronitzar: " + e.message;
    }).then(function () { estat.enviant = false; return recarregarLocal(); }).then(pintar);
  }

  function enviarCanvis() {
    var perCodi = {};
    estat.canvis.forEach(function (c) { (perCodi[c.codi] = perCodi[c.codi] || []).push(c); });
    return Object.keys(perCodi).reduce(function (p, codi) {
      return p.then(function () {
        var f = estat.fitxes[codi];
        return D.llegirJson(f.meta.id).then(function (r) {
          var canvis = perCodi[codi].sort(function (a, b) { return a.id - b.id; });
          var res = C.aplicarTots(r.dades, canvis);
          var escriure = res.fets.length ? (C.apuntHistorial(r.dades, res.fets), D.escriureJson(f.meta.id, r.dades)) : Promise.resolve(r.meta);
          return escriure.then(function (meta) {
            if (res.conflictes.length) {
              var l = conflictes();
              res.conflictes.forEach(function (x) { l.push({ codi: codi, canvi: x.canvi, ara: x.ara }); });
              desarConflictes(l);
            }
            return M.desarFitxa({ codi: codi, exp: r.dades, meta: Object.assign({}, f.meta, meta), baixat: Date.now() })
              .then(function () { return M.treureCanvis(canvis.map(function (c) { return c.id; })); });
          });
        });
      });
    }, Promise.resolve());
  }

  function baixarFitxes() {
    return D.llistarFitxes().then(function (fs) {
      return fs.reduce(function (p, f) {
        return p.then(function () {
          var codi = f.name.slice(0, 4), local = estat.fitxes[codi];
          if (local && String(local.meta.version) === String(f.version)) return;
          return D.llegirJson(f.id).then(function (r) {
            return M.desarFitxa({ codi: codi, exp: r.dades, meta: r.meta, baixat: Date.now() });
          });
        });
      }, Promise.resolve());
    });
  }

  var carpetesFotos = {};
  function carpetaFotos(foto) {
    var clau = foto.carpeta + "|" + foto.visita;
    if (carpetesFotos[clau]) return Promise.resolve(carpetesFotos[clau]);
    return D.carpeta(foto.carpeta, CONFIG.DRIVE_LA_FOLDER_ID).then(function (exp) {
      if (!exp) throw new Error("No es troba la carpeta «" + foto.carpeta + "» al Drive.");
      return D.carpeta("04 - Fotos", exp).then(function (id) { return id || D.crearCarpeta("04 - Fotos", exp); });
    }).then(function (fotos) {
      return D.carpeta(foto.visita, fotos).then(function (id) { return id || D.crearCarpeta(foto.visita, fotos); });
    }).then(function (id) { carpetesFotos[clau] = id; return id; });
  }

  function nomLliure(nom, carpeta, n) {
    var prova = n ? nom.replace(/(\.\w+)$/, "_" + (n + 1) + "$1") : nom;
    return D.existeix(prova, carpeta).then(function (hi) { return hi ? nomLliure(nom, carpeta, (n || 0) + 1) : prova; });
  }

  function pujarFotos() {
    return estat.fotos.reduce(function (p, foto) {
      return p.then(function () {
        return carpetaFotos(foto).then(function (carpeta) {
          return nomLliure(foto.nom, carpeta).then(function (nom) { return D.pujarFitxer(nom, carpeta, foto.blob); });
        }).then(function () { return M.treureFoto(foto.id); });
      });
    }, Promise.resolve());
  }

  // ------------------------------------------------------------------ fotos
  function reduirFoto(fitxer) {
    // màxim 2400 px i JPEG 0,85: es llegeixen bé les plaques i pesa ~10 vegades menys
    if (!window.createImageBitmap) return Promise.resolve(fitxer);
    return createImageBitmap(fitxer, { imageOrientation: "from-image" }).then(function (img) {
      var esc = Math.min(1, 2400 / Math.max(img.width, img.height));
      var cv = document.createElement("canvas");
      cv.width = Math.round(img.width * esc); cv.height = Math.round(img.height * esc);
      cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
      return new Promise(function (ok) { cv.toBlob(function (b) { ok(b || fitxer); }, "image/jpeg", 0.85); });
    }).catch(function () { return fitxer; });
  }

  function nomFoto(text, d, i) {
    var dd = function (n) { return (n < 10 ? "0" : "") + n; };
    var base = text ? text.replace(/[\\/:*?"<>|]/g, "-").trim()
      : d.getFullYear() + "-" + dd(d.getMonth() + 1) + "-" + dd(d.getDate()) + "_" + dd(d.getHours()) + dd(d.getMinutes()) + dd(d.getSeconds());
    return base + (i ? "_" + (i + 1) : "") + ".jpg";
  }

  function afegirFotos(codi, fitxers, text) {
    var f = estat.fitxes[codi], d = new Date();
    var dd = function (n) { return (n < 10 ? "0" : "") + n; };
    var visita = d.getFullYear() + "-" + dd(d.getMonth() + 1) + "-" + dd(d.getDate()) + " visita";
    avisa("Preparant " + fitxers.length + " foto" + (fitxers.length > 1 ? "s" : "") + "…");
    return Array.prototype.reduce.call(fitxers, function (p, fitxer, i) {
      return p.then(function () { return reduirFoto(fitxer); }).then(function (blob) {
        return M.afegirFoto({ codi: codi, carpeta: f.exp.carpeta, visita: visita,
          nom: nomFoto(text, d, fitxers.length > 1 ? i : 0), blob: blob, ts: Date.now() });
      });
    }, Promise.resolve()).then(recarregarLocal).then(function () { avisa("Fotos guardades al telèfon."); pintar(); enviarAviat(); });
  }

  // ------------------------------------------------------------------ pantalles
  var DADES_TITULAR = [["nom", "Nom o raó social"], ["nif", "NIF / NIE"], ["domicili", "Domicili"], ["cp", "Codi postal"],
    ["municipi", "Municipi"], ["telefon", "Telèfon"], ["correu", "Correu"], ["representant", "Representant"],
    ["representant_dni", "DNI del representant"], ["titol_ocupacio", "Títol d'ocupació del local"]];
  var DADES_ESTABLIMENT = [["nom_comercial", "Nom comercial"], ["activitat", "Activitat"], ["adreca", "Adreça"],
    ["local", "Local"], ["planta_local", "Planta i número de local"], ["horari", "Horari"],
    ["treballadors_torn", "Treballadors per torn", "num"], ["treballadors_text", "Treballadors (text)"],
    ["obrador", "Obrador", "bool"], ["coccio", "Cocció", "bool"], ["degustacio", "Degustació", "bool"]];

  function camp(codi, ruta, etiqueta, valor, tipus, desc) {
    var r = esc(JSON.stringify(ruta)), dsc = esc(desc || etiqueta);
    if (tipus === "bool")
      return '<label class="check"><input type="checkbox" data-ruta="' + r + '" data-tipus="bool" data-desc="' + dsc + '"' + (valor ? " checked" : "") + "> " + esc(etiqueta) + "</label>";
    if (tipus === "text")
      return '<label class="camp"><span>' + esc(etiqueta) + '</span><textarea rows="3" data-ruta="' + r + '" data-tipus="text" data-desc="' + dsc + '">' + esc(valor) + "</textarea></label>";
    if (tipus && tipus.opcions)
      return '<label class="camp"><span>' + esc(etiqueta) + '</span><select data-ruta="' + r + '" data-tipus="str" data-desc="' + dsc + '">' +
        tipus.opcions.map(function (o) { return "<option" + (o === valor ? " selected" : "") + ">" + esc(o) + "</option>"; }).join("") + "</select></label>";
    return '<label class="camp"><span>' + esc(etiqueta) + '</span><input type="text" ' + (tipus === "num" ? 'inputmode="decimal" ' : "") +
      'data-ruta="' + r + '" data-tipus="' + (tipus || "str") + '" data-desc="' + dsc + '" value="' + esc(valor == null ? "" : valor) + '"></label>';
  }

  function pendentsDe(codi) { return estat.canvis.filter(function (c) { return c.codi === codi; }).length; }

  function pantallaLlista() {
    var codis = Object.keys(estat.fitxes).sort().reverse();
    if (!codis.length)
      return '<p class="buit">' + (D.connectat() ? "Baixant les fitxes…" : "Inicia sessió amb Google per baixar les fitxes al telèfon.") + "</p>";
    return codis.map(function (codi) {
      var e = vista(codi), est = e.establiment || {};
      var oberts = (e.pendents || []).filter(function (p) { return !p.resolt; }).length;
      var revisar = ((e.normativa || {}).punts || []).filter(function (p) { return ["", "P", "AC"].indexOf(p.estat || "") >= 0; }).length;
      var n = pendentsDe(codi), fotos = estat.fotos.filter(function (f) { return f.codi === codi; }).length;
      return '<a class="targeta" href="#/e/' + codi + '/normativa"><b>' + codi + " · " + esc(est.nom_comercial || est.activitat || e.carpeta) + "</b>" +
        '<span class="gris">' + esc(est.adreca || "") + "</span>" +
        '<span><span class="etiqueta">' + esc(e.estat) + "</span> " + oberts + " pendents · " + revisar + " punts per revisar" +
        (n ? ' · <b class="groc">' + n + " canvis per enviar</b>" : "") + (fotos ? ' · <b class="groc">' + fotos + " fotos per pujar</b>" : "") + "</span></a>";
    }).join("");
  }

  var PESTANYES = [["normativa", "Normativa"], ["pendents", "Pendents"], ["fotos", "Fotos"], ["dades", "Dades"], ["resum", "Resum"]];

  function pantallaExpedient(codi, pest) {
    var e = vista(codi);
    if (!e) return '<p class="buit">No hi ha la fitxa ' + esc(codi) + ' al telèfon. <a href="#/">Torna</a></p>';
    var est = e.establiment || {};
    var cap = '<div class="cap"><a href="#/" class="enrere">‹</a><div><b>' + codi + " · " + esc(est.nom_comercial || est.activitat || "") +
      '</b><br><span class="gris">' + esc(est.adreca || "") + "</span></div></div>" +
      '<nav class="pest">' + PESTANYES.map(function (p) {
        return '<a href="#/e/' + codi + "/" + p[0] + '"' + (p[0] === pest ? ' class="activa"' : "") + ">" + p[1] + "</a>";
      }).join("") + "</nav>";
    var cos = { normativa: pNormativa, pendents: pPendents, fotos: pFotos, dades: pDades, resum: pResum }[pest] || pNormativa;
    return cap + '<div data-codi="' + codi + '">' + cos(codi, e) + "</div>";
  }

  function textCalc(p, camp) {
    if (p.calculat && p.calculat[camp] != null) return textRic(p.calculat[camp]);
    return textRic(p[camp]);
  }

  function pNormativa(codi, e) {
    var n = e.normativa || {}, punts = n.punts || [];
    var titols = {}; (n.blocs || []).forEach(function (b) { titols[b.clau] = b.titol; });
    var ordre = (n.ordre && n.ordre.length ? n.ordre : (n.blocs || []).map(function (b) { return b.clau; })).slice();
    punts.forEach(function (p) { if (ordre.indexOf(p.bloc) < 0) ordre.push(p.bloc); });
    var insitu = function (p) { var t = String(p.in_situ || "").trim(); return t && t !== "-"; };
    var filtres = { insitu: ["In situ", insitu], revisar: ["Per revisar", function (p) { return ["", "P", "AC"].indexOf(p.estat || "") >= 0; }],
      tots: ["Tots", function () { return true; }] };
    var f = filtres[estat.filtre] || filtres.insitu;
    var fets = punts.filter(function (p) { return p.comprovat_in_situ; }).length, ambInsitu = punts.filter(insitu).length;
    var h = '<div class="filtres">' + Object.keys(filtres).map(function (k) {
      return '<button data-filtre="' + k + '"' + (k === estat.filtre ? ' class="actiu"' : "") + ">" + filtres[k][0] + " (" + punts.filter(filtres[k][1]).length + ")</button>";
    }).join("") + '</div><p class="gris petit">Comprovats in situ: ' + fets + " de " + ambInsitu + "</p>";
    ordre.forEach(function (bloc) {
      var del = punts.filter(function (p) { return p.bloc === bloc && f[1](p); });
      if (!del.length) return;
      h += '<h3>' + esc(titols[bloc] || bloc) + "</h3>";
      del.forEach(function (p) {
        var r = ["normativa", "punts", { id: p.id }];
        var err = C.errorPunt(p);
        h += '<div class="punt est-' + esc(p.estat || "buit") + '"><div class="punt-cap"><b>' + esc(p.codi || p.id) + "</b> " + textCalc(p, "referencia") +
          (p.quantitatiu ? ' <span class="quant">quantitatiu</span>' : "") + "</div>" +
          '<div class="exig">' + textCalc(p, "exigencia") + "</div>" +
          (insitu(p) ? '<div class="insitu">In situ: ' + textCalc(p, "in_situ") + "</div>" : "") +
          (p.calculat && p.calculat.justificacio != null ? '<div class="calc">' + textRic(p.calculat.justificacio) + "</div>" : "") +
          '<div class="estats">' + ["C", "NC", "P", "AC", "NA", "INFO"].map(function (k) {
            return '<button data-punt="' + esc(p.id) + '" data-estat="' + k + '"' + (p.estat === k ? ' class="actiu"' : "") + ">" + C.ESTATS_PUNT[k] + "</button>";
          }).join("") + "</div>" +
          camp(codi, r.concat("comprovat_in_situ"), "Comprovat in situ", p.comprovat_in_situ, "bool", "Normativa " + (p.codi || p.id)) +
          '<details' + (p.quantitatiu || err ? " open" : "") + '><summary>Valor, font i justificació</summary>' +
          camp(codi, r.concat("valor_projecte"), "Valor del projecte", p.valor_projecte, "str", "Normativa " + (p.codi || p.id)) +
          camp(codi, r.concat("font"), "Font", p.font, "str", "Normativa " + (p.codi || p.id)) +
          camp(codi, r.concat("justificacio"), p.calculat && p.calculat.justificacio != null ? "Justificació (plantilla)" : "Justificació", p.justificacio, "text", "Normativa " + (p.codi || p.id)) +
          "</details>" + (err ? '<p class="error">' + esc(err) + "</p>" : "") + "</div>";
      });
    });
    return h || '<p class="buit">Cap punt amb aquest filtre.</p>';
  }

  function pPendents(codi, e) {
    var ps = (e.pendents || []).slice();
    var ordre = function (p) { return (p.resolt ? 10 : 0) + Math.max(0, C.GRAVETATS.indexOf(p.gravetat)); };
    ps.sort(function (a, b) { return ordre(a) - ordre(b); });
    var h = ps.map(function (p) {
      var r = ["pendents", { text: p.text }, "resolt"];
      return '<div class="pendent' + (p.resolt ? " resolt" : "") + '"><label class="check"><input type="checkbox" data-ruta="' + esc(JSON.stringify(r)) +
        '" data-tipus="bool" data-desc="Pendents"' + (p.resolt ? " checked" : "") + '> <span><span class="etiqueta g-' + esc(p.gravetat) + '">' + esc(p.gravetat) + "</span> " +
        (p.tema ? "<b>" + esc(p.tema) + "</b> · " : "") + textRic(p.text) + "</span></label></div>";
    }).join("");
    return h + '<form class="nou-pendent"><h3>Pendent nou</h3>' +
      '<label class="camp"><span>Gravetat</span><select name="gravetat">' + C.GRAVETATS.map(function (g) { return "<option" + (g === "Comprovació" ? " selected" : "") + ">" + g + "</option>"; }).join("") + "</select></label>" +
      '<label class="camp"><span>Tema</span><input name="tema" type="text"></label>' +
      '<label class="camp"><span>Pendent</span><textarea name="text" rows="3" required></textarea></label>' +
      '<button class="primari">Afegeix</button></form>';
  }

  function pFotos(codi, e) {
    var cua = estat.fotos.filter(function (f) { return f.codi === codi; });
    return '<form class="fotos"><p class="gris">Van a <b>' + esc(e.carpeta) + '\\04 - Fotos\\AAAA-MM-DD visita</b>. Sense cobertura es guarden al telèfon i es pugen després.</p>' +
      '<label class="camp"><span>Nom (opcional; per a una placa: «Element 3 - Cafetera»)</span><input name="nom" type="text"></label>' +
      '<label class="boto-gran primari">Fes o tria fotos<input name="fitxers" type="file" accept="image/*" capture="environment" multiple hidden></label>' +
      '<label class="boto-gran">De la galeria<input name="galeria" type="file" accept="image/*" multiple hidden></label></form>' +
      (cua.length ? "<h3>Per pujar (" + cua.length + ")</h3><ul class='cua'>" + cua.map(function (f) { return "<li>" + esc(f.visita + " / " + f.nom) + "</li>"; }).join("") + "</ul>" : "");
  }

  function pDades(codi, e) {
    var t = e.titular || {}, s = e.establiment || {};
    return "<h3>Titular</h3>" + DADES_TITULAR.map(function (c) { return camp(codi, ["titular", c[0]], c[1], t[c[0]], c[2], "Titular · " + c[1]); }).join("") +
      "<h3>Establiment</h3>" + DADES_ESTABLIMENT.map(function (c) { return camp(codi, ["establiment", c[0]], c[1], s[c[0]], c[2], "Establiment · " + c[1]); }).join("") +
      '<p class="gris petit">Superfícies, ocupació i potències surten de la geometria (dades.py): es canvien al PC.</p>';
  }

  function pResum(codi, e) {
    var sup = e.superficies || {}, l = (e.historial || []).slice(-5).reverse();
    var conf = conflictes().filter(function (x) { return x.codi === codi; });
    return camp(codi, ["estat"], "Estat de l'expedient", e.estat, { opcions: C.ESTATS }, "Estat") +
      camp(codi, ["notes"], "Notes", e.notes, "text", "Notes") +
      '<p class="gris">Superfícies: ' + esc([sup.util, sup.construida, sup.neta_venda].filter(function (v) { return v != null; }).join(" / ")) + " m² (útil / construïda / neta de venda)</p>" +
      (conf.length ? "<h3>Canvis que no s'han desat</h3>" + conf.map(function (x, i) {
        return '<div class="conflicte">' + esc(x.canvi.desc || "") + ": al Drive ara hi ha «" + esc(JSON.stringify(x.ara)) + "», tu hi volies «" + esc(JSON.stringify(x.canvi.valor)) +
          '». <button data-conf="' + i + '" data-accio="meu">Posa el meu</button> <button data-conf="' + i + '" data-accio="deixa">Deixa el del Drive</button></div>';
      }).join("") : "") +
      "<h3>Últims canvis</h3><ul class='historial'>" + l.map(function (x) { return "<li>" + esc(x.data) + " · " + esc(x.canvi) + "</li>"; }).join("") + "</ul>";
  }

  // ------------------------------------------------------------------ pintar
  function pintarBarra() {
    var n = estat.canvis.length, f = estat.fotos.length;
    var t = !navigator.onLine ? "Sense connexió" : !D.connectat() ? "" : estat.enviant ? "Enviant…" : estat.missatge;
    $("#barra").innerHTML = (D.connectat() ? "" : '<button id="entrar" class="primari">Inicia sessió amb Google</button> ') +
      (n || f ? '<b class="groc">' + (n ? n + " canvis" : "") + (n && f ? " i " : "") + (f ? f + " fotos" : "") + " per enviar</b> " : "") +
      '<span class="gris">' + esc(t) + "</span>";
  }

  function pintar() {
    var m = location.hash.match(/^#\/e\/(\d{4})(?:\/(\w+))?/);
    var y = window.scrollY, mateixa = pintar.ultim === location.hash;
    $("#app").innerHTML = m ? pantallaExpedient(m[1], m[2] || "normativa") : pantallaLlista();
    pintar.ultim = location.hash;
    if (mateixa) window.scrollTo(0, y);
    pintarBarra();
  }

  // ------------------------------------------------------------------ esdeveniments
  function codiActual() { var m = location.hash.match(/^#\/e\/(\d{4})/); return m && m[1]; }

  document.addEventListener("change", function (ev) {
    var el = ev.target, codi = codiActual();
    if (el.name === "fitxers" || el.name === "galeria") {
      if (el.files && el.files.length) afegirFotos(codi, el.files, el.form.nom.value).then(function () { el.value = ""; });
      return;
    }
    if (!el.dataset || !el.dataset.ruta || !codi) return;
    var ruta = JSON.parse(el.dataset.ruta), t = el.dataset.tipus, v;
    if (t === "bool") v = el.checked;
    else if (t === "num") { v = numero(el.value); if (v === undefined) { alert("«" + el.value + "» no és un número."); return; } }
    else v = el.value.trim();
    // les regles del PC: cap «Compleix» quantitatiu sense valor i font
    if (ruta[0] === "normativa") {
      var p = JSON.parse(JSON.stringify(C.llegir(vista(codi), ruta.slice(0, 3))));
      p[ruta[3]] = v;
      var err = C.errorPunt(p);
      if (err && ["valor_projecte", "font", "justificacio"].indexOf(ruta[3]) >= 0 && (p.estat === "C" || p.estat === "NA")) {
        alert(err + " Canvia primer l'estat.");
        el.value = C.llegir(vista(codi), ruta) || ""; return;
      }
    }
    ferCanvi(codi, ruta, v, el.dataset.desc).then(function () { if (ruta[0] === "pendents" || ruta[0] === "estat") pintar(); });
  });

  document.addEventListener("click", function (ev) {
    var el = ev.target.closest("button, [data-filtre]"), codi = codiActual();
    if (!el) return;
    if (el.id === "entrar") {
      D.connectar().then(function () { pintar(); return sincronitzar(); }).catch(function (e) { avisa(e.message); });
      return;
    }
    if (el.dataset.filtre) { estat.filtre = el.dataset.filtre; try { localStorage.setItem("gl_filtre", estat.filtre); } catch (e) {} pintar(); return; }
    if (el.dataset.punt) {
      var ruta = ["normativa", "punts", { id: el.dataset.punt }];
      var p = JSON.parse(JSON.stringify(C.llegir(vista(codi), ruta)));
      p.estat = p.estat === el.dataset.estat ? "" : el.dataset.estat;
      var err = C.errorPunt(p);
      if (err) { alert(err); return; }
      ferCanvi(codi, ruta.concat("estat"), p.estat, "Normativa " + (p.codi || p.id)).then(pintar);
      return;
    }
    if (el.dataset.conf) {
      var l = conflictes(), i = Number(el.dataset.conf), x = l[i];
      l.splice(i, 1); desarConflictes(l);
      if (el.dataset.accio === "meu")
        M.afegirCanvi(Object.assign({}, x.canvi, { id: undefined, abans: x.ara, ts: Date.now() }))
          .then(recarregarLocal).then(function () { pintar(); enviarAviat(); });
      else pintar();
    }
  });

  document.addEventListener("submit", function (ev) {
    var f = ev.target;
    ev.preventDefault();
    if (!f.classList.contains("nou-pendent")) return;
    var text = f.text.value.trim();
    if (!text) return;
    afegir(codiActual(), ["pendents"], { gravetat: f.gravetat.value, tema: f.tema.value.trim(), text: text, data: C.avuiDMA(), resolt: false }, "Pendent nou");
  });

  // l'id de IndexedDB no ha d'anar dins el canvi nou
  var afegirOriginal = M.afegirCanvi;
  M.afegirCanvi = function (c) { var d = Object.assign({}, c); delete d.id; return afegirOriginal(d); };

  window.addEventListener("hashchange", pintar);
  window.addEventListener("online", function () { pintarBarra(); D.reconnectarSilenci().then(sincronitzar); });
  window.addEventListener("offline", pintarBarra);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) sincronitzar(); });

  // ------------------------------------------------------------------ inici
  try { estat.filtre = localStorage.getItem("gl_filtre") || "insitu"; } catch (e) {}
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(function () {});
  recarregarLocal().then(pintar).then(function () { return D.reconnectarSilenci(); }).then(function (ok) {
    pintar(); if (ok) return sincronitzar();
  });
})();

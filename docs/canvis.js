// Canvis de la fitxa fets al mòbil, i com s'apliquen a la fitxa del Drive.
// Cada canvi és petit (un camp) i porta el valor que hi havia abans: en enviar-lo, només
// s'escriu si al Drive encara hi ha aquell valor. Si algú (el PC) l'ha canviat mentrestant,
// és un conflicte i no se sobreescriu res: es mostra perquè en Sergi triï.
//
// canvi = { id, codi, tipus: "set" | "afegir", ruta: [...], valor, abans, ts, desc }
// Cada element de la ruta és una clau, o {id: "..."} (punt de normativa) o {text: "..."} (pendent).
(function (exp) {
  "use strict";

  var ESTATS = ["Encàrrec", "Presa de dades", "Redacció", "Pendent de signatures", "Presentat",
                "Requeriment/esmena", "Concedit", "Tancat"];
  var ESTATS_PUNT = { C: "Compleix", NC: "No compleix", P: "Pendent", AC: "A comprovar", NA: "No aplica", INFO: "Dada", "": "Sense revisar" };
  var GRAVETATS = ["Bloquejant", "Imprescindible", "Actuació", "Comprovació"];

  function igual(a, b) {
    if (a === b) return true;
    if ((a === undefined || a === null || a === "") && (b === undefined || b === null || b === "")) return true;
    return JSON.stringify(a) === JSON.stringify(b);
  }

  function pas(obj, p) {
    if (obj == null) return undefined;
    if (typeof p === "object" && p !== null) {
      if (!Array.isArray(obj)) return undefined;
      var k = Object.keys(p)[0];
      for (var i = 0; i < obj.length; i++) if (obj[i] && obj[i][k] === p[k]) return obj[i];
      return undefined;
    }
    return obj[p];
  }

  function llegir(obj, ruta) {
    for (var i = 0; i < ruta.length; i++) { obj = pas(obj, ruta[i]); if (obj === undefined) return undefined; }
    return obj;
  }

  // Retorna "ok", "ja" (ja hi era), "conflicte" o "no trobat".
  function aplicar(fitxa, c) {
    if (c.tipus === "afegir") {
      var llista = llegir(fitxa, c.ruta);
      if (!Array.isArray(llista)) return "no trobat";
      for (var i = 0; i < llista.length; i++) {
        if (igual(llista[i], c.valor)) return "ja";
        // un pendent ja afegit (i potser ja marcat com a resolt): no es duplica
        if (c.valor && c.valor.text !== undefined && llista[i] && llista[i].text === c.valor.text) return "ja";
      }
      llista.push(JSON.parse(JSON.stringify(c.valor)));
      return "ok";
    }
    var pare = llegir(fitxa, c.ruta.slice(0, -1));
    var clau = c.ruta[c.ruta.length - 1];
    if (pare == null || typeof pare !== "object" || typeof clau !== "string") return "no trobat";
    var ara = pare[clau];
    if (igual(ara, c.valor)) return "ja";
    if (!igual(ara, c.abans)) return "conflicte";
    pare[clau] = c.valor;
    // com al PC: un punt amb l'estat calculat que es canvia a mà deixa de ser calculat
    if (clau === "estat" && pare.estat_expr !== undefined && pare.id !== undefined) delete pare.estat_expr;
    return "ok";
  }

  // Aplica una llista de canvis; retorna {fets, ja, conflictes, perduts}.
  function aplicarTots(fitxa, canvis) {
    var r = { fets: [], ja: [], conflictes: [], perduts: [] };
    canvis.forEach(function (c) {
      var e = aplicar(fitxa, c);
      if (e === "ok") r.fets.push(c);
      else if (e === "ja") r.ja.push(c);
      else if (e === "conflicte") r.conflictes.push({ canvi: c, ara: llegir(fitxa, c.ruta) });
      else r.perduts.push(c);
    });
    return r;
  }

  // Les mateixes regles que el PC (model.validar) per a un punt.
  function errorPunt(p) {
    if (p.estat === "C" && p.quantitatiu && !(String(p.valor_projecte || "").trim() && String(p.font || "").trim()))
      return "Per marcar «Compleix» en un punt quantitatiu cal el valor del projecte i la font.";
    if (p.estat === "NA" && !String(p.justificacio || "").trim())
      return "Per marcar «No aplica» cal escriure el motiu (justificació).";
    return "";
  }

  function dosDigits(n) { return (n < 10 ? "0" : "") + n; }
  function araText(d) {
    d = d || new Date();
    return d.getFullYear() + "-" + dosDigits(d.getMonth() + 1) + "-" + dosDigits(d.getDate()) + " " +
      dosDigits(d.getHours()) + ":" + dosDigits(d.getMinutes());
  }
  function avuiDMA(d) {
    d = d || new Date();
    return dosDigits(d.getDate()) + "/" + dosDigits(d.getMonth() + 1) + "/" + d.getFullYear();
  }

  function apuntHistorial(fitxa, fets, d) {
    var descs = [];
    fets.forEach(function (c) { if (c.desc && descs.indexOf(c.desc) < 0) descs.push(c.desc); });
    var text = "Mòbil: " + (descs.slice(0, 6).join(", ") || fets.length + " canvis") +
      (descs.length > 6 ? " i " + (descs.length - 6) + " més" : "");
    (fitxa.historial = fitxa.historial || []).push({ data: araText(d), canvi: text });
  }

  exp.Canvis = {
    ESTATS: ESTATS, ESTATS_PUNT: ESTATS_PUNT, GRAVETATS: GRAVETATS,
    igual: igual, llegir: llegir, aplicar: aplicar, aplicarTots: aplicarTots, errorPunt: errorPunt,
    apuntHistorial: apuntHistorial, araText: araText, avuiDMA: avuiDMA
  };
})(typeof module !== "undefined" ? module.exports : window);

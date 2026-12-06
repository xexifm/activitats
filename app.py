# -*- coding: utf-8 -*-
"""Gestor de llicències d'activitats: aplicació web local (http://localhost:8765).

S'obre amb GESTOR.bat. Només escriu a la carpeta dades, el que crea «Nou expedient» i, amb confirmació,
les versions noves de «Regenera documents» (l'anterior a 05 - Antic).
"""
from __future__ import annotations

import os
import re
from datetime import datetime

from flask import Flask, abort, flash, redirect, render_template, request, url_for

import bd
import carpeta as C
import derivats
import formulari as F
import importar
import model
import regenerar as R
from config import carregar

app = Flask(__name__)
app.secret_key = "gestor-llicencies-local"  # només per als missatges flash (aplicació local)
app.config["MAX_FORM_PARTS"] = 50_000  # la pestanya Normativa envia uns 1.500 camps
CFG = carregar()


@app.template_filter("euros")
def _euros(v):
    return model.euros(v)


@app.template_filter("xifra")
def _xifra(v, dec=2):
    if v in (None, ""):
        return ""
    if isinstance(v, (int, float)):
        return f"{v:,.{dec}f}".replace(",", "·").replace(".", ",").replace("·", ".")
    return str(v)


@app.context_processor
def _globals():
    return {"ESTATS": model.ESTATS, "ESTATS_PUNT": model.ESTATS_PUNT, "model_balanc": model.balanc}


# ---------------------------------------------------------------- tauler

def _ultima_modificacio(exp: dict) -> str:
    if exp.get("historial"):
        return exp["historial"][-1].get("data", "")
    return ""


def fila_tauler(codi: str, carpeta, exp: dict | None) -> dict:
    """Resum d'un expedient per a la taula del tauler."""
    if exp is None:
        return {"codi": codi, "carpeta": carpeta.name if carpeta else "", "sense_fitxa": True,
                "establiment": carpeta.name.split(" - ", 1)[-1] if carpeta else "", "adreca": "",
                "tramit": "", "estat": "", "pendents_greus": 0, "per_signar": 0, "modificat": "",
                "sense_carpeta": False}
    e = exp["establiment"]
    greus = sum(1 for p in exp["pendents"] if not p.get("resolt")
                and p.get("gravetat") in ("Bloquejant", "Imprescindible"))
    bloquejants = sum(1 for p in exp["pendents"] if not p.get("resolt") and p.get("gravetat") == "Bloquejant")
    per_signar = sum(1 for d in exp["documents_signar"] if d.get("estat") != "Signat")
    return {"codi": codi, "carpeta": exp.get("carpeta", ""), "sense_fitxa": False,
            "establiment": " · ".join(x for x in (e.get("nom_comercial"), e.get("activitat")) if x),
            "adreca": e.get("adreca", ""), "tramit": exp.get("tramit", ""), "estat": exp.get("estat", ""),
            "pendents_greus": greus, "bloquejants": bloquejants, "per_signar": per_signar,
            "modificat": _ultima_modificacio(exp), "sense_carpeta": carpeta is None}


def files_tauler() -> tuple[list[dict], list[str]]:
    carpetes, avisos = C.carpetes_expedients(CFG)
    codis, conflictes = bd.llistar_codis(CFG)
    avisos += [f"Còpia de conflicte de Drive a dades/expedients:«{n}» (no es fa servir)" for n in conflictes]
    files = []
    for codi in sorted(set(carpetes) | set(codis)):
        exp = None
        if codi in codis:
            try:
                exp, _ = bd.llegir(CFG, codi)
            except Exception as e:  # noqa: BLE001 - es mostra al tauler
                avisos.append(f"No es pot llegir la fitxa {codi}: {e}")
        files.append(fila_tauler(codi, carpetes.get(codi), exp))
    return files, avisos


@app.route("/")
def tauler():
    files, avisos = files_tauler()
    estat = request.args.get("estat", "")
    q = request.args.get("q", "").strip()
    visibles = files
    if estat == "sense fitxa":
        visibles = [f for f in visibles if f["sense_fitxa"]]
    elif estat:
        visibles = [f for f in visibles if f["estat"] == estat]
    if q:
        nq = importar.normalitza(q)
        visibles = [f for f in visibles if nq in importar.normalitza(
            " ".join(str(f[k]) for k in ("codi", "carpeta", "establiment", "adreca", "estat")))]
    compte = {e: sum(1 for f in files if f["estat"] == e) for e in model.ESTATS}
    return render_template("tauler.html", files=visibles, total=len(files), estat=estat, q=q,
                           compte=compte, sense_fitxa=sum(1 for f in files if f["sense_fitxa"]),
                           avisos=avisos)


# ---------------------------------------------------------------- honoraris (tots els expedients)

@app.route("/honoraris")
def honoraris():
    files, totals = [], {"base": 0.0, "irpf": 0.0, "net": 0.0, "pertoca_s": 0.0, "pertoca_a": 0.0,
                         "cobrat_s": 0.0, "cobrat_a": 0.0, "saldo_s": 0.0, "pendent": 0.0}
    codis, _ = bd.llistar_codis(CFG)
    for codi in codis:
        exp, _ = bd.llegir(CFG, codi)
        h = exp["honoraris"]
        if h.get("base") is None and not h.get("cobraments"):
            files.append({"codi": codi, "exp": exp, "calc": None})
            continue
        c = model.calcul_honoraris(h)
        files.append({"codi": codi, "exp": exp, "calc": c})
        for k, v in (("base", c["base"]), ("irpf", c["irpf"]), ("net", c["net"]),
                     ("pertoca_s", c["pertoca"]["Sergi"]), ("pertoca_a", c["pertoca"]["Andrea"]),
                     ("cobrat_s", c["cobrat"]["Sergi"]), ("cobrat_a", c["cobrat"]["Andrea"]),
                     ("saldo_s", c["saldo"]["Sergi"]), ("pendent", c["pendent_cobrar"])):
            totals[k] = round(totals[k] + v, 2)
    return render_template("honoraris.html", files=files, totals=totals, balanc=model.balanc(totals["saldo_s"]))


# ---------------------------------------------------------------- nou expedient

RE_NOM_PROHIBIT = re.compile(r'[\\/:*?"<>|]')


def _codi_seguent() -> str:
    carpetes, _ = C.carpetes_expedients(CFG)
    codis, _ = bd.llistar_codis(CFG)
    any_ = f"{datetime.now():%y}"
    usats = [int(c[2:]) for c in set(carpetes) | set(codis) if c.startswith(any_)]
    return f"{any_}{(max(usats) + 1 if usats else 1):02d}"


def _llegeix_me_nou(d: dict) -> str:
    tramit = "memòria + certificat" if d["tramit"] == "A" else "només certificat"
    linies = [
        f"{d['codi']} · {d['adreca'].upper()} — «{d['nom_comercial'] or d['activitat']}»",
        f"Tràmit {d['tramit']}: {tramit}",
        f"Carpeta creada pel gestor el {datetime.now():%d/%m/%Y}",
        "Carpeta compartida «Llicències Activitats_Andrea&Xexi» revisada: (pendent)",
        "",
        f"Titular: {d['titular'] or '(pendent)'}",
        f"Activitat: {d['activitat']}",
        "",
        "Les dades de l'expedient són a la fitxa del gestor (01 - GENERAL\\04 - GESTOR).",
    ]
    return "\n".join(linies) + "\n"


def _dades_nou(form) -> tuple[dict, list[str]]:
    d = {k: (form.get(k) or "").strip() for k in ("codi", "adreca", "activitat", "nom_comercial", "tramit",
                                                    "titular", "carpeta")}
    errors = []
    if not re.fullmatch(r"\d{4}", d["codi"]):
        errors.append("El codi ha de tenir 4 xifres (p. ex. 2639).")
    for k, nom in (("adreca", "l'adreça"), ("activitat", "l'activitat")):
        if not d[k]:
            errors.append(f"Falta {nom}.")
    if d["tramit"] not in ("A", "B"):
        errors.append("Tria el tràmit (A o B).")
    if not d["carpeta"] and d["codi"]:
        d["carpeta"] = f"{d['codi']} - {d['adreca']} {d['activitat']}".upper()
    d["carpeta"] = re.sub(r"\s+", " ", d["carpeta"]).strip()
    if RE_NOM_PROHIBIT.search(d["carpeta"]):
        errors.append('El nom de la carpeta no pot tenir \\ / : * ? " < > |')
    elif d["carpeta"] and not d["carpeta"].startswith(d["codi"] + " - "):
        errors.append(f"El nom de la carpeta ha de començar per «{d['codi']} - ».")
    carpetes, _ = C.carpetes_expedients(CFG)
    if d["codi"] in carpetes or bd.existeix(CFG, d["codi"]):
        errors.append(f"Ja hi ha un expedient {d['codi']}.")
    if d["carpeta"] and (CFG.carpeta_la / d["carpeta"]).exists():
        errors.append(f"Ja existeix la carpeta «{d['carpeta']}».")
    return d, errors


@app.route("/nou", methods=["GET", "POST"])
def nou_expedient():
    if request.method == "GET":
        d = {"codi": _codi_seguent(), "tramit": "B"}
        return render_template("nou.html", d=d, errors=[], pla=None)
    d, errors = _dades_nou(request.form)
    if errors:
        return render_template("nou.html", d=d, errors=errors, pla=None), 400
    if not request.form.get("confirmar"):
        return render_template("nou.html", d=d, errors=[], pla=C.pla_expedient_nou(CFG, d["codi"], d["carpeta"]),
                               llegeix_me=_llegeix_me_nou(d))
    exp = model.expedient_buit(d["codi"], d["carpeta"])
    exp["tramit"], exp["dates"]["encarrec"] = d["tramit"], f"{datetime.now():%Y-%m-%d}"
    exp["establiment"].update({"adreca": d["adreca"], "activitat": d["activitat"], "nom_comercial": d["nom_comercial"]})
    exp["titular"]["nom"] = d["titular"]
    exp["honoraris"]["any"] = 2000 + int(d["codi"][:2])
    if CFG.fitxer_cataleg.exists():  # els expedients nous comencen amb el catàleg sencer
        cataleg = bd.llegir_json(CFG.fitxer_cataleg)
        exp["normativa"]["punts"] = importar.punts_del_cataleg(cataleg)
        exp["normativa"]["blocs"] = [{"clau": b["num"], "apartat": "", "titol": f"{b['num']} · {b['titol']}"}
                                     for b in cataleg.get("blocs", [])]
    C.crear_expedient(CFG, exp, _llegeix_me_nou(d))
    bd.crear(CFG, exp, "Expedient nou", validar_punts=False)
    flash(f"Expedient {d['codi']} creat: carpeta «{d['carpeta']}» i fitxa.")
    return redirect(url_for("fitxa", codi=d["codi"], pestanya="resum"))


# ---------------------------------------------------------------- crear la fitxa d'una carpeta existent

def _pla_un(codi: str):
    pla = importar.planificar(CFG)
    el = next((e for e in pla.elements if e.codi == codi), None)
    return pla, el


@app.route("/crear-fitxa/<codi>", methods=["GET", "POST"])
def crear_fitxa(codi):
    if bd.existeix(CFG, codi):
        flash(f"L'expedient {codi} ja té fitxa.")
        return redirect(url_for("tauler"))
    pla, el = _pla_un(codi)
    if el is None:
        abort(404)
    if request.method == "POST":
        if el.exp is None:
            flash(f"No s'ha pogut importar {codi}.")
            return redirect(url_for("tauler"))
        bd.crear(CFG, el.exp, f"Fitxa creada des del tauler ({el.origen})", validar_punts=False)
        flash(f"Fitxa {codi} creada.")
        return redirect(url_for("tauler"))
    sub = importar.Pla(elements=[el])
    return render_template("crear_fitxa.html", codi=codi, el=el, informe=importar.informe(sub))


# ---------------------------------------------------------------- fitxa de l'expedient

PESTANYES = [("resum", "Resum"), ("titular", "Titular"), ("establiment", "Establiment i superfícies"),
             ("normativa", "Normativa"), ("documents", "Documents"), ("pendents", "Pendents"),
             ("honoraris", "Honoraris"), ("fitxers", "Fitxers")]


def _carpeta(codi: str, exp: dict | None = None):
    carpetes, _ = C.carpetes_expedients(CFG)
    return carpetes.get(codi)


def context_fitxa(codi: str, exp: dict, pestanya: str) -> dict:
    carp = _carpeta(codi, exp)
    ctx = {"codi": codi, "exp": exp, "pestanya": pestanya, "PESTANYES": PESTANYES, "F": F,
           "carpeta": carp, "errors": [], "conflicte": False}
    if pestanya == "resum":
        ctx["compte_norm"] = model.comptadors_normativa(exp)
        ctx["pendents_oberts"] = [p for p in exp["pendents"] if not p.get("resolt")]
        ctx["per_signar"] = [d for d in exp["documents_signar"] if d.get("estat") != "Signat"]
        ctx["per_rebre"] = [d for d in exp["documents_rebre"] if d.get("aplica") and d.get("estat") == "Pendent"]
    if pestanya == "titular":
        ctx["domicili_complet"] = derivats.titular_domicili_complet(exp["titular"])
    if pestanya == "documents" and carp:
        ctx["troba"] = lambda nom: C.troba_fitxer(carp, nom)
    if pestanya == "honoraris":
        ctx["calc"] = model.calcul_honoraris(exp["honoraris"])
    if pestanya == "fitxers" and carp:
        ctx["seccions"] = C.llistar_fitxers(carp)
    return ctx


@app.route("/expedient/<codi>")
def expedient(codi):
    return redirect(url_for("fitxa", codi=codi, pestanya="resum"))


@app.route("/expedient/<codi>/<pestanya>", methods=["GET", "POST"])
def fitxa(codi, pestanya):
    if pestanya not in dict(PESTANYES) or not bd.existeix(CFG, codi):
        abort(404)
    exp, marca = bd.llegir(CFG, codi)
    if request.method == "GET":
        ctx = context_fitxa(codi, exp, pestanya)
        return render_template(f"fitxa_{pestanya}.html", marca=marca, **ctx)
    marca_form = request.form.get("marca", "")
    try:
        nou, canvis = F.aplicar(exp, request.form)
    except F.ErrorFormulari as e:
        ctx = context_fitxa(codi, exp, pestanya)
        ctx["errors"] = [str(e)]
        return render_template(f"fitxa_{pestanya}.html", marca=marca_form, **ctx), 400
    if not canvis:
        flash("No hi havia cap canvi.")
        return redirect(url_for("fitxa", codi=codi, pestanya=pestanya))
    try:
        bd.desar(CFG, nou, marca_form, F.descriure_canvis(canvis, dict(PESTANYES)[pestanya]))
    except bd.Conflicte as e:
        ctx = context_fitxa(codi, nou, pestanya)
        ctx["errors"], ctx["conflicte"] = [str(e)], True
        return render_template(f"fitxa_{pestanya}.html", marca=marca_form, **ctx), 409
    except bd.ErrorValidacio as e:
        ctx = context_fitxa(codi, nou, pestanya)
        ctx["errors"] = e.errors
        return render_template(f"fitxa_{pestanya}.html", marca=marca_form, **ctx), 400
    flash(f"Desat ({len(canvis)} canvi{'s' if len(canvis) != 1 else ''}).")
    return redirect(url_for("fitxa", codi=codi, pestanya=pestanya))


@app.route("/expedient/<codi>/carregar-cataleg", methods=["POST"])
def carregar_cataleg(codi):
    """Afegeix a l'expedient els punts del catàleg que encara no hi són (sense revisar)."""
    if not bd.existeix(CFG, codi):
        abort(404)
    if not CFG.fitxer_cataleg.exists():
        flash("No hi ha catàleg a dades: fes primer la importació.")
        return redirect(url_for("fitxa", codi=codi, pestanya="normativa"))
    exp, _ = bd.llegir(CFG, codi)
    cataleg = bd.llegir_json(CFG.fitxer_cataleg)
    tenim = {p.get("codi") for p in exp["normativa"]["punts"]}
    nous = [p for p in importar.punts_del_cataleg(cataleg) if p["codi"] not in tenim]
    blocs = {b["clau"] for b in exp["normativa"]["blocs"]}
    for b in cataleg.get("blocs", []):
        if b["num"] not in blocs:
            exp["normativa"]["blocs"].append({"clau": b["num"], "apartat": "", "titol": f"{b['num']} · {b['titol']}"})
    exp["normativa"]["punts"] += nous
    try:
        bd.desar(CFG, exp, request.form.get("marca", ""),
                 f"Normativa: {len(nous)} punts del catàleg v{cataleg.get('versio')}", validar_punts=False)
        flash(f"Afegits {len(nous)} punts del catàleg v{cataleg.get('versio')}.")
    except bd.Conflicte as e:
        flash(str(e))
    return redirect(url_for("fitxa", codi=codi, pestanya="normativa"))


# ---------------------------------------------------------------- regenerar documents
def _avisos_regenerar(exp: dict, carp) -> list[str]:
    avisos = []
    gen = carp / R.TREBALL / "Generadors" if carp else None
    if gen and (gen / "dades.py").exists() and "variables_generadors" not in (gen / "dades.py").read_text(encoding="utf-8"):
        avisos.append("Els generadors d'aquest expedient encara no llegeixen la fitxa del gestor: els canvis fets "
                      "aquí no sortiran als documents.")
    if not exp.get("codi_fitxers"):
        avisos.append("La fitxa no té el prefix dels fitxers (pestanya Resum).")
    return avisos


@app.route("/expedient/<codi>/regenerar", methods=["GET", "POST"])
def regenerar_documents(codi):
    if not bd.existeix(CFG, codi):
        abort(404)
    exp, _ = bd.llegir(CFG, codi)
    carp = _carpeta(codi, exp)
    ctx = {"codi": codi, "exp": exp, "pestanya": "", "PESTANYES": PESTANYES, "carpeta": carp, "errors": [],
           "conflicte": False, "avisos": _avisos_regenerar(exp, carp), "resultats": None, "id": "", "fet": None}
    if carp is None or not (carp / R.TREBALL / "Generadors" / "dades.py").exists():
        ctx["errors"] = ["Aquest expedient no té generadors (03 - Treball intern\\Generadors)."]
        return render_template("regenerar.html", **ctx)
    if request.method == "GET":
        return render_template("regenerar.html", **ctx)
    accio = request.form.get("accio")
    if accio == "generar":
        nomes = set(request.form.getlist("nomes")) or None
        sortida, res, log = R.generar(CFG, exp, carp, nomes=nomes)
        ctx.update(resultats=res, id=sortida.name, log=log)
        return render_template("regenerar.html", **ctx)
    if accio == "confirmar":
        sortida = R.carpeta_temporal(request.form.get("id", ""))
        if sortida is None:
            ctx["errors"] = ["No es troba la generació: torna a generar."]
            return render_template("regenerar.html", **ctx), 400
        pla, res = R.llegir_pla(sortida)
        if pla["codi"] != codi:
            abort(400)
        try:
            fet = R.aplicar(carp, res)
        except R.ErrorAplicar as e:
            ctx["errors"] = [str(e)]
            return render_template("regenerar.html", **ctx), 409
        ctx["fet"] = fet
        canviats = {x.tipus for x in res if x.estat in ("canviat", "nou")}
        ctx["refer_annexos"] = exp.get("tramit") == "B" and bool(canviats & {"REMAB", "REPRESENTACIO"})
        ctx["conjunt"] = bool(canviats & {"PLANOLS", "ANNEXOS"}) and any(
            f.name.endswith("_CERTIFICAT_PLANOLS_ANNEXOS.pdf") or "_CERTIFICAT_PLANOLS_ANNEXOS_v" in f.name
            for f in carp.iterdir())
        return render_template("regenerar.html", **ctx)
    abort(400)


@app.route("/obrir/<codi>")
def obrir_fitxer(codi):
    """Obre un fitxer de la carpeta de l'expedient amb l'aplicació de Windows."""
    carp = _carpeta(codi)
    rel = request.args.get("f", "")
    if carp is None or not rel:
        abort(404)
    f = (carp / rel).resolve()
    if carp.resolve() not in f.parents or not f.exists():
        abort(404)
    os.startfile(f)  # noqa: S606
    return redirect(request.referrer or url_for("fitxa", codi=codi, pestanya="fitxers"))


@app.route("/obrir-carpeta/<codi>")
def obrir_carpeta(codi):
    carpetes, _ = C.carpetes_expedients(CFG)
    if codi not in carpetes:
        abort(404)
    sub = request.args.get("sub", "")
    desti = carpetes[codi] / sub if sub else carpetes[codi]
    if carpetes[codi].resolve() not in (desti.resolve(), *desti.resolve().parents) or not desti.is_dir():
        abort(404)
    os.startfile(desti)  # noqa: S606 - obre l'Explorador de Windows
    return redirect(request.referrer or url_for("tauler"))


if __name__ == "__main__":
    print(f"Gestor de llicències · http://localhost:{CFG.port}  (tanca aquesta finestra per aturar-lo)")
    app.run(host="127.0.0.1", port=CFG.port, debug=False)

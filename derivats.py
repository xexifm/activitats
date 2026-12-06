# -*- coding: utf-8 -*-
"""Valors que es deriven de les dades de l'expedient i que, per tant, no es desen al JSON.

Cada informació té un sol lloc: per exemple, el domicili complet del titular es construeix amb el
carrer, el codi postal i el municipi. La importació fa servir aquestes funcions per treure del
JSON el que és redundant, i els generadors (dades.py) les faran servir per reconstruir les
estructures que necessiten. Aquest fitxer no depèn de res més del gestor.
"""
from __future__ import annotations


def titular_domicili_complet(t: dict) -> str:
    """«C/ del Mestre Nicolau, 23, 6è C, 08021 Barcelona»."""
    cp_mun = " ".join(x for x in (t.get("cp", ""), t.get("municipi", "")) if x)
    return ", ".join(x for x in (t.get("domicili", ""), cp_mun) if x)


def titular_representant_text(t: dict) -> str:
    """«Nicole Bangueses López · DNI 49323298M»."""
    if not t.get("representant"):
        return ""
    return t["representant"] + (f" · DNI {t['representant_dni']}" if t.get("representant_dni") else "")


def establiment_adreca_completa(e: dict) -> str:
    """«Av. Diagonal 557, ..., 08029 Barcelona»."""
    return ", ".join(x for x in (e.get("adreca", ""), e.get("cp_municipi", "")) if x)


def remab_derivats(exp: dict) -> dict:
    """Camps del dict REMAB que surten del titular i de l'establiment."""
    t, e = exp["titular"], exp["establiment"]
    return {
        "titular_nom": t.get("nom", ""), "titular_nif": t.get("nif", ""),
        "titular_domicili": t.get("domicili", ""), "titular_municipi": t.get("municipi", ""),
        "titular_cp": t.get("cp", ""), "titular_telefon": (t.get("telefon", "") or "").replace(" ", ""),
        "titular_correu": t.get("correu", ""), "denominacio": e.get("nom_comercial", ""),
        "horari": e.get("horari", ""),
    }


def representacio_derivats(exp: dict) -> dict:
    """Camps del dict REPRESENTACIO que surten del titular."""
    t = exp["titular"]
    return {
        "titular_nom": t.get("nom", ""), "titular_nif": t.get("nif", ""),
        "titular_domicili": ", ".join(x for x in (t.get("domicili", ""), t.get("municipi", "")) if x),
        "titular_cp": t.get("cp", ""),
        "representant_nom": t.get("representant", ""), "representant_dni": t.get("representant_dni", ""),
    }


def treure_derivats(d: dict, derivats: dict) -> dict:
    """Treu de `d` les claus que tenen exactament el valor derivat (es reconstruiran)."""
    return {k: v for k, v in d.items() if not (k in derivats and derivats[k] == v)}


def amb_derivats(d: dict, derivats: dict) -> dict:
    """Reconstrueix el dict complet: els derivats més el que s'ha desat (que mana si hi és)."""
    out = dict(derivats)
    out.update(d)
    return out


def omplir(plantilla: str, espai: dict) -> str:
    """Omple una plantilla de text de normativa: cada {expressió} s'avalua amb `espai` (variables de
    dades.py i normativa.py). «{{» i «}}» són claus literals. Només per als generadors."""
    out, i, n = [], 0, len(plantilla)
    while i < n:
        c = plantilla[i]
        if c == "{" and plantilla.startswith("{{", i):
            out.append("{"); i += 2; continue
        if c == "}" and plantilla.startswith("}}", i):
            out.append("}"); i += 2; continue
        if c != "{":
            out.append(c); i += 1; continue
        # busca la clau que tanca, tenint en compte parèntesis, claus i cometes
        j, prof, cometa = i + 1, 0, None
        while j < n:
            ch = plantilla[j]
            if cometa:
                if ch == cometa:
                    cometa = None
            elif ch in "'\"":
                cometa = ch
            elif ch in "([{":
                prof += 1
            elif ch in ")]":
                prof -= 1
            elif ch == "}":
                if prof == 0:
                    break
                prof -= 1
            j += 1
        expr = plantilla[i + 1:j]
        out.append(str(eval(expr, espai)))  # noqa: S307 - plantilles pròpies de l'expedient
        i = j + 1
    return "".join(out)


# ---------------------------------------------------------------- per als generadors (dades.py i normativa.py)
# Els generadors llegeixen l'expedient del JSON i en reconstrueixen les estructures de sempre amb
# aquestes funcions. Les etiquetes de TITULAR i ESTABLIMENT són les del full Fitxa del DADES.xlsx.

PENDENT = "PENDENT"


def _altre(seccio: dict, etiqueta: str, defecte):
    """El valor desat a «altres» amb aquesta etiqueta (si n'hi ha) mana sobre el derivat."""
    for a in seccio.get("altres", []):
        if a.get("etiqueta") == etiqueta and a.get("origen") in ("TITULAR", "ESTABLIMENT"):
            return a["valor"]
    return defecte


def _o(v):
    return v if v not in (None, "") else PENDENT


def _si_no(b) -> str:
    return "Sí" if b else "No"


def _titular_files(exp: dict) -> list:
    t = exp["titular"]
    files = [("Nom o raó social", _o(t.get("nom"))), ("NIF / NIE", _o(t.get("nif"))),
             ("Domicili a efectes de notificació", _altre(t, "Domicili a efectes de notificació",
                                                          _o(titular_domicili_complet(t)))),
             ("Telèfon", _o(t.get("telefon"))), ("Correu electrònic", _o(t.get("correu")))]
    if t.get("tipus") == "juridica" or t.get("representant"):
        files.append(("Representant legal", _altre(t, "Representant legal", _o(titular_representant_text(t)))))
    files += [("Certificat digital o representació", _o(t.get("certificat_o_representacio"))),
              ("Títol d'ocupació", _o(t.get("titol_ocupacio")))]
    usades = {f[0] for f in files}
    files += [(a["etiqueta"], a["valor"]) for a in t.get("altres", []) if a["etiqueta"] not in usades]
    return files


def _establiment_files(exp: dict, despatx: dict) -> list:
    e = exp["establiment"]
    projectista = ", ".join(x for x in (despatx.get("projectista", ""), despatx.get("titulacio", "")) if x)
    if despatx.get("despatx"):
        projectista += f" · {despatx['despatx']}"
    files = [
        ("Nom comercial", e.get("nom_comercial")), ("Activitat", e.get("activitat_descripcio") or e.get("activitat")),
        ("Adreça", establiment_adreca_completa(e)), ("Districte", e.get("districte")),
        ("Planta i número de local", e.get("planta_local")), ("Referència cadastral", e.get("ref_cadastral")),
        ("Situació", e.get("situacio")), ("CNAE", e.get("cnae")),
        ("Epígraf municipal (OMAIIA)", e.get("epigraf_omaiia")), ("Tràmit", e.get("tramit_text")),
        ("Especialitat OECCAB", e.get("especialitat_oeccab")),
        ("Obrador / cocció / degustació", " / ".join(_si_no(e.get(k)) for k in ("obrador", "coccio", "degustacio"))),
        ("Treballadors per torn", e.get("treballadors_text") or e.get("treballadors_torn")),
        ("Horari", e.get("horari")), ("Consulta prèvia", e.get("consulta_previa")),
        ("Projecte d'interiorisme", e.get("interiorisme")), ("Projectista", projectista),
    ]
    files = [(et, _o(_altre(e, et, v))) for et, v in files]
    usades = {f[0] for f in files}
    files += [(a["etiqueta"], a["valor"]) for a in e.get("altres", [])
              if a.get("origen") == "ESTABLIMENT" and a["etiqueta"] not in usades]
    return files


def _projecte(exp: dict, despatx: dict) -> dict:
    e, t = exp["establiment"], exp["titular"]
    p = {"activitat": e.get("activitat", ""), "activitat_curta": e.get("activitat_caixeti", ""),
         "nom_comercial": e.get("nom_comercial", ""), "adreca": e.get("adreca", ""),
         "adreca_curta": e.get("adreca_curta", ""), "ref_cadastral": e.get("ref_cadastral", ""),
         "local": e.get("local", ""), "cp_municipi": e.get("cp_municipi", ""), "districte": e.get("districte", ""),
         "titular": t.get("nom", ""), "titular_nif": t.get("nif", ""), "titular_domicili": t.get("domicili", ""),
         "titular_cp": t.get("cp", ""), "titular_municipi": t.get("municipi", ""),
         "titular_telefon": t.get("telefon", ""), "titular_correu": t.get("correu", ""),
         "representant": t.get("representant", ""), "representant_dni": t.get("representant_dni", ""),
         "titular_caixeti": t.get("nom_caixeti", "") or t.get("nom", "")}
    p.update(despatx)
    p["interiorisme"] = e.get("interiorisme", "")
    for a in e.get("altres", []) + t.get("altres", []):
        if a.get("origen") == "PROJECTE":
            p.setdefault(a["etiqueta"], a["valor"])
    return p


def _annexos(exp: dict) -> list:
    grups = []
    for d in exp["documents_rebre"]:
        if not grups or (grups[-1][0], grups[-1][1]) != (d.get("annex", ""), d.get("annex_titol", "")):
            grups.append((d.get("annex", ""), d.get("annex_titol", ""), []))
        grups[-1][2].append((d.get("document", ""), d.get("aporta", ""), _si_no(d.get("aplica")), d.get("estat", ""),
                             d.get("obs", ""), list(d.get("fitxers", []))))
    return grups


def variables_generadors(exp: dict, despatx: dict) -> dict:
    """Variables de dades.py que surten de l'expedient (JSON) i de despatx.json. Els valors
    {"expr": ...} es deixen tal qual: dades.py els resol amb resoldre_expr() quan ja té la geometria."""
    ins, e = exp["instal_lacions"], exp["establiment"]
    v = {
        "EXP": exp["codi"], "CODI": exp.get("codi_fitxers", ""), "DATA_DOC": exp.get("data_doc", ""),
        "TRAMIT": exp.get("tramit", ""), "PENDENT": PENDENT,
        "PROJECTE": _projecte(exp, despatx), "TITULAR": _titular_files(exp),
        "ESTABLIMENT": _establiment_files(exp, despatx), "ANNEXOS": _annexos(exp),
        "SIGNAR": [(d.get("document", ""), d.get("model", ""), d.get("prepara", ""), d.get("estat", ""), d.get("obs", ""))
                   for d in exp["documents_signar"]],
        "PLANOLS": [(p.get("codi", ""), p.get("tipus", ""), p.get("aplica", ""), p.get("full", ""), p.get("motiu", ""))
                    for p in exp["planols"]],
        "MAQUINARIA": [(m.get("n"), m.get("equip", ""), m.get("mides", ""), m.get("unitats"), m.get("kw"),
                        m.get("situacio", ""), bool(m.get("estimat"))) for m in exp["maquinaria"]],
        "MAQ_CURT": {m.get("n"): m.get("nom_curt", "") for m in exp["maquinaria"] if m.get("nom_curt")},
        "ENLLUMENAT": [(l.get("tipus", ""), l.get("unitats"), l.get("kw")) for l in exp["enllumenat"]],
        "PENDENTS": [(p.get("tema", ""), p.get("text", ""), p.get("gravetat", "")) for p in exp["pendents"]
                     if not p.get("resolt")],
        "TREBALLADORS_TORN": e.get("treballadors_torn"),
        "COEF_SIMULTANEITAT": ins.get("coef_simultaneitat"), "POT_CONTRACTADA": ins.get("potencia_contractada_kw"),
        "IGA_A": ins.get("iga_a"), "ICP": ins.get("icp", ""), "RISC_RUIXADORS": ins.get("risc_ruixadors", ""),
        "CAFETERA_SENSE_AIGUA": ins.get("cafetera_sense_aigua"),
        "RESIDUS": dict(exp.get("residus") or {}),
        "REMAB": amb_derivats(exp.get("remab") or {}, remab_derivats(exp)),
        "REPRESENTACIO": amb_derivats(exp.get("representacio") or {}, representacio_derivats(exp)),
    }
    if isinstance(v["REMAB"].get("altres"), list):
        v["REMAB"]["altres"] = tuple(v["REMAB"]["altres"])
    v.update(exp.get("versions") or {})
    return v


def resoldre_expr(valor, espai: dict):
    """Substitueix els {"expr": "..."} (també dins de dicts i llistes) pel seu valor a `espai`."""
    if isinstance(valor, dict):
        if set(valor) == {"expr"}:
            return eval(valor["expr"], espai)  # noqa: S307 - expressions pròpies de l'expedient
        return {k: resoldre_expr(x, espai) for k, x in valor.items()}
    if isinstance(valor, list):
        return [resoldre_expr(x, espai) for x in valor]
    return valor


def normativa_generadors(exp: dict, espai: dict) -> tuple[list, dict, list]:
    """(APLICACIO, N, ORDRE) de normativa.py a partir del JSON: omple les plantilles i avalua els
    estats calculats amb l'espai de noms de normativa.py (que inclou els de dades.py)."""
    norm = exp["normativa"]
    aplicacio = [tuple(omplir(str(n.get(k, "")), espai) for k in ("norma", "ambit", "aplica", "motiu", "apartat"))
                 for n in norm["normes"]]
    n = {}
    for b in norm["blocs"]:
        files = []
        for p in norm["punts"]:
            if p.get("bloc") != b["clau"]:
                continue
            estat = eval(p["estat_expr"], espai) if p.get("estat_expr") else p.get("estat", "")  # noqa: S307
            files.append((omplir(p.get("referencia", ""), espai), omplir(p.get("exigencia", ""), espai), estat,
                          omplir(p.get("justificacio", ""), espai), omplir(p.get("in_situ", ""), espai)))
        n[b["clau"]] = (b.get("apartat", ""), b.get("titol", ""), files)
    ordre = list(norm.get("ordre") or [b["clau"] for b in norm["blocs"]])
    return aplicacio, n, ordre

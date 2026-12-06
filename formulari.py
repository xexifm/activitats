# -*- coding: utf-8 -*-
"""Formularis de la fitxa: definició dels camps de cada pestanya i aplicació del que s'envia.

Convenció dels noms dels camps del formulari HTML:
- «c:titular.nom»                      camp simple (ruta amb punts; els números són posicions de llista)
- «c:pendents.3.resolt»                camp d'una fila d'una llista
- «c:pendents.+.text»                  fila nova (s'afegeix si té algun camp omplert)
- «t:<ruta>» = str | num | int | pct | bool | llista  tipus del camp (un bool absent vol dir «no marcat»)
"""
from __future__ import annotations

import copy
import re

import model

# (camp, etiqueta, tipus, opcions)
CAMPS_TITULAR = [
    ("tipus", "Tipus", "str", [("fisica", "Persona física"), ("juridica", "Persona jurídica")]),
    ("nom", "Nom o raó social", "str", None), ("nif", "NIF / NIE", "str", None),
    ("domicili", "Domicili (carrer i número)", "str", None), ("cp", "Codi postal", "str", None),
    ("municipi", "Municipi", "str", None), ("telefon", "Telèfon", "str", None),
    ("correu", "Correu electrònic", "str", None), ("representant", "Representant", "str", None),
    ("representant_dni", "DNI del representant", "str", None),
    ("nom_caixeti", "Nom al caixetí dels plànols", "str", None),
    ("certificat_o_representacio", "Certificat digital o representació", "str", None),
    ("titol_ocupacio", "Títol d'ocupació del local", "str", None),
]
CAMPS_ESTABLIMENT = [
    ("nom_comercial", "Nom comercial", "str", None), ("activitat", "Activitat", "str", None),
    ("activitat_descripcio", "Descripció de l'activitat", "str", None),
    ("activitat_caixeti", "Activitat al certificat i al caixetí (curta)", "str", None),
    ("adreca", "Adreça", "str", None), ("adreca_curta", "Adreça curta", "str", None),
    ("cp_municipi", "CP i municipi", "str", None), ("local", "Local", "str", None),
    ("planta_local", "Planta i número de local", "str", None), ("districte", "Districte", "str", None),
    ("ref_cadastral", "Referència cadastral", "str", None), ("situacio", "Situació", "str", None),
    ("cnae", "CNAE", "str", None), ("epigraf_omaiia", "Epígraf municipal (OMAIIA)", "str", None),
    ("especialitat_oeccab", "Especialitat OECCAB", "str", None), ("tramit_text", "Tràmit (text)", "str", None),
    ("centre_comercial", "Dins d'un centre comercial", "bool", None), ("obrador", "Obrador", "bool", None),
    ("coccio", "Cocció", "bool", None), ("degustacio", "Degustació", "bool", None),
    ("treballadors_torn", "Treballadors per torn", "num", None),
    ("treballadors_text", "Treballadors (text)", "str", None), ("horari", "Horari", "str", None),
    ("consulta_previa", "Consulta prèvia", "str", None), ("interiorisme", "Projecte d'interiorisme", "str", None),
]
CAMPS_SUPERFICIES = [
    ("util", "Superfície útil (m²)", "num", None), ("construida", "Superfície construïda (m²)", "num", None),
    ("neta_venda", "Superfície neta de venda (m²)", "num", None), ("ocupacio", "Ocupació (persones)", "num", None),
]
CAMPS_INSTAL = [
    ("potencia_contractada_kw", "Potència contractada (kW)", "num", None),
    ("potencia_instal_lada_kw", "Potència instal·lada (kW)", "num", None),
    ("potencia_simultania_kw", "Potència simultània (kW)", "num", None),
    ("coef_simultaneitat", "Coeficient de simultaneïtat", "num", None), ("iga_a", "IGA (A)", "num", None),
    ("icp", "ICP", "str", None), ("risc_ruixadors", "Classe de risc (ruixadors)", "str", None),
    ("pci", "PCI (resum)", "str", None),
]
CAMPS_AGENTS = [("interiorista", "Interiorista", "str", None), ("mantenidora_pci", "Mantenidora PCI", "str", None)]
CAMPS_RESUM = [
    ("codi_fitxers", "Prefix dels fitxers", "str", None), ("data_doc", "Data dels documents", "str", None),
]
CAMPS_DATES = [("encarrec", "Encàrrec", "str", None), ("lliurament", "Lliurament", "str", None),
               ("registre", "Registre a l'Ajuntament", "str", None)]

# columnes de les llistes editables: (camp, etiqueta, tipus, opcions)
COLS_PENDENTS = [("gravetat", "Gravetat", "str", model.GRAVETATS), ("tema", "Tema", "str", None),
                 ("text", "Pendent", "str", None), ("data", "Data", "str", None), ("resolt", "Resolt", "bool", None)]
COLS_SIGNAR = [("document", "Document", "str", None), ("model", "Model", "str", None),
               ("prepara", "Qui el prepara", "str", None), ("estat", "Estat", "str", model.ESTATS_SIGNAR),
               ("fitxer", "Fitxer", "str", None), ("obs", "Observacions", "str", None)]
COLS_REBRE = [("annex", "Annex", "str", None), ("document", "Document", "str", None),
              ("aporta", "Qui l'aporta", "str", None), ("aplica", "Aplica", "bool", None),
              ("estat", "Estat", "str", model.ESTATS_REBRE), ("fitxers", "Fitxers (separats per ;)", "llista", None),
              ("obs", "Observacions", "str", None)]

CAMPS_HONORARIS = [("concepte", "Concepte", "str", None), ("any", "Any", "int", None),
                   ("base", "Base cobrada (€)", "num", None), ("irpf_pct", "IRPF (%)", "pct", None),
                   ("pct_sergi", "Repartiment: % Sergi", "pct", None)]
COLS_COBRAMENTS = [("data", "Data", "str", None), ("qui", "Qui ha cobrat", "str", model.QUI_COBRA),
                   ("import", "Import (€)", "num", None), ("concepte", "Concepte", "str", None)]

FILES_NOVES = {"pendents": {"gravetat": "Comprovació", "tema": "", "text": "", "data": "", "resolt": False},
               "documents_signar": {"document": "", "model": "", "prepara": "", "estat": "Per preparar",
                                    "fitxer": "", "obs": ""},
               "documents_rebre": {"annex": "", "annex_titol": "", "document": "", "aporta": "", "aplica": True,
                                   "estat": "Pendent", "fitxers": [], "obs": ""},
               "honoraris.cobraments": {"data": "", "qui": "Sergi", "import": None, "concepte": ""}}


class ErrorFormulari(Exception):
    pass


def _num(text: str):
    t = (text or "").strip().replace(" ", "")
    if not t:
        return None
    if "," in t:  # format català: 1.234,56
        t = t.replace(".", "").replace(",", ".")
    try:
        v = float(t)
    except ValueError as e:
        raise ErrorFormulari(f"«{text}» no és un número") from e
    return int(v) if v.is_integer() and "." not in t else v


def convertir(text, tipus: str):
    if tipus == "bool":
        return bool(text)
    if tipus == "num":
        return _num(text)
    if tipus == "int":
        v = _num(text)
        return int(v) if v is not None else None
    if tipus == "pct":  # «20» o «20 %» -> 0.2
        v = _num((text or "").replace("%", ""))
        return round(v / 100, 6) if v is not None else None
    if tipus == "llista":
        return [x.strip() for x in (text or "").split(";") if x.strip()]
    return (text or "").strip()


def _parts(ruta: str) -> list:
    return [int(p) if p.isdigit() else p for p in ruta.split(".")]


def _posa(obj, parts: list, valor) -> None:
    for p in parts[:-1]:
        obj = obj[p]
    obj[parts[-1]] = valor


def _llegeix(obj, parts: list):
    for p in parts:
        obj = obj[p]
    return obj


def aplicar(exp: dict, form) -> tuple[dict, list[str]]:
    """Retorna (expedient nou, rutes canviades). `form` és un MultiDict o un dict.
    Només es toquen els camps que porten «t:» al formulari."""
    nou = copy.deepcopy(exp)
    canvis, errors, files_noves = [], [], {}
    for clau in list(form.keys()):
        if not clau.startswith("t:"):
            continue
        ruta, tipus = clau[2:], form.get(clau)
        try:
            valor = convertir(form.get("c:" + ruta, ""), tipus)
        except ErrorFormulari as e:
            errors.append(f"{ruta}: {e}")
            continue
        parts = _parts(ruta)
        if "+" in parts:  # fila nova d'una llista
            i = parts.index("+")
            llista = ".".join(str(p) for p in parts[:i])
            files_noves.setdefault(llista, {})[parts[i + 1]] = valor
            continue
        try:
            abans = _llegeix(nou, parts)
        except (KeyError, IndexError, TypeError):
            abans = None
        if abans != valor and not (abans in (None, "") and valor in (None, "")):
            _posa(nou, parts, valor)
            canvis.append(ruta)
    if errors:
        raise ErrorFormulari("; ".join(errors))
    for llista, fila in files_noves.items():
        if any(v not in ("", None, False, []) for k, v in fila.items() if k not in ("gravetat", "estat", "aplica", "qui")):
            base = copy.deepcopy(FILES_NOVES.get(llista, {}))
            base.update(fila)
            _llegeix(nou, _parts(llista)).append(base)
            canvis.append(f"{llista}.+")
    # normativa: un punt amb estat calculat que en Sergi canvia a mà deixa de ser calculat
    for p_nou, p_abans in zip(nou["normativa"]["punts"], exp["normativa"]["punts"]):
        if p_nou.get("estat_expr") and p_nou.get("estat") != p_abans.get("estat"):
            p_nou.pop("estat_expr")
    return nou, canvis


def descriure_canvis(canvis: list[str], pestanya: str) -> str:
    if not canvis:
        return f"{pestanya}: cap canvi"
    noms = []
    for c in canvis:
        c = re.sub(r"\.(\d+)\.", lambda m: f"[{int(m[1]) + 1}].", c)
        noms.append(c.replace(".+", " (fila nova)"))
    mostra = ", ".join(noms[:6]) + (f" i {len(noms) - 6} més" if len(noms) > 6 else "")
    return f"{pestanya}: {mostra}"

# -*- coding: utf-8 -*-
"""Model de dades d'un expedient (dades\\expedients\\AANN.json): valors per defecte, llistes
d'estats, càlculs (honoraris, comptadors) i regles de validació.

Convencions del JSON:
- {"expr": "SNV"}: valor que no és una dada sinó una expressió que calculen els generadors
  (normalment a partir de la geometria de dades.py).
- Textos de normativa amb {expressió}: plantilla que omplen els generadors. «{{» i «}}» són claus literals.
"""
from __future__ import annotations

import copy
import re

ESQUEMA = 1

ESTATS = ["Encàrrec", "Presa de dades", "Redacció", "Pendent de signatures", "Presentat",
          "Requeriment/esmena", "Concedit", "Tancat"]
ESTATS_PUNT = {"C": "Compleix", "NC": "No compleix", "P": "Pendent", "AC": "A comprovar",
               "NA": "No aplica", "INFO": "Dada", "": "Sense revisar"}
ESTATS_SIGNAR = ["Per preparar", "Preparat", "Enviat", "Signat"]
ESTATS_REBRE = ["Pendent", "Preparat", "Rebut", "-"]
GRAVETATS = ["Bloquejant", "Imprescindible", "Actuació", "Comprovació"]
APLICA_NORMA = ["Sí", "Parcial", "No"]
QUI_COBRA = ["Sergi", "Andrea"]

SUBCARPETES = ["01 - Antecedents", "02 - Documentació client", "03 - Treball intern",
               "04 - Fotos", "05 - Antic", "06 - Lliurament"]

_BUIT = {
    "esquema": ESQUEMA,
    "codi": "",
    "codi_fitxers": "",
    "carpeta": "",
    "estat": "Encàrrec",
    "tramit": "",
    "data_doc": "",
    "versions": {},
    "dates": {"encarrec": "", "visites": [], "lliurament": "", "registre": ""},
    "establiment": {
        "nom_comercial": "", "activitat": "", "activitat_descripcio": "", "activitat_caixeti": "",
        "adreca": "", "adreca_curta": "", "cp_municipi": "", "local": "", "planta_local": "",
        "districte": "", "ref_cadastral": "", "situacio": "", "cnae": "", "epigraf_omaiia": "",
        "especialitat_oeccab": "", "tramit_text": "", "centre_comercial": False, "obrador": False,
        "coccio": False, "degustacio": False, "treballadors_torn": None, "treballadors_text": "",
        "horari": "", "consulta_previa": "", "interiorisme": "", "altres": [],
    },
    "superficies": {"util": None, "construida": None, "neta_venda": None, "ocupacio": None,
                    "origen": "", "data": ""},
    "instal_lacions": {"potencia_contractada_kw": None, "potencia_instal_lada_kw": None,
                       "potencia_simultania_kw": None, "coef_simultaneitat": None, "iga_a": None,
                       "icp": "", "risc_ruixadors": "", "cafetera_sense_aigua": None, "pci": ""},
    "maquinaria": [],
    "enllumenat": [],
    "residus": {},
    "planols": [],
    "titular": {"tipus": "", "nom": "", "nif": "", "domicili": "", "cp": "", "municipi": "",
                "telefon": "", "correu": "", "representant": "", "representant_dni": "",
                "nom_caixeti": "", "certificat_o_representacio": "", "titol_ocupacio": "",
                "altres": []},
    "agents": {"interiorista": "", "mantenidora_pci": "", "altres": []},
    "documents_signar": [],
    "documents_rebre": [],
    "remab": {},
    "representacio": {},
    "normativa": {"normes": [], "blocs": [], "ordre": [], "punts": []},
    "pendents": [],
    "honoraris": {"base": None, "irpf_pct": 0.0, "pct_sergi": 0.9, "any": None, "concepte": "",
                  "cobraments": []},
    "calculats": {},
    "notes": "",
    "historial": [],
}


def expedient_buit(codi: str = "", carpeta: str = "") -> dict:
    exp = copy.deepcopy(_BUIT)
    exp["codi"], exp["carpeta"] = codi, carpeta
    return exp


def completar(exp: dict) -> dict:
    """Afegeix les claus que falten (expedients desats amb una versió anterior del programa)."""
    def fusiona(base, dades):
        for k, v in base.items():
            if k not in dades:
                dades[k] = copy.deepcopy(v)
            elif isinstance(v, dict) and isinstance(dades[k], dict) and v:
                fusiona(v, dades[k])
    fusiona(_BUIT, exp)
    return exp


# ---------------------------------------------------------------- normativa

_UNITATS = r"(m²|m2|m³|m3|m/s|mm|cm|m|%|lux|kW|W|kg|persones|p|h|min|MJ|dB|anys?)"
_RE_QUANT = re.compile(r"\d+(?:[.,]\d+)?\s*" + _UNITATS + r"(?![\w])")


def es_quantitatiu(exigencia: str) -> bool:
    """Una exigència és quantitativa si fixa un valor amb unitats (2,50 m, 20 m², 500 lux, 15 m...)."""
    return bool(_RE_QUANT.search(exigencia or ""))


def punt_buit(**camps) -> dict:
    p = {"id": "", "bloc": "", "codi": "", "referencia": "", "exigencia": "", "estat": "",
         "justificacio": "", "in_situ": "", "valor_projecte": "", "font": "",
         "comprovat_in_situ": False, "on_es_justifica": "", "quantitatiu": False}
    p.update(camps)
    return p


def comptadors_normativa(exp: dict) -> dict:
    compte = {k: 0 for k in ESTATS_PUNT}
    for p in exp["normativa"]["punts"]:
        compte[p.get("estat", "")] = compte.get(p.get("estat", ""), 0) + 1
    return compte


def validar(exp: dict, anterior: dict | None = None, punts: bool = True) -> list[str]:
    """Errors que impedeixen desar. Regla de la casa: cap «C» en un punt quantitatiu sense valor del
    projecte i font. Només s'aplica als punts que passen a C o que canvien de valor o font (els punts
    importats ja justificats al text no bloquegen el desament)."""
    errors = []
    abans = {p["id"]: p for p in (anterior or {}).get("normativa", {}).get("punts", [])}
    for p in exp["normativa"]["punts"] if punts else []:
        a = abans.get(p["id"])
        if p.get("estat") == "C" and p.get("quantitatiu"):
            canviat = (a is None or a.get("estat") != "C"
                       or a.get("valor_projecte") != p.get("valor_projecte") or a.get("font") != p.get("font"))
            if canviat and not (str(p.get("valor_projecte", "")).strip() and str(p.get("font", "")).strip()):
                errors.append(f"Punt {p.get('codi') or p['id']}: no es pot marcar «Compleix» en un punt "
                              "quantitatiu sense el valor del projecte i la font.")
        if p.get("estat") == "NA" and not str(p.get("justificacio", "")).strip():
            errors.append(f"Punt {p.get('codi') or p['id']}: cal el motiu pel qual no aplica.")
    if exp.get("estat") not in ESTATS:
        errors.append(f"Estat desconegut: {exp.get('estat')!r}.")
    return errors


# ---------------------------------------------------------------- honoraris

def _n(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def calcul_honoraris(h: dict) -> dict:
    """Els mateixos càlculs que l'xlsx d'honoraris: IRPF, net, el que pertoca a cadascú i el saldo."""
    base = _n(h.get("base"))
    irpf = round(base * _n(h.get("irpf_pct")), 2)
    net = round(base - irpf, 2)
    pct_s = _n(h.get("pct_sergi") if h.get("pct_sergi") is not None else 0.9)
    pertoca = {"Sergi": round(net * pct_s, 2), "Andrea": round(net * (1 - pct_s), 2)}
    cobrat = {q: round(sum(_n(c.get("import")) for c in h.get("cobraments", []) if c.get("qui") == q), 2)
              for q in QUI_COBRA}
    saldo = {q: round(cobrat[q] - pertoca[q], 2) for q in QUI_COBRA}
    return {"base": base, "irpf": irpf, "net": net, "pct_sergi": pct_s, "pct_andrea": round(1 - pct_s, 4),
            "pertoca": pertoca, "cobrat": cobrat, "saldo": saldo,
            "pendent_cobrar": round(net - cobrat["Sergi"] - cobrat["Andrea"], 2)}


def euros(v) -> str:
    """1234.5 -> «1.234,50 €»."""
    if v is None or v == "":
        return ""
    return f"{_n(v):,.2f} €".replace(",", "·").replace(".", ",").replace("·", ".")


def balanc(saldo_sergi: float) -> str:
    """Frase del resum de l'xlsx: qui ha de pagar a qui."""
    if abs(saldo_sergi) < 0.005:
        return "En Sergi i l'Andrea estan en paus."
    if saldo_sergi > 0:
        return f"En Sergi ha de pagar {euros(saldo_sergi)} a l'Andrea."
    return f"L'Andrea ha de pagar {euros(-saldo_sergi)} a en Sergi."

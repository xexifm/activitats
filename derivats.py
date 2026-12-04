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

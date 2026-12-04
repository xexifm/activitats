# -*- coding: utf-8 -*-
"""Lectura de la carpeta LA - Llicències Activitats: expedients, fitxers i subcarpetes.

Aquest mòdul només llegeix. L'única escriptura és crear_expedient(), que fa la carpeta d'un
expedient nou (després de la confirmació d'en Sergi).
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

import model
from bd import es_conflicte_drive, es_ignorat
from config import Config

RE_CARPETA_EXP = re.compile(r"^(\d{4}) - (.+)$")
TIPUS_FITXER = ("MEMORIA", "PLANOLS", "CAD", "DADES", "CERTIFICAT", "ANNEXOS", "REMAB",
                "REPRESENTACIO", "TREBALL_INTERN")
RE_CODI_FITXERS = re.compile(r"^(\d{4}_[^_\s]+)_(" + "|".join(TIPUS_FITXER) + r")(?=[_.])")


def carpetes_expedients(cfg: Config) -> tuple[dict[str, Path], list[str]]:
    """{codi: carpeta} de les carpetes «NNNN - ...» de l'arrel, i avisos (duplicats, conflictes)."""
    trobades, avisos = {}, []
    if not cfg.carpeta_la.exists():
        return trobades, [f"No es troba la carpeta LA: {cfg.carpeta_la}"]
    for p in sorted(cfg.carpeta_la.iterdir()):
        if not p.is_dir():
            continue
        m = RE_CARPETA_EXP.match(p.name)
        if not m:
            continue
        if es_conflicte_drive(p.name):
            avisos.append(f"Carpeta de conflicte de Drive ignorada: «{p.name}»")
            continue
        codi = m[1]
        if codi in trobades:
            avisos.append(f"Hi ha dues carpetes amb el codi {codi}: «{trobades[codi].name}» i «{p.name}»; "
                          "es fa servir la primera")
            continue
        trobades[codi] = p
    return trobades, avisos


def dir_generadors(carpeta: Path) -> Path | None:
    g = carpeta / "03 - Treball intern" / "Generadors"
    return g if (g / "dades.py").exists() else None


def codi_fitxers(carpeta: Path) -> str:
    """«2601_ROCAFORT50», a partir dels documents de l'arrel de l'expedient."""
    for f in sorted(carpeta.iterdir()):
        m = RE_CODI_FITXERS.match(f.name)
        if m and f.is_file():
            return m[1]
    return ""


def visites(carpeta: Path) -> list[str]:
    """Dates de les subcarpetes «AAAA-MM-DD visita» de 04 - Fotos."""
    fotos = carpeta / "04 - Fotos"
    if not fotos.exists():
        return []
    out = []
    for p in sorted(fotos.iterdir()):
        m = re.match(r"^(\d{4}-\d{2}-\d{2}).*visita", p.name, re.IGNORECASE)
        if p.is_dir() and m:
            out.append(m[1])
    return out


def llistar_fitxers(carpeta: Path) -> list[tuple[str, list[Path]]]:
    """[(subcarpeta, [fitxers])]: primer l'arrel, després cada subcarpeta (recursiu)."""
    seccions = [("Arrel", sorted(f for f in carpeta.iterdir() if f.is_file() and not es_ignorat(f.name)))]
    for sub in sorted(p for p in carpeta.iterdir() if p.is_dir()):
        fitxers = sorted(f for f in sub.rglob("*") if f.is_file() and not es_ignorat(f.name))
        seccions.append((sub.name, fitxers))
    return seccions


def troba_fitxer(carpeta: Path, nom: str) -> Path | None:
    """Busca un document a 02 - Documentació client i a l'arrel. Accepta el nom curt
    («REMAB.pdf») si el fitxer real porta el prefix del codi («2638_DIAGONAL557_REMAB.pdf»)."""
    if not nom:
        return None
    llocs = [carpeta / "02 - Documentació client", carpeta]
    for lloc in llocs:
        if not lloc.exists():
            continue
        exacte = lloc / nom
        if exacte.is_file():
            return exacte
        for f in sorted(lloc.iterdir()):
            if f.is_file() and not es_ignorat(f.name) and (f.name.endswith("_" + nom)):
                return f
    return None


# ---------------------------------------------------------------- expedient nou

def pla_expedient_nou(cfg: Config, codi: str, nom_carpeta: str) -> list[str]:
    """Què farà «Nou expedient» (per mostrar-ho abans de confirmar)."""
    carpeta = cfg.carpeta_la / nom_carpeta
    model_gen = cfg.carpeta_la / "01 - GENERAL" / "03 - GENERADORS_MODEL"
    passos = [f"Crear la carpeta «{carpeta}»"]
    passos += [f"Crear la subcarpeta «{s}»" for s in model.SUBCARPETES]
    passos.append("Crear «00_LLEGEIX-ME.txt» amb les dades bàsiques")
    if model_gen.exists():
        passos.append(f"Copiar «{model_gen.name}» a «03 - Treball intern\\Generadors»")
    else:
        passos.append(f"(No es troba «{model_gen}»: no es copiaran els generadors)")
    passos.append(f"Crear la fitxa «dades\\expedients\\{codi}.json»")
    return passos


def crear_expedient(cfg: Config, exp: dict, llegeix_me: str) -> Path:
    """Crea la carpeta de l'expedient. No sobreescriu res: si la carpeta ja existeix, s'atura."""
    carpeta = cfg.carpeta_la / exp["carpeta"]
    if carpeta.exists():
        raise FileExistsError(f"La carpeta «{carpeta.name}» ja existeix.")
    carpeta.mkdir()
    for s in model.SUBCARPETES:
        (carpeta / s).mkdir()
    (carpeta / "00_LLEGEIX-ME.txt").write_text(llegeix_me, encoding="utf-8")
    model_gen = cfg.carpeta_la / "01 - GENERAL" / "03 - GENERADORS_MODEL"
    if model_gen.exists():
        shutil.copytree(model_gen, carpeta / "03 - Treball intern" / "Generadors",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "~$*", "*.tmp"))
    return carpeta

# -*- coding: utf-8 -*-
"""Base de dades del gestor: un fitxer JSON per expedient a dades\\expedients\\.

- Desament atòmic (fitxer temporal + os.replace).
- Abans de cada desament, l'anterior es copia a dades\\historic\\AANN\\AANN_AAAA-MM-DD_HHMM.json
  i s'afegeix una línia a «historial».
- Si el fitxer ha canviat al disc des que s'ha obert (Drive, una altra finestra, Claude), no es
  sobreescriu: es llança Conflicte.
- Mai s'esborra cap fitxer. Les còpies de l'històric de més de 30 dies s'agrupen en un .zip per
  mes; cada fitxer només es treu de la carpeta després de comprovar que és dins del .zip, idèntic.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import model
from config import Config

RE_CODI = re.compile(r"^(\d{4})$")


class Conflicte(Exception):
    """El fitxer ha canviat al disc des que s'ha obert."""


class ErrorValidacio(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


RE_CONFLICTE = re.compile(r" \(\d+\)(\.[^.]+)?$")


def es_conflicte_drive(nom: str) -> bool:
    """Còpia de conflicte de Drive: «2638 (1).json», «AANN - ... (1)»."""
    return RE_CONFLICTE.search(nom) is not None


def es_ignorat(nom: str) -> bool:
    """Temporals, fitxers de bloqueig d'Office, ocults i còpies de conflicte de Drive."""
    return (nom.endswith(".tmp") or nom.startswith("~$") or nom.startswith(".")
            or es_conflicte_drive(nom))


# ---------------------------------------------------------------- lectura

def ruta(cfg: Config, codi: str) -> Path:
    return cfg.dir_expedients / f"{codi}.json"


def marca(fitxer: Path) -> str:
    """Identifica la versió del fitxer al disc: data de modificació i resum del contingut."""
    if not fitxer.exists():
        return ""
    dades = fitxer.read_bytes()
    return f"{fitxer.stat().st_mtime_ns}:{hashlib.sha1(dades).hexdigest()}"


def _mateix_contingut(m1: str, m2: str) -> bool:
    return m1.split(":")[-1] == m2.split(":")[-1]


def llegir_json(fitxer: Path) -> dict:
    return json.loads(fitxer.read_text(encoding="utf-8"))


def llegir(cfg: Config, codi: str) -> tuple[dict, str]:
    """Retorna l'expedient i la seva marca (per detectar conflictes en desar)."""
    f = ruta(cfg, codi)
    m = marca(f)
    return model.completar(llegir_json(f)), m


def existeix(cfg: Config, codi: str) -> bool:
    return ruta(cfg, codi).exists()


def llistar_codis(cfg: Config) -> tuple[list[str], list[str]]:
    """Codis amb fitxa i fitxers de conflicte de Drive trobats (per avisar)."""
    codis, conflictes = [], []
    if not cfg.dir_expedients.exists():
        return codis, conflictes
    for f in sorted(cfg.dir_expedients.iterdir()):
        if es_conflicte_drive(f.name):
            conflictes.append(f.name)
            continue
        if es_ignorat(f.name) or f.suffix != ".json":
            continue
        if RE_CODI.match(f.stem):
            codis.append(f.stem)
    return codis, conflictes


# ---------------------------------------------------------------- escriptura

def escriure_atomic(fitxer: Path, dades: dict) -> None:
    fitxer.parent.mkdir(parents=True, exist_ok=True)
    tmp = fitxer.with_name(fitxer.name + ".tmp")
    text = json.dumps(dades, ensure_ascii=False, indent=2) + "\n"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, fitxer)


def copiar_a_historic(cfg: Config, fitxer: Path, carpeta: str, ara: datetime | None = None) -> Path:
    """Copia el fitxer a dades\\historic\\<carpeta>\\<nom>_AAAA-MM-DD_HHMM.json (sense sobreescriure)."""
    ara = ara or datetime.now()
    desti_dir = cfg.dir_historic / carpeta
    desti_dir.mkdir(parents=True, exist_ok=True)
    base = f"{fitxer.stem}_{ara:%Y-%m-%d_%H%M}"
    desti = desti_dir / f"{base}.json"
    n = 2
    while desti.exists():
        desti = desti_dir / f"{base}_{n}.json"
        n += 1
    shutil.copy2(fitxer, desti)
    return desti


def desar(cfg: Config, exp: dict, marca_oberta: str | None, canvi: str, ara: datetime | None = None,
          validar_punts: bool = True) -> str:
    """Desa l'expedient. marca_oberta: la marca que tenia el fitxer quan s'ha obert ("" si és nou).
    validar_punts=False només per a la importació (els punts ja justificats al text no es bloquegen).
    Retorna la marca nova."""
    ara = ara or datetime.now()
    f = ruta(cfg, exp["codi"])
    anterior = None
    if f.exists():
        actual = marca(f)
        if marca_oberta is None or not _mateix_contingut(actual, marca_oberta):
            raise Conflicte(f"L'expedient {exp['codi']} ha canviat al disc des que l'has obert. "
                            "Recarrega'l abans de desar (els teus canvis no s'han desat).")
        anterior = llegir_json(f)
    errors = model.validar(exp, anterior, punts=validar_punts)
    if errors:
        raise ErrorValidacio(errors)
    if anterior is not None:
        copiar_a_historic(cfg, f, exp["codi"], ara)
    exp.setdefault("historial", []).append({"data": f"{ara:%Y-%m-%d %H:%M}", "canvi": canvi})
    escriure_atomic(f, exp)
    return marca(f)


def crear(cfg: Config, exp: dict, canvi: str = "Fitxa creada", ara: datetime | None = None,
          validar_punts: bool = True) -> str:
    if existeix(cfg, exp["codi"]):
        raise FileExistsError(f"Ja hi ha la fitxa de l'expedient {exp['codi']}.")
    return desar(cfg, exp, "", canvi, ara, validar_punts)


def desar_fitxer_dades(cfg: Config, fitxer: Path, dades: dict, carpeta_historic: str,
                       ara: datetime | None = None) -> None:
    """Desa un altre fitxer de dades\\ (catàleg, despatx) amb còpia prèvia a l'històric."""
    if fitxer.exists():
        copiar_a_historic(cfg, fitxer, carpeta_historic, ara)
    escriure_atomic(fitxer, dades)


# ---------------------------------------------------------------- històric

RE_HISTORIC = re.compile(r"_(\d{4})-(\d{2})-(\d{2})_\d{4}(?:_\d+)?\.json$")


def agrupar_historic(cfg: Config, ara: datetime | None = None, dies: int = 30) -> list[str]:
    """Mou les còpies de més de `dies` dies a un .zip per mes (AANN_AAAA-MM.zip). Cada fitxer es
    treu de la carpeta només si el .zip ja en conté una còpia idèntica. Retorna els fitxers agrupats."""
    ara = ara or datetime.now()
    limit = ara - timedelta(days=dies)
    agrupats = []
    if not cfg.dir_historic.exists():
        return agrupats
    for carpeta in sorted(p for p in cfg.dir_historic.iterdir() if p.is_dir()):
        for f in sorted(carpeta.glob("*.json")):
            m = RE_HISTORIC.search(f.name)
            if not m:
                continue
            data = datetime(int(m[1]), int(m[2]), int(m[3]))
            if data >= limit:
                continue
            zip_path = carpeta / f"{carpeta.name}_{m[1]}-{m[2]}.zip"
            contingut = f.read_bytes()
            with zipfile.ZipFile(zip_path, "a", compression=zipfile.ZIP_DEFLATED) as z:
                if f.name not in z.namelist():
                    z.writestr(f.name, contingut)
            with zipfile.ZipFile(zip_path) as z:
                if z.read(f.name) == contingut:
                    f.unlink()  # ja és dins del .zip, idèntic
                    agrupats.append(f"{carpeta.name}/{f.name}")
    return agrupats

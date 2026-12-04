# -*- coding: utf-8 -*-
"""Configuració del gestor: rutes de la carpeta LA, de la base de dades i de l'xlsx d'honoraris.

Es llegeix de config.json (al costat del programa). Si no existeix, es crea amb els valors per defecte.
Un camp buit vol dir «el valor per defecte».
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

DIR_PROGRAMA = Path(__file__).resolve().parent
FITXER_CONFIG = DIR_PROGRAMA / "config.json"

PER_DEFECTE = {
    "carpeta_la": "",  # buit = dues carpetes per sobre del programa (LA - Llicències Activitats)
    "carpeta_dades": "",  # buit = dades\ dins la carpeta del programa
    "honoraris_xlsx": (
        "G:\\.shortcut-targets-by-id\\1N0ksb_BIMCFwPtnXdXA6dG5MzIl7ybFD\\"
        "2600_Llicències Activitats_Xexi\\HONORARIS_LLICENCIES_ACTIVITATS.xlsx"
    ),
    "python_generadors": "",  # buit = es prova «py -3», «python» i el Python del gestor, per aquest ordre
    "port": 8765,
}


@dataclass
class Config:
    carpeta_la: Path
    carpeta_dades: Path
    honoraris_xlsx: Path | None
    python_generadors: str = ""
    port: int = 8765

    @property
    def dir_expedients(self) -> Path:
        return self.carpeta_dades / "expedients"

    @property
    def dir_historic(self) -> Path:
        return self.carpeta_dades / "historic"

    @property
    def fitxer_cataleg(self) -> Path:
        return self.carpeta_dades / "cataleg_normativa.json"

    @property
    def fitxer_despatx(self) -> Path:
        return self.carpeta_dades / "despatx.json"


def carregar(fitxer: Path = FITXER_CONFIG) -> Config:
    """Llegeix config.json (i el crea amb els valors per defecte si no hi és)."""
    valors = dict(PER_DEFECTE)
    if fitxer.exists():
        valors.update(json.loads(fitxer.read_text(encoding="utf-8")))
    else:
        fitxer.write_text(json.dumps(PER_DEFECTE, ensure_ascii=False, indent=2), encoding="utf-8")
    dir_prog = fitxer.resolve().parent
    la = Path(valors["carpeta_la"]) if valors["carpeta_la"] else dir_prog.parent.parent
    dades = Path(valors["carpeta_dades"]) if valors["carpeta_dades"] else dir_prog / "dades"
    hon = Path(valors["honoraris_xlsx"]) if valors["honoraris_xlsx"] else None
    return Config(la, dades, hon, valors.get("python_generadors", ""), int(valors.get("port", 8765)))

# -*- coding: utf-8 -*-
"""MOSTRA PER A LES PROVES. Mateixa estructura que el normativa.py de la 2638.

Cada fila: (referència, exigència, estat, justificació, què es comprova in situ)
"""
import math

import checks as C
import dades as D


def fmt(v, d=2):
    return f"{v:.{d}f}".replace(".", ",")


_, OCUP = D.ocupacio()
Z1, Z2, Z3 = D.ESTANCES
_ru = C.ruixadors()
RU_SEP = min(r["dmin"] for r in _ru if r["dmin"])
_DCAS = 0.8

APLICACIO = [
    ("OMAIIA · Ordenança municipal d'activitats", "Barcelona", "Sí", "Règim d'intervenció: annex III.b", "4.1"),
    ("CTE DB SI 2 · propagació exterior", "Espanya", "No", "Local interior, sense façana exterior", "-"),
    ("OECCAB · Ordenança de comerç alimentari", "Barcelona", "Sí", "Especialitat 5.2 (gelats)", "4.7"),
]

N = {}
SC = fmt(D.SUP_CONSTRUIDA)
N["OMAIIA"] = ("4.1", "OMAIIA", [
    ("Annex III.b de l'OMAIIA", "Les activitats d'aquest annex es comuniquen amb projecte tècnic i certificat",
     "C", "Comunicació amb aquest projecte i el certificat tècnic", "Full de ruta de la consulta prèvia"),
    ("ORPIMO", "Les obres d'adequació interior requereixen el tràmit d'obres", "P",
     "Tràmit d'obres: número i data d'admissió", "Document del tràmit d'obres"),
])
N["SE"] = ("4.2", "DB SE", [])
N["SI1"] = ("4.2", "DB SI 1", [
    ("Taula 1.1 DB SI 1 - Sectorització",
     "En ús comercial cap sector pot superar 2.500 m² construïts",
     "C", f"El local, de {SC} m² construïts, forma part del sector del centre comercial", "Ruixadors connectats"),
    ("Taula 2.1 DB SI 1 - Locals de risc especial", "Són locals de risc especial les cuines de més de 20 kW",
     "NA", f"Sense cocció i amb un servei de {fmt(Z3['sup'] * D.ALCADA_FALS_SOSTRE, 0)} m³", "Cap aparell de cocció"),
])
N["OECCAB"] = ("4.7", "OECCAB", [
    ("Art. 39.1 i annex 1 - Superfície mínima", "Especialitat 5.2 Caramels, bombons i gelats, 20 m²", "NC",
     f"Superfície neta de venda de {fmt(D.SNV)} m² < 20 m² {{nota}}", "Mesurar la zona d'atenció"),
    ("Art. 13.4 - Alçada lliure", "Alçada lliure mínima de 2,50 m", "C",
     f"{fmt(D.ALCADA_FALS_SOSTRE)} m ≥ 2,50 m (full 10)", f"Mesurar l'alçada lliure ({fmt(D.ALCADA_FALS_SOSTRE)} m)"),
])
N["UNE23007"] = ("4.11", "UNE 23007-14", [
    ("Sortides d'aire", "Mínim 1,0 m de les sortides d'aire", "C" if _DCAS >= 1.0 else "NC",
     f"Detector més proper a {fmt(_DCAS)} m de la cassette", "Distància real"),
    ("Separació entre ruixadors", "Entre 2,0 i 4,0 m", "NC", f"R1-R2 a {RU_SEP:.2f} m", "Mesurar"),
])
ORDRE = ["OMAIIA", "SI1", "OECCAB", "UNE23007"]

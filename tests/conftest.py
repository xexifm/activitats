# -*- coding: utf-8 -*-
"""Prepara una còpia de mostra de la carpeta LA (mai la real) per a cada prova."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ARREL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ARREL))

from config import Config  # noqa: E402

MOSTRA = Path(__file__).resolve().parent / "mostra" / "LA"


def crear_checklist(fitxer: Path, versio_text: str = "v2") -> None:
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Checklist"
    ws.append([f"CHECKLIST NORMATIU ESTÀNDARD · {versio_text}"])
    ws.append(["", "Notes"])
    ws.append(["Codi", "Norma", "Article", "Punt a comprovar", "Exigència (què diu la norma)", "Aplica quan",
               "Es comprova in situ", "Plànol (full · què s'hi posa)", "Memòria (tràmit A)", "Tràmit B",
               "Text a la carpeta"])
    ws.append(["0 · DADES DE PARTIDA (primer dia)"])
    ws.append(["0.1", "OMAIIA / consulta prèvia", "Annexos", "Règim d'intervenció i tipus de tràmit",
               "L'annex de l'activitat fixa el règim i la documentació", "Sempre", "-", "Caixetí", "4.1",
               "Certificat", "BARCELONA_OMAIIA.pdf"])
    ws.append(["1 · OMAIIA, LLEI 18/2020 I OBRES"])
    ws.append(["1.1", "OMAIIA", "Annex III.b (o el que toqui)", "Annex i règim de l'activitat",
               "Les activitats de l'annex es comuniquen amb projecte tècnic i certificat de tècnic competent",
               "Sempre", "Full de ruta", "-", "4.1", "Només comprovació", "BARCELONA_OMAIIA.pdf"])
    ws.append(["1.3", "ORPIMO", "-", "Tràmit d'obres de l'adequació",
               "Les obres d'adequació interior requereixen el tràmit d'obres que correspongui", "Si hi ha obres",
               "Document del tràmit", "-", "4.1", "Annex", "FALTA"])
    ws.append(["2 · CTE DB SI · SEGURETAT EN CAS D'INCENDI"])
    ws.append(["2.1", "DB SI 1", "Taula 1.1", "Sectorització",
               "Ús comercial: sector ≤ 2.500 m² construïts", "Sempre", "-", "PCI i evacuació", "4.2 SI 1",
               "Plànol", "ESPANYA_CTE_DB_SI.pdf"])
    ws.append(["2.3", "DB SI 1", "Taula 2.1", "Locals de risc especial", "Cuines > 20 kW", "Sempre",
               "Aparells de cocció", "PCI i evacuació", "4.2 SI 1", "Plànol", "ESPANYA_CTE_DB_SI.pdf"])
    ws.append(["2.10b", "DB SI 3", "Taula 4.1, nota 4", "Passadissos d'àrees de venda", "A ≥ 1,20 m",
               "Comercial", "Mesurar", "Cotes", "4.2 SI 3", "Plànol", "ESPANYA_CTE_DB_SI.pdf"])
    ws.append(["9 · OECCAB (COMERÇ ALIMENTARI) I HIGIENE"])
    ws.append(["9.1", "OECCAB", "Art. 3, 39.1, annex 1", "Superfície neta de venda mínima",
               "Segons especialitat (5.2 gelats 20 m²)", "Alimentària", "Mesurar", "Cotes", "4.7", "Plànol",
               "BARCELONA_OECCAB.pdf"])
    ws.append(["9.7", "OECCAB", "Art. 13.4", "Alçada lliure", "2,50 m (2,10 m en magatzems)", "Alimentària",
               "Mesurar", "Secció", "4.7", "Plànol", "BARCELONA_OECCAB.pdf"])
    n = wb.create_sheet("Normes")
    n.append(["NORMES DE 03 - NORMATIVA BCN"])
    n.append(["Estat", "Fitxer", "Observacions", "Apartat", "On trobar-la"])
    n.append(["A la carpeta", "BARCELONA_OECCAB.pdf", "Vigent", "4.7", "-"])
    n.append(["FALTA · mitjana", "BARCELONA_ORPIMO.pdf", "Només hi ha l'enllaç", "4.1", "Portal jurídic"])
    wb.save(fitxer)


def crear_honoraris(fitxer: Path) -> None:
    """Com l'xlsx real: valors d'entrada i fórmules (sense resultats desats, com un xlsx fet amb openpyxl)."""
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Honoraris"
    ws.append(["HONORARIS · LLICÈNCIES D'ACTIVITATS"])
    ws.append(["ACTIVITAT", None, "FACTURACIÓ", None, None, None, "REPARTIMENT", None, None, None, "COBRAT REALMENT"])
    ws.append(["Codi", "Activitat (concepte)", "Base cobrada", "IRPF %", "IRPF €", "Net\n(base − IRPF)", "% Sergi",
               "% Andrea", "Pertoca\nSergi", "Pertoca\nAndrea", "Cobrat realment\nSergi", "Cobrat realment\nAndrea",
               "Saldo Sergi\n(cobrat − pertoca)"])
    ws.append([2601, "Exemple 10 · Carnisseria", 1400, 0, "=C4*D4", "=C4-E4", 0.9, "=1-G4", "=F4*G4", "=F4*H4",
               1400, None, "=K4-I4"])
    ws.append([2638, "Exemple 1 · Gelats", 1200, 0.2, "=C5*D5", "=C5-E5", 0.9, "=1-G5", "=F5*G5", "=F5*H5",
               800, 160, "=K5-I5"])
    ws.append([2699, "Encàrrec sense carpeta", 500, 0, None, None, 0.9, None, None, None, None, None, None])
    ws.append([None])
    ws.append(["TOTAL", None, "=SUM(C4:C6)"])
    wb.save(fitxer)


@pytest.fixture
def la(tmp_path) -> Path:
    """Còpia de la carpeta de mostra amb els xlsx generats."""
    desti = tmp_path / "LA - Llicències Activitats"
    shutil.copytree(MOSTRA, desti)
    crear_checklist(desti / "03 - NORMATIVA BCN" / "00_CHECKLIST_NORMATIVA_v1.xlsx", "v1")
    crear_checklist(desti / "03 - NORMATIVA BCN" / "00_CHECKLIST_NORMATIVA_v2.xlsx", "v2")
    return desti


@pytest.fixture
def cfg(la, tmp_path) -> Config:
    hon = tmp_path / "compartida" / "HONORARIS_LLICENCIES_ACTIVITATS.xlsx"
    hon.parent.mkdir()
    crear_honoraris(hon)
    return Config(carpeta_la=la, carpeta_dades=tmp_path / "gestor" / "dades", honoraris_xlsx=hon,
                  python_generadors=sys.executable)

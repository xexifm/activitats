# -*- coding: utf-8 -*-
"""Proves de «Regenera documents» amb generadors de mentida (ràpids), mai els reals."""
from __future__ import annotations

from pathlib import Path

import pytest

import regenerar as R

# Generadors de mentida: cada script escriu el seu document amb el text de valor.txt
COMU = "import sys, pathlib\nV = pathlib.Path('valor.txt').read_text(encoding='utf-8')\n"
SCRIPTS = {
    "dades.py": "# variables_generadors\n",
    "xlsx.py": COMU + "import openpyxl\nwb = openpyxl.Workbook(); wb.active['A1'] = V; wb.save(sys.argv[1])\n",
    "cad.py": COMU + "import ezdxf\nd = ezdxf.new(); d.modelspace().add_text(V); d.saveas(sys.argv[1])\n",
    "render.py": COMU + "from reportlab.pdfgen import canvas\nc = canvas.Canvas(sys.argv[2]); c.drawString(50, 50, V); c.save()\n",
    "remab.py": COMU + "from reportlab.pdfgen import canvas\nc = canvas.Canvas(sys.argv[2]); c.drawString(50, 50, 'REMAB ' + V); c.save()\n",
    "representacio.py": COMU + "from reportlab.pdfgen import canvas\nc = canvas.Canvas(sys.argv[2]); c.drawString(50, 50, 'REPR'); c.save()\n",
    "treball.py": COMU + "import docx\nd = docx.Document(); d.add_paragraph(V); d.save(sys.argv[3])\n",
    "annexos.py": COMU + "from reportlab.pdfgen import canvas\nc = canvas.Canvas(sys.argv[2]); c.drawString(50, 50, 'AN'); c.save()\n",
}


@pytest.fixture
def entorn(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(R, "TEMP", tmp_path / "temp")
    monkeypatch.setattr(R, "word_a_pdf", lambda docx, pdf: pdf.write_bytes(b"%PDF fals") and None)
    carp = cfg.carpeta_la / "2699 - PROVA"
    gen = carp / "03 - Treball intern" / "Generadors"
    gen.mkdir(parents=True)
    for nom, codi in SCRIPTS.items():
        (gen / nom).write_text(codi, encoding="utf-8")
    (gen / "valor.txt").write_text("primer", encoding="utf-8")
    models = cfg.carpeta_la / "02 - MODELS"
    models.mkdir(exist_ok=True)
    for m in ("MODEL_REMAB_v1.pdf", "MODEL_REPRESENTACIO_PERSONA_JURIDICA_v1.pdf"):
        (models / m).write_bytes(b"%PDF")
    # el TREBALL_INTERN fa de plantilla: n'hi ha d'haver un de vigent
    import docx
    d = docx.Document(); d.add_paragraph("primer"); d.save(carp / "03 - Treball intern" / "2699_PROVA_TREBALL_INTERN_v3.docx")
    (carp / "03 - Treball intern" / "2699_PROVA_TREBALL_INTERN_v3.pdf").write_bytes(b"%PDF vell")
    exp = {"codi": "2699", "codi_fitxers": "2699_PROVA", "tramit": "B", "titular": {"tipus": "juridica"},
           "documents_signar": [{"document": "Declaració responsable REMAB"}]}
    return cfg, exp, carp, gen


def _estats(res):
    return {x.nom: x.estat for x in res}


def test_primera_vegada_v1_i_despres_res(entorn):
    cfg, exp, carp, gen = entorn
    _, res, log = R.generar(cfg, exp, carp)
    assert not log, log
    e = _estats(res)
    assert e["DADES.xlsx"] == "nou" and e["PLANOLS.pdf"] == "nou" and e["ANNEXOS.pdf"] == "nou"
    assert e["TREBALL_INTERN.docx"] == "igual" and e["TREBALL_INTERN.pdf"] == "igual"
    R.aplicar(carp, res)
    assert (carp / "2699_PROVA_DADES_v1.xlsx").exists() and (carp / "2699_PROVA_CAD_v1.dxf").exists()
    _, res2, _ = R.generar(cfg, exp, carp)
    assert set(_estats(res2).values()) == {"igual"}  # el contingut no canvia: cap versió nova
    assert R.aplicar(carp, res2) == []


def test_canvi_fa_versio_nova_i_l_anterior_a_antic(entorn):
    cfg, exp, carp, gen = entorn
    R.aplicar(carp, R.generar(cfg, exp, carp)[1])
    (gen / "valor.txt").write_text("segon", encoding="utf-8")
    _, res, _ = R.generar(cfg, exp, carp)
    e = _estats(res)
    assert e["DADES.xlsx"] == "canviat" and e["REPRESENTACIO.pdf"] == "igual"
    assert e["TREBALL_INTERN.docx"] == "canviat" and e["TREBALL_INTERN.pdf"] == "canviat"  # van junts
    dades = next(x for x in res if x.nom == "DADES.xlsx")
    assert any("primer" in m and "segon" in m for m in dades.mostra)
    R.aplicar(carp, res)
    assert (carp / "2699_PROVA_DADES_v2.xlsx").exists() and not (carp / "2699_PROVA_DADES_v1.xlsx").exists()
    assert (carp / "05 - Antic" / "2699_PROVA_DADES_v1.xlsx").exists()
    ti = carp / "03 - Treball intern"
    assert (ti / "2699_PROVA_TREBALL_INTERN_v4.docx").exists() and (ti / "2699_PROVA_TREBALL_INTERN_v4.pdf").exists()
    assert (carp / "05 - Antic" / "2699_PROVA_TREBALL_INTERN_v3.pdf").exists()


def test_projecte_acabat_sense_numero(entorn):
    cfg, exp, carp, gen = entorn
    import openpyxl
    wb = openpyxl.Workbook(); wb.active["A1"] = "antic"; wb.save(carp / "2699_PROVA_DADES.xlsx")
    _, res, _ = R.generar(cfg, exp, carp, nomes={"DADES.xlsx"})
    assert [x.estat for x in res] == ["canviat"]
    R.aplicar(carp, res)
    assert (carp / "2699_PROVA_DADES.xlsx").exists()
    antics = list((carp / "05 - Antic").glob("*_abans_regenerar/2699_PROVA_DADES.xlsx"))
    assert len(antics) == 1
    assert openpyxl.load_workbook(antics[0]).active["A1"].value == "antic"


def test_no_sobreescriu_res(entorn):
    cfg, exp, carp, gen = entorn
    R.aplicar(carp, R.generar(cfg, exp, carp)[1])
    (gen / "valor.txt").write_text("segon", encoding="utf-8")
    _, res, _ = R.generar(cfg, exp, carp, nomes={"DADES.xlsx"})
    (carp / "05 - Antic").mkdir(exist_ok=True)
    (carp / "05 - Antic" / "2699_PROVA_DADES_v1.xlsx").write_bytes(b"ja hi era")
    with pytest.raises(R.ErrorAplicar):
        R.aplicar(carp, res)
    assert (carp / "2699_PROVA_DADES_v1.xlsx").exists() and not (carp / "2699_PROVA_DADES_v2.xlsx").exists()


def test_error_d_un_generador_no_versiona(entorn):
    cfg, exp, carp, gen = entorn
    (gen / "cad.py").write_text("raise SystemExit('geometria trencada')\n", encoding="utf-8")
    _, res, _ = R.generar(cfg, exp, carp)
    e = _estats(res)
    assert e["CAD.dxf"] == "error" and e["PLANOLS.pdf"] == "error" and e["DADES.xlsx"] == "nou"
    R.aplicar(carp, res)
    assert not list(carp.glob("*_CAD_*")) and not list(carp.glob("*_PLANOLS_*"))


def test_tramit_a_i_sense_remab(entorn):
    cfg, exp, carp, gen = entorn
    exp = {**exp, "tramit": "A", "documents_signar": []}
    _, res, _ = R.generar(cfg, exp, carp)
    e = _estats(res)
    assert e["ANNEXOS.pdf"] == "no aplica" and e["REMAB.pdf"] == "no aplica"


def test_id_de_carpeta_temporal_segur(entorn):
    assert R.carpeta_temporal("../../Windows") is None
    assert R.carpeta_temporal("2699-..") is None


def test_pantalla(client_regenera):
    r = client_regenera.get("/expedient/2638/regenerar")
    assert r.status_code == 200
    assert "Genera i compara" in r.get_data(as_text=True) or "no té generadors" in r.get_data(as_text=True)
    r = client_regenera.post("/expedient/2638/regenerar", data={"accio": "confirmar", "id": "../x"})
    assert r.status_code in (200, 400)


@pytest.fixture
def client_regenera(cfg, monkeypatch):
    import app as A
    import importar
    monkeypatch.setattr(A, "CFG", cfg)
    importar.executar(cfg, importar.planificar(cfg))
    A.app.config["TESTING"] = True
    return A.app.test_client()

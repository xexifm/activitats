# -*- coding: utf-8 -*-
"""Proves de la base de dades: desament amb versió, conflictes i històric."""
from __future__ import annotations

import os
import time
import zipfile
from datetime import datetime

import pytest

import bd
import model


def _nou(cfg, codi="2650"):
    exp = model.expedient_buit(codi, f"{codi} - PROVA")
    m = bd.crear(cfg, exp, ara=datetime(2026, 12, 4, 10, 0))
    return exp, m


def test_crear_i_llegir(cfg):
    exp, m = _nou(cfg)
    llegit, m2 = bd.llegir(cfg, "2650")
    assert llegit["codi"] == "2650" and m == m2
    assert llegit["historial"] == [{"data": "2026-12-04 10:00", "canvi": "Fitxa creada"}]
    assert not list(cfg.dir_expedients.glob("*.tmp"))
    with pytest.raises(FileExistsError):
        bd.crear(cfg, exp)


def test_desar_fa_copia_a_historic(cfg):
    _nou(cfg)
    exp, m = bd.llegir(cfg, "2650")
    exp["estat"] = "Redacció"
    bd.desar(cfg, exp, m, "Estat: Redacció", ara=datetime(2026, 12, 4, 11, 30))
    copies = list((cfg.dir_historic / "2650").glob("*.json"))
    assert [c.name for c in copies] == ["2650_2026-12-04_1130.json"]
    assert bd.llegir_json(copies[0])["estat"] == "Encàrrec"
    nou, _ = bd.llegir(cfg, "2650")
    assert nou["estat"] == "Redacció" and nou["historial"][-1]["canvi"] == "Estat: Redacció"


def test_dues_copies_el_mateix_minut(cfg):
    _nou(cfg)
    for i in range(2):
        exp, m = bd.llegir(cfg, "2650")
        exp["notes"] = str(i)
        bd.desar(cfg, exp, m, "nota", ara=datetime(2026, 12, 4, 12, 0))
    noms = sorted(c.name for c in (cfg.dir_historic / "2650").glob("*.json"))
    assert noms == ["2650_2026-12-04_1200.json", "2650_2026-12-04_1200_2.json"]


def test_conflicte_si_ha_canviat_al_disc(cfg):
    _nou(cfg)
    exp, m = bd.llegir(cfg, "2650")
    # un altre (Drive, una altra finestra) el modifica
    altre, m_altre = bd.llegir(cfg, "2650")
    altre["notes"] = "canvi d'un altre"
    bd.desar(cfg, altre, m_altre, "altre")
    exp["notes"] = "el meu canvi"
    with pytest.raises(bd.Conflicte):
        bd.desar(cfg, exp, m, "meu")
    assert bd.llegir(cfg, "2650")[0]["notes"] == "canvi d'un altre"


def test_sense_conflicte_si_nomes_canvia_la_data(cfg):
    """Drive de vegades toca la data de modificació sense canviar el contingut."""
    _nou(cfg)
    exp, m = bd.llegir(cfg, "2650")
    f = bd.ruta(cfg, "2650")
    t = time.time() + 100
    os.utime(f, (t, t))
    exp["notes"] = "ok"
    bd.desar(cfg, exp, m, "nota")
    assert bd.llegir(cfg, "2650")[0]["notes"] == "ok"


def test_ignora_temporals_i_conflictes(cfg):
    _nou(cfg)
    d = cfg.dir_expedients
    (d / "2650.json.tmp").write_text("{}", encoding="utf-8")
    (d / "~$2650.json").write_text("{}", encoding="utf-8")
    (d / "2650 (1).json").write_text("{}", encoding="utf-8")
    codis, conflictes = bd.llistar_codis(cfg)
    assert codis == ["2650"] and conflictes == ["2650 (1).json"]


def test_validacio_compleix_sense_xifres(cfg):
    _nou(cfg)
    exp, m = bd.llegir(cfg, "2650")
    exp["normativa"]["punts"].append(model.punt_buit(id="9.7", codi="9.7", exigencia="Alçada lliure 2,50 m",
                                                     quantitatiu=True, estat="P"))
    m = bd.desar(cfg, exp, m, "punt")
    exp, m = bd.llegir(cfg, "2650")
    exp["normativa"]["punts"][0]["estat"] = "C"
    with pytest.raises(bd.ErrorValidacio) as e:
        bd.desar(cfg, exp, m, "C")
    assert "9.7" in e.value.errors[0]
    exp["normativa"]["punts"][0].update(valor_projecte="2,76 m", font="Plànol 10 (secció)")
    bd.desar(cfg, exp, m, "C amb xifres")
    # no aplica sense motiu
    exp, m = bd.llegir(cfg, "2650")
    exp["normativa"]["punts"][0]["estat"] = "NA"
    with pytest.raises(bd.ErrorValidacio):
        bd.desar(cfg, exp, m, "NA")


def test_agrupar_historic_per_mes(cfg):
    _nou(cfg)
    for dia in (1, 2):
        exp, m = bd.llegir(cfg, "2650")
        exp["notes"] = str(dia)
        bd.desar(cfg, exp, m, "nota", ara=datetime(2026, 10, dia, 9, 0))
    exp, m = bd.llegir(cfg, "2650")
    exp["notes"] = "recent"
    bd.desar(cfg, exp, m, "nota", ara=datetime(2026, 12, 3, 9, 0))
    agrupats = bd.agrupar_historic(cfg, ara=datetime(2026, 12, 4))
    assert len(agrupats) == 2
    d = cfg.dir_historic / "2650"
    assert sorted(p.name for p in d.glob("*.json")) == ["2650_2026-12-03_0900.json"]
    with zipfile.ZipFile(d / "2650_2026-10.zip") as z:
        assert sorted(z.namelist()) == ["2650_2026-10-01_0900.json", "2650_2026-10-02_0900.json"]


def test_honoraris_i_euros():
    h = {"base": 1200, "irpf_pct": 0.2, "pct_sergi": 0.9,
         "cobraments": [{"qui": "Sergi", "import": 800}, {"qui": "Andrea", "import": 160}]}
    c = model.calcul_honoraris(h)
    assert c["irpf"] == 240 and c["pendent_cobrar"] == 0
    assert model.euros(1400) == "1.400,00 €"
    assert model.balanc(76) == "En Sergi ha de pagar 76,00 € a l'Andrea."


def test_es_quantitatiu():
    assert model.es_quantitatiu("Alçada lliure mínima de 2,50 m")
    assert model.es_quantitatiu("Superfície mínima 20 m²")
    assert not model.es_quantitatiu("Les sortides s'han de senyalitzar segons la norma UNE 23034")

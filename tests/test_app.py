# -*- coding: utf-8 -*-
"""Proves de l'aplicació web (tauler) amb la carpeta de mostra."""
from __future__ import annotations

import pytest

import app as A
import bd
import importar


@pytest.fixture
def client(cfg, monkeypatch):
    monkeypatch.setattr(A, "CFG", cfg)
    A.app.config["TESTING"] = True
    return A.app.test_client()


def _importa(cfg):
    importar.executar(cfg, importar.planificar(cfg))


def test_tauler_sense_fitxes(client, cfg):
    html = client.get("/").get_data(as_text=True)
    assert "sense fitxa" in html
    assert "/crear-fitxa/2638" in html


def test_tauler_amb_fitxes_i_filtres(client, cfg):
    _importa(cfg)
    html = client.get("/").get_data(as_text=True)
    assert "/expedient/2638" in html and "/expedient/2601" in html
    assert "/crear-fitxa/2638" not in html
    html = client.get("/?estat=Presentat").get_data(as_text=True)
    assert "/expedient/2601" in html and "/expedient/2638" not in html
    html = client.get("/?q=exemple 10").get_data(as_text=True)
    assert "/expedient/2601" in html and "/expedient/2638" not in html


def test_crear_fitxa_demana_confirmacio(client, cfg):
    r = client.get("/crear-fitxa/2650")
    assert r.status_code == 200 and "encara no s'ha escrit res" in r.get_data(as_text=True).lower()
    assert not bd.existeix(cfg, "2650")
    client.post("/crear-fitxa/2650")
    assert bd.existeix(cfg, "2650")


def test_fitxa_inexistent(client):
    assert client.get("/expedient/9999/resum").status_code == 404


def test_nou_expedient_demana_confirmacio(client, cfg):
    _importa(cfg)
    assert 'value="26' in client.get("/nou").get_data(as_text=True)
    dades = {"codi": "2651", "tramit": "B", "adreca": "Pl. Exemple 3", "activitat": "Fruiteria", "titular": "Nom Prova"}
    r = client.post("/nou", data=dades)
    assert "Crea l'expedient" in r.get_data(as_text=True)
    assert not (cfg.carpeta_la / "2651 - PL. EXEMPLE 3 FRUITERIA").exists()
    r = client.post("/nou", data={**dades, "confirmar": "1"})
    assert r.status_code == 302
    carpeta = cfg.carpeta_la / "2651 - PL. EXEMPLE 3 FRUITERIA"
    assert (carpeta / "06 - Lliurament").is_dir() and (carpeta / "00_LLEGEIX-ME.txt").exists()
    exp, _ = bd.llegir(cfg, "2651")
    assert exp["tramit"] == "B" and exp["normativa"]["punts"] and exp["honoraris"]["any"] == 2026
    # no es pot repetir
    r = client.post("/nou", data={**dades, "confirmar": "1"})
    assert r.status_code == 400 and "Ja hi ha un expedient 2651" in r.get_data(as_text=True)


def test_nou_expedient_nom_de_carpeta_valid(client, cfg):
    r = client.post("/nou", data={"codi": "2652", "tramit": "A", "adreca": "a", "activitat": "b",
                                  "carpeta": "2652 - A/B"})
    assert r.status_code == 400

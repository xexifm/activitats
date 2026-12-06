# -*- coding: utf-8 -*-
"""Proves de la fitxa de l'expedient: pestanyes, desament, conflictes i validació."""
from __future__ import annotations

import pytest

import app as A
import bd
import formulari as F
import importar


@pytest.fixture
def client(cfg, monkeypatch):
    monkeypatch.setattr(A, "CFG", cfg)
    importar.executar(cfg, importar.planificar(cfg))
    A.app.config["TESTING"] = True
    return A.app.test_client()


@pytest.mark.parametrize("codi", ["2601", "2638"])
@pytest.mark.parametrize("pestanya", [p for p, _ in A.PESTANYES])
def test_totes_les_pestanyes_es_veuen(client, codi, pestanya):
    r = client.get(f"/expedient/{codi}/{pestanya}")
    assert r.status_code == 200, r.get_data(as_text=True)[:500]


def _marca(cfg, codi):
    return bd.llegir(cfg, codi)[1]


def test_desar_titular(client, cfg):
    r = client.post("/expedient/2638/titular", data={"marca": _marca(cfg, "2638"), "t:titular.telefon": "str",
                                                     "c:titular.telefon": "611 222 333"})
    assert r.status_code == 302
    exp, _ = bd.llegir(cfg, "2638")
    assert exp["titular"]["telefon"] == "611 222 333"
    assert exp["historial"][-1]["canvi"] == "Titular: titular.telefon"
    assert list((cfg.dir_historic / "2638").glob("*.json"))  # còpia de l'anterior


def test_conflicte_no_sobreescriu(client, cfg):
    marca = _marca(cfg, "2638")
    exp, m = bd.llegir(cfg, "2638")
    exp["notes"] = "canvi d'una altra finestra"
    bd.desar(cfg, exp, m, "una altra finestra")
    r = client.post("/expedient/2638/resum", data={"marca": marca, "t:notes": "str", "c:notes": "el meu"})
    assert r.status_code == 409 and "Recarrega" in r.get_data(as_text=True)
    assert bd.llegir(cfg, "2638")[0]["notes"] == "canvi d'una altra finestra"


def test_compleix_quantitatiu_sense_valor(client, cfg):
    exp, m = bd.llegir(cfg, "2638")
    i = next(i for i, p in enumerate(exp["normativa"]["punts"]) if p["quantitatiu"] and p["estat"] != "C")
    r = client.post("/expedient/2638/normativa", data={"marca": m, f"t:normativa.punts.{i}.estat": "str",
                                                       f"c:normativa.punts.{i}.estat": "C"})
    assert r.status_code == 400 and "sense el valor del projecte i la font" in r.get_data(as_text=True)
    r = client.post("/expedient/2638/normativa", data={
        "marca": m, f"t:normativa.punts.{i}.estat": "str", f"c:normativa.punts.{i}.estat": "C",
        f"t:normativa.punts.{i}.valor_projecte": "str", f"c:normativa.punts.{i}.valor_projecte": "2,60 m",
        f"t:normativa.punts.{i}.font": "str", f"c:normativa.punts.{i}.font": "Plànol 10"})
    assert r.status_code == 302
    assert bd.llegir(cfg, "2638")[0]["normativa"]["punts"][i]["estat"] == "C"


def test_estat_calculat_passa_a_manual():
    exp = {"normativa": {"punts": [{"id": "X.1", "estat": "C", "estat_expr": "'C' if a else 'NC'"}]}}
    nou, _ = F.aplicar(exp, {"t:normativa.punts.0.estat": "str", "c:normativa.punts.0.estat": "AC"})
    assert "estat_expr" not in nou["normativa"]["punts"][0]
    nou, _ = F.aplicar(exp, {"t:normativa.punts.0.estat": "str", "c:normativa.punts.0.estat": "C"})
    assert "estat_expr" in nou["normativa"]["punts"][0]


def test_fila_nova_i_tipus():
    exp = {"pendents": [], "superficies": {"util": None}, "normativa": {"punts": []}}
    form = {"t:pendents.+.text": "str", "c:pendents.+.text": "Demanar el butlletí",
            "t:pendents.+.gravetat": "str", "c:pendents.+.gravetat": "Imprescindible",
            "t:pendents.+.resolt": "bool", "t:superficies.util": "num", "c:superficies.util": "19,11"}
    nou, canvis = F.aplicar(exp, form)
    assert nou["pendents"][0]["text"] == "Demanar el butlletí" and nou["pendents"][0]["resolt"] is False
    assert nou["superficies"]["util"] == 19.11
    # una fila nova buida no s'afegeix
    nou, _ = F.aplicar(exp, {"t:pendents.+.text": "str", "c:pendents.+.text": "", "t:pendents.+.gravetat": "str",
                             "c:pendents.+.gravetat": "Comprovació"})
    assert nou["pendents"] == []
    with pytest.raises(F.ErrorFormulari):
        F.aplicar(exp, {"t:superficies.util": "num", "c:superficies.util": "dinou"})


def test_carregar_cataleg_a_la_2601(client, cfg):
    assert not bd.llegir(cfg, "2601")[0]["normativa"]["punts"]
    client.post("/expedient/2601/carregar-cataleg", data={"marca": _marca(cfg, "2601")})
    exp, _ = bd.llegir(cfg, "2601")
    assert len(exp["normativa"]["punts"]) == len(bd.llegir_json(cfg.fitxer_cataleg)["punts"])
    assert client.get("/expedient/2601/normativa").status_code == 200


def test_obrir_fitxer_fora_de_la_carpeta(client, monkeypatch):
    monkeypatch.setattr(A.os, "startfile", lambda p: None, raising=False)
    assert client.get("/obrir/2638?f=../../CLAUDE.md").status_code == 404


def test_honoraris(client, cfg):
    html = client.get("/honoraris").get_data(as_text=True)
    assert "/expedient/2638/honoraris" in html
    m = _marca(cfg, "2638")
    r = client.post("/expedient/2638/honoraris", data={
        "marca": m, "t:honoraris.irpf_pct": "pct", "c:honoraris.irpf_pct": "15 %",
        "t:honoraris.cobraments.+.import": "num", "c:honoraris.cobraments.+.import": "40",
        "t:honoraris.cobraments.+.qui": "str", "c:honoraris.cobraments.+.qui": "Andrea",
        "t:honoraris.cobraments.+.data": "str", "c:honoraris.cobraments.+.data": "2026-12-06"})
    assert r.status_code == 302
    h = bd.llegir(cfg, "2638")[0]["honoraris"]
    assert h["irpf_pct"] == 0.15 and h["cobraments"][-1] == {"data": "2026-12-06", "qui": "Andrea", "import": 40,
                                                             "concepte": ""}

# -*- coding: utf-8 -*-
"""Proves de la importació inicial (sobre la carpeta de mostra)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bd
import derivats
import importar
import model


def _element(pla, codi):
    return next(e for e in pla.elements if e.codi == codi)


def _gen_dir(la: Path) -> Path:
    return la / "2638 - CENTRE EXEMPLE AÇAÍ" / "03 - Treball intern" / "Generadors"


def test_planificar_no_escriu_res(cfg):
    pla = importar.planificar(cfg)
    assert not cfg.carpeta_dades.exists()
    # els generadors no deixen __pycache__ a la carpeta de l'expedient
    assert not (_gen_dir(cfg.carpeta_la) / "__pycache__").exists()
    assert {e.codi for e in pla.elements} == {"2601", "2638", "2650"}
    text = importar.informe(pla)
    assert "encara no s'ha escrit res" in text


def test_expedient_amb_generadors(cfg):
    pla = importar.planificar(cfg)
    x = _element(pla, "2638").exp
    assert x["codi_fitxers"] == "2638_EXEMPLE1"
    assert x["tramit"] == "B"
    assert x["estat"] == "Pendent de signatures"
    assert x["versions"] == {"VERSIO": 13, "VERSIO_DADES": 17, "VERSIO_CERTIFICAT": 2}
    assert x["titular"]["nom"] == "EXEMPLE GELATS, SL"
    assert x["titular"]["tipus"] == "juridica"
    assert x["titular"]["titol_ocupacio"] == "Arrendament amb el centre comercial"
    # el domicili complet i el text del representant es deriven: no es desen
    assert "domicili_complet" not in x["titular"]
    assert x["establiment"]["epigraf_omaiia"].startswith("4724B7")
    assert x["establiment"]["centre_comercial"] is True
    assert x["establiment"]["obrador"] is False
    assert x["establiment"]["treballadors_torn"] == 2
    # el que no es coneix no es perd
    altres = {a["etiqueta"]: a for a in x["establiment"]["altres"]}
    assert "Camp nou que no coneix el gestor" in altres
    assert altres["Projecte d'interiorisme"]["valor"] == "Interiorista R1 · plànols segons la visita"
    # documents
    assert [d["annex"] for d in x["documents_rebre"]] == ["AN 1", "AN 3", "Suport"]
    assert x["documents_rebre"][0]["fitxers"] == ["REPRESENTACIO.pdf"]
    assert x["documents_rebre"][2]["aplica"] is False
    assert x["documents_signar"][1]["estat"] == "Enviat"
    assert x["pendents"][0] == {"tema": "PCI", "text": "Separació entre ruixadors inferior a 2,0 m.",
                                "gravetat": "Imprescindible", "resolt": False, "data": ""}
    assert x["maquinaria"][1]["nom_curt"] == "Màquina de gelat soft"
    assert x["instal_lacions"]["potencia_contractada_kw"] == 20.0
    assert x["residus"]["sup_calc"] == {"expr": "SNV"}
    assert x["comentaris_dades"]["TREBALLADORS_TORN"] == "[pendent confirmar amb el titular]"
    # textos genèrics i geometria no van a la fitxa
    assert "AJUDA_TITULAR" not in json.dumps(x)
    assert "ESTANCES" in x["calculats"]["queden_a_dades_py"]
    assert "PROJECTE" not in x["calculats"]["queden_a_dades_py"]


def test_valors_calculats(cfg):
    x = _element(importar.planificar(cfg), "2638").exp
    s = x["superficies"]
    assert s["util"] == 19.11 and s["neta_venda"] == 13.98 and s["construida"] == 20.68
    assert s["ocupacio"] == 5 and s["origen"] == "generadors"
    assert x["instal_lacions"]["potencia_instal_lada_kw"] == 7.19


def test_remab_i_representacio_sense_redundancies(cfg):
    x = _element(importar.planificar(cfg), "2638").exp
    assert "titular_nom" not in x["remab"] and "titular_telefon" not in x["remab"]
    assert x["remab"]["domicili"] == "Av. Exemple 1, planta -1, local 1.01"
    complet = derivats.amb_derivats(x["remab"], derivats.remab_derivats(x))
    assert complet["titular_telefon"] == "600000000" and complet["denominacio"] == "Gelats Exemple"
    assert set(x["representacio"]) == {"tramit", "lloc", "dia", "mes", "any"}


def test_normativa_plantilles_i_calcul(cfg):
    x = _element(importar.planificar(cfg), "2638").exp
    n = x["normativa"]
    assert [b["clau"] for b in n["blocs"]] == ["OMAIIA", "SE", "SI1", "OECCAB", "UNE23007"]
    assert n["ordre"] == ["OMAIIA", "SI1", "OECCAB", "UNE23007"]
    assert n["normes"][1] == {"norma": "CTE DB SI 2 · propagació exterior", "ambit": "Espanya", "aplica": "No",
                              "motiu": "Local interior, sense façana exterior", "apartat": "-"}
    p = {q["id"]: q for q in n["punts"]}
    assert p["SI1.1"]["justificacio"] == "El local, de {SC} m² construïts, forma part del sector del centre comercial"
    assert p["SI1.1"]["calculat"]["justificacio"] == "El local, de 20,68 m² construïts, forma part del sector del centre comercial"
    assert p["SI1.2"]["justificacio"] == "Sense cocció i amb un servei de {fmt(Z3['sup'] * D.ALCADA_FALS_SOSTRE, 0)} m³"
    # claus literals i especificacions de format
    assert p["OECCAB.1"]["justificacio"].endswith("< 20 m² {{nota}}")
    assert p["OECCAB.1"]["calculat"]["justificacio"].endswith("< 20 m² {nota}")
    assert p["UNE23007.2"]["justificacio"] == "R1-R2 a {format(RU_SEP, '.2f')} m"
    # estat calculat
    assert p["UNE23007.1"]["estat_expr"] == "'C' if _DCAS >= 1.0 else 'NC'"
    assert p["UNE23007.1"]["estat"] == "NC"
    assert p["OMAIIA.1"]["estat"] == "C" and "calculat" not in p["OMAIIA.1"]
    assert p["OECCAB.2"]["quantitatiu"] is True


def test_plantilla_es_pot_tornar_a_omplir(cfg):
    """La plantilla desada, omplerta amb les variables de normativa.py, dona el mateix text."""
    x = _element(importar.planificar(cfg), "2638").exp
    gen = _gen_dir(cfg.carpeta_la)
    sys.path.insert(0, str(gen))
    try:
        for m in ("dades", "checks", "normativa"):
            sys.modules.pop(m, None)
        import normativa as N  # noqa: PLC0415
        espai = vars(N)
        for p in x["normativa"]["punts"]:
            for camp, text in p.get("calculat", {}).items():
                assert derivats.omplir(p[camp], espai) == text
            if p.get("estat_expr"):
                assert eval(p["estat_expr"], espai) == p["estat"]  # noqa: S307
    finally:
        sys.path.remove(str(gen))
        for m in ("dades", "checks", "normativa"):
            sys.modules.pop(m, None)


def test_codis_del_cataleg(cfg):
    pla = importar.planificar(cfg)
    p = {q["id"]: q for q in _element(pla, "2638").exp["normativa"]["punts"]}
    assert p["SI1.1"]["codi"] == "2.1"
    assert p["SI1.2"]["codi"] == "2.3"
    assert p["OECCAB.2"]["codi"] == "9.7"
    assert p["UNE23007.2"]["codi"] == ""  # sense un punt clar al catàleg de mostra


def test_codis_nomes_de_la_mateixa_norma():
    """Un punt del DB SI 2 no s'enllaça amb el DB HS 2 encara que comparteixin paraules."""
    cataleg = {"punts": [
        {"codi": "2.6", "bloc": "2", "norma": "DB SI 2", "article": "Apartat 1",
         "punt": "Separació de buits a façana entre sectors", "exigencia": "Distància entre buits"},
        {"codi": "4.2", "bloc": "4", "norma": "DB HS 2", "article": "-", "punt": "Residus",
         "exigencia": "Espai per als residus"}]}
    punts = [{"id": "SI2.1", "bloc": "SI2", "codi": "", "referencia": "DB SI 2 - Propagació exterior",
              "exigencia": "Limita la propagació per façanes, mitgeres i cobertes entre sectors"},
             {"id": "X.1", "bloc": "X", "codi": "", "referencia": "DB HS 2 - Residus", "exigencia": "Espai per als residus"}]
    importar.assignar_codis(punts, {"SI2": "DB SI 2", "X": "Altres"}, cataleg)
    assert punts[0]["codi"] == "2.6"
    assert punts[1]["codi"] == "4.2"  # un bloc desconegut es busca a tot el catàleg


def test_sense_ezdxf_fa_servir_ast(cfg):
    """Si el Python dels generadors no pot importar dades.py, es fa amb ast i s'avisa."""
    f = _gen_dir(cfg.carpeta_la) / "dades.py"
    f.write_text("import modul_que_no_existeix\n" + f.read_text(encoding="utf-8"), encoding="utf-8")
    el = _element(importar.planificar(cfg), "2638")
    x = el.exp
    assert x["titular"]["nom"] == "EXEMPLE GELATS, SL"
    assert x["superficies"]["util"] is None
    p = {q["id"]: q for q in x["normativa"]["punts"]}
    assert p["UNE23007.1"]["estat"] == "AC"
    assert any("modul_que_no_existeix" in a for a in el.avisos)
    assert "superficies.util" in importar.camps_buits(x)


def test_expedient_sense_generadors(cfg):
    x = _element(importar.planificar(cfg), "2601").exp
    assert x["codi_fitxers"] == "2601_EXEMPLE10"
    assert x["tramit"] == "A"
    assert x["estat"] == "Presentat" and x["dates"]["registre"] == "2026-10-18"
    assert x["dates"]["visites"] == ["2026-07-31"]
    assert x["establiment"]["nom_comercial"] == "La Mostra"
    assert x["establiment"]["adreca"] == "C/ Exemple 10, planta baixa porta 01"
    assert x["establiment"]["cp_municipi"] == "08015 Barcelona"
    assert x["titular"]["nom"] == "Persona Física Exemple" and x["titular"]["tipus"] == "fisica"
    assert x["superficies"]["util"] == 115.73 and x["superficies"]["neta_venda"] == 35.40
    assert x["instal_lacions"]["potencia_simultania_kw"] == 5.20
    assert "Assabentat d'obres" in x["notes"]


def test_expedient_buit_i_honoraris(cfg):
    pla = importar.planificar(cfg)
    assert _element(pla, "2650").exp["estat"] == "Encàrrec"
    h = _element(pla, "2638").exp["honoraris"]
    assert h["base"] == 1200 and h["irpf_pct"] == 0.2 and h["pct_sergi"] == 0.9 and h["any"] == 2026
    c = model.calcul_honoraris(h)
    assert c["net"] == 960 and c["pertoca"] == {"Sergi": 864, "Andrea": 96}
    assert c["saldo"] == {"Sergi": -64, "Andrea": 64}
    h1 = _element(pla, "2601").exp["honoraris"]
    assert model.calcul_honoraris(h1)["saldo"]["Sergi"] == 140
    assert any("2699" in a for a in pla.avisos)


def test_cataleg(cfg):
    pla = importar.planificar(cfg)
    c = pla.cataleg
    assert c["fitxer"] == "00_CHECKLIST_NORMATIVA_v2.xlsx" and c["versio"] == 2
    assert [b["num"] for b in c["blocs"]] == ["0", "1", "2", "9"]
    codis = [p["codi"] for p in c["punts"]]
    assert "2.10b" in codis and len(codis) == 8
    p97 = next(p for p in c["punts"] if p["codi"] == "9.7")
    assert p97["bloc"] == "9" and p97["tramit_b"] == "Plànol" and p97["quantitatiu"] is True
    assert c["normes"][1]["estat"] == "FALTA · mitjana"


def test_executar_escriu_i_no_sobreescriu(cfg):
    pla = importar.planificar(cfg)
    fet = importar.executar(cfg, pla)
    assert sorted(f for f in fet if f.startswith("Fitxa")) == ["Fitxa 2601 creada", "Fitxa 2638 creada",
                                                               "Fitxa 2650 creada"]
    assert cfg.fitxer_cataleg.exists() and cfg.fitxer_despatx.exists()
    x, _ = bd.llegir(cfg, "2638")
    assert x["historial"][0]["canvi"].startswith("Importació inicial")
    # una segona importació no toca res
    pla2 = importar.planificar(cfg)
    assert all(e.ja_existeix for e in pla2.elements) and not pla2.cataleg_escriure
    assert importar.executar(cfg, pla2) == []
    assert "ja té fitxa" in importar.informe(pla2)

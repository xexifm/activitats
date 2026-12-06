# -*- coding: utf-8 -*-
"""La fitxa importada, passada per derivats.variables_generadors(), torna a donar les estructures de
dades.py (el que faran servir els generadors quan llegeixin del JSON)."""
from __future__ import annotations

import derivats
import importar


def test_reconstruccio_de_dades_py(cfg):
    pla = importar.planificar(cfg)
    exp = next(e for e in pla.elements if e.codi == "2638").exp
    gen = cfg.carpeta_la / "2638 - CENTRE EXEMPLE AÇAÍ" / "03 - Treball intern" / "Generadors"
    env = importar.Avaluador((gen / "dades.py").read_text(encoding="utf-8")).env
    v = derivats.variables_generadors(exp, pla.despatx or {})
    for nom in ("EXP", "CODI", "TRAMIT", "SIGNAR", "PLANOLS", "PENDENTS", "MAQ_CURT"):
        if nom in env:
            esperat = env[nom]
            if isinstance(esperat, list):
                esperat = [tuple(x) if isinstance(x, list) else x for x in esperat]
            if nom == "MAQ_CURT":
                esperat = {int(k): x for k, x in esperat.items()}
            assert v[nom] == esperat, nom
    if "MAQUINARIA" in env:
        assert [m[:2] for m in v["MAQUINARIA"]] == [tuple(m[:2]) for m in env["MAQUINARIA"]]
    for nom in ("REMAB", "REPRESENTACIO"):
        if nom in env:
            assert {k: (list(x) if isinstance(x, tuple) else x) for k, x in v[nom].items()} == env[nom], nom
    for clau, (etiq, valor) in enumerate(env.get("TITULAR", [])):
        assert dict(v["TITULAR"]).get(etiq) == valor, etiq


def test_normativa_generadors():
    exp = {"normativa": {"normes": [{"norma": "N", "ambit": "BCN", "aplica": "Sí", "motiu": "{X} m²", "apartat": "4.1"}],
                         "blocs": [{"clau": "B", "apartat": "4.1", "titol": "B"}], "ordre": ["B"],
                         "punts": [{"bloc": "B", "referencia": "R {{literal}}", "exigencia": "≥ {fmt(X)} m",
                                    "estat": "C", "estat_expr": "'C' if X > 1 else 'NC'", "justificacio": "",
                                    "in_situ": "-"}]}}
    espai = {"X": 0.5, "fmt": lambda v: f"{v:.2f}".replace(".", ",")}
    apl, n, ordre = derivats.normativa_generadors(exp, espai)
    assert apl == [("N", "BCN", "Sí", "0.5 m²", "4.1")]
    assert n["B"] == ("4.1", "B", [("R {literal}", "≥ 0,50 m", "NC", "", "-")])
    assert ordre == ["B"]


def test_resoldre_expr():
    assert derivats.resoldre_expr({"a": {"expr": "SNV"}, "b": [1, {"expr": "SNV * 2"}]}, {"SNV": 3}) == {"a": 3, "b": [1, 6]}

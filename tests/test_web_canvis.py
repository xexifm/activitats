# -*- coding: utf-8 -*-
"""Proves de docs/canvis.js (la web del mòbil) amb Node, si n'hi ha."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

CANVIS = Path(__file__).resolve().parent.parent / "docs" / "canvis.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="cal Node")

PROVA = r"""
const C = require(process.argv[1]).Canvis;
const f = {estat: 'Redacció', normativa: {punts: [{id: 'A.1', estat: 'AC', estat_expr: 'x', quantitatiu: true}]},
           pendents: [{text: 'p1', resolt: false}], titular: {telefon: '611'}, historial: []};
const cs = [
  {id: 1, tipus: 'set', ruta: ['normativa', 'punts', {id: 'A.1'}, 'estat'], valor: 'NC', abans: 'AC', desc: 'Normativa A.1'},
  {id: 2, tipus: 'afegir', ruta: ['pendents'], valor: {text: 'p2', resolt: false}, desc: 'Pendent nou'},
  {id: 3, tipus: 'set', ruta: ['pendents', {text: 'p2'}, 'resolt'], valor: true, abans: false, desc: 'Pendents'},
  {id: 4, tipus: 'set', ruta: ['titular', 'telefon'], valor: '600', abans: '622', desc: 'Titular'},
  {id: 5, tipus: 'set', ruta: ['titular', 'correu'], valor: 'a@b.c', abans: undefined, desc: 'Titular'}];
const r = C.aplicarTots(f, cs);
const r2 = C.aplicarTots(f, cs);
console.log(JSON.stringify({fets: r.fets.map(c => c.id), conflictes: r.conflictes.map(x => [x.canvi.id, x.ara]),
  r2fets: r2.fets.map(c => c.id), f: f,
  err: C.errorPunt({estat: 'C', quantitatiu: true, valor_projecte: '3', font: ''}),
  na: C.errorPunt({estat: 'NA', justificacio: ''}), ok: C.errorPunt({estat: 'C', quantitatiu: false})}));
"""


def test_canvis_web():
    r = subprocess.run(["node", "-e", PROVA, str(CANVIS)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert d["fets"] == [1, 2, 3, 5]
    assert d["conflictes"] == [[4, "611"]]          # el PC l'ha canviat: no se sobreescriu
    assert d["r2fets"] == []                         # tornar a enviar no duplica res
    p = d["f"]["normativa"]["punts"][0]
    assert p["estat"] == "NC" and "estat_expr" not in p
    assert d["f"]["pendents"] == [{"text": "p1", "resolt": False}, {"text": "p2", "resolt": True}]
    assert d["f"]["titular"] == {"telefon": "611", "correu": "a@b.c"}
    assert d["err"] and d["na"] and d["ok"] == ""

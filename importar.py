# -*- coding: utf-8 -*-
"""Importació inicial: crea la fitxa JSON de cada expedient a partir del que ja hi ha.

    python importar.py          mostra l'informe i pregunta si s'escriu
    python importar.py --si     escriu sense preguntar

Fonts:
- Expedients amb generadors (2638): dades.py i normativa.py, llegits amb `ast` (sense executar-los)
  per a les dades i les plantilles de text, i executats en un procés a part (només s'importen; no
  dibuixen ni escriuen res) per als valors calculats: superfícies, ocupació, potències i el text
  final de la normativa.
- Expedients sense generadors (2601): el 00_LLEGEIX-ME.txt i la taula d'expedients de CLAUDE.md.
- Honoraris: l'xlsx de la carpeta compartida (només lectura).
- Catàleg de normativa: 03 - NORMATIVA BCN\\00_CHECKLIST_NORMATIVA_vN.xlsx (la N més alta).

No escriu res fins que es confirma. No sobreescriu cap fitxa que ja existeixi.
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import bd
import carpeta as C
import derivats
import model
from config import Config, carregar

# ================================================================ utilitats


def normalitza(text: str) -> str:
    """Minúscules, sense accents ni puntuació (per comparar etiquetes i textos)."""
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9.%/]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def es_expr(v) -> bool:
    return isinstance(v, dict) and set(v) == {"expr"}


# ================================================================ lectura de dades.py amb ast

class Avaluador:
    """Avalua les assignacions de primer nivell d'un .py sense executar-lo. El que no és un literal
    (càlculs, geometria) es desa com a {"expr": "..."}."""

    def __init__(self, font: str):
        self.font = font
        self.linies = font.splitlines()
        self.env: dict = {}
        self.comentaris: dict = {}
        arbre = ast.parse(font)
        for node in arbre.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                nom = node.targets[0].id
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value:
                nom = node.target.id
            else:
                continue
            self.env[nom] = self.val(node.value, nom)
            lin = self.linies[node.lineno - 1] if node.lineno - 1 < len(self.linies) else ""
            if node.end_lineno == node.lineno and "#" in lin:
                com = self._comentari(lin)
                if com:
                    self.comentaris[nom] = com

    @staticmethod
    def _comentari(linia: str) -> str:
        """Text després del # (si el # no és dins d'una cadena)."""
        cometa = None
        for i, ch in enumerate(linia):
            if cometa:
                if ch == cometa:
                    cometa = None
            elif ch in "'\"":
                cometa = ch
            elif ch == "#":
                return linia[i + 1:].strip()
        return ""

    def val(self, node, nom_actual: str = ""):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            return [self.val(e) for e in node.elts]
        if isinstance(node, ast.Dict) and None not in node.keys:
            return {self.val(k): self.val(v) for k, v in zip(node.keys, node.values)}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            v = self.val(node.operand)
            if isinstance(v, (int, float)):
                return -v if isinstance(node.op, ast.USub) else v
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict"
                and not node.args and all(k.arg for k in node.keywords)):
            return {k.arg: self.val(k.value) for k in node.keywords}
        if isinstance(node, ast.Name) and node.id in self.env:
            v = self.env[node.id]
            return {"expr": node.id} if es_expr(v) else v
        return {"expr": ast.unparse(node)}


# ================================================================ plantilles de normativa.py

def plantilla(node) -> tuple[str, bool]:
    """Text d'un element de normativa.py com a plantilla: (text, té_expressions)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.replace("{", "{{").replace("}", "}}"), False
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append(str(v.value).replace("{", "{{").replace("}", "}}"))
            else:  # FormattedValue
                expr = ast.unparse(v.value)
                if v.conversion == ord("r"):
                    expr = f"repr({expr})"
                elif v.conversion == ord("a"):
                    expr = f"ascii({expr})"
                if v.format_spec is not None:
                    spec, _ = plantilla(v.format_spec)
                    expr = f"format({expr}, {spec.replace('{{', '{').replace('}}', '}')!r})"
                parts.append("{" + expr + "}")
        return "".join(parts), True
    return "{" + ast.unparse(node) + "}", True


@dataclass
class FontNormativa:
    aplicacio: list = field(default_factory=list)  # [(norma, àmbit, aplica, motiu, apartat)] plantilles
    blocs: dict = field(default_factory=dict)  # clau -> (apartat, títol, [files de nodes])
    ordre: list = field(default_factory=list)


def llegir_normativa_ast(font: str) -> FontNormativa:
    arbre = ast.parse(font)
    out = FontNormativa()
    for node in arbre.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        t = node.targets[0]
        if isinstance(t, ast.Name) and t.id == "APLICACIO" and isinstance(node.value, (ast.List, ast.Tuple)):
            out.aplicacio = [list(fila.elts) for fila in node.value.elts if isinstance(fila, (ast.Tuple, ast.List))]
        elif isinstance(t, ast.Name) and t.id == "ORDRE" and isinstance(node.value, (ast.List, ast.Tuple)):
            out.ordre = [e.value for e in node.value.elts if isinstance(e, ast.Constant)]
        elif (isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "N"
              and isinstance(node.value, ast.Tuple) and len(node.value.elts) == 3):
            clau = t.slice.value if isinstance(t.slice, ast.Constant) else ast.literal_eval(t.slice)
            ap, titol, files = node.value.elts
            files_nodes = [list(f.elts) for f in files.elts] if isinstance(files, (ast.List, ast.Tuple)) else []
            out.blocs[clau] = (ap.value if isinstance(ap, ast.Constant) else ast.unparse(ap),
                               titol.value if isinstance(titol, ast.Constant) else ast.unparse(titol),
                               files_nodes)
    return out


# ================================================================ valors calculats (procés a part)

_SCRIPT_CALCUL = r'''
import sys, os, json
sys.dont_write_bytecode = True
d = sys.argv[1]
sys.path.insert(0, d)
os.chdir(d)
out = {"errors": [], "valors": {}}
def fi():
    print("@@JSON@@" + json.dumps(out, ensure_ascii=False, default=str))
    sys.exit(0)
try:
    import dades as D
except Exception as e:
    out["errors"].append("dades.py: %s: %s" % (type(e).__name__, e)); fi()
for n in dir(D):
    v = getattr(D, n)
    if n.isupper() and isinstance(v, (int, float, str, bool)):
        out["valors"][n] = v
try:
    out["ocupacio"] = D.ocupacio()[1]
except Exception as e:
    out["errors"].append("ocupacio(): %s" % e)
try:
    out["potencies"] = list(D.potencies())
except Exception as e:
    out["errors"].append("potencies(): %s" % e)
try:
    import normativa as N
    out["normativa"] = {
        "aplicacio": [list(r) for r in N.APLICACIO],
        "blocs": {k: [v[0], v[1], [list(r) for r in v[2]]] for k, v in N.N.items()},
    }
except Exception as e:
    out["errors"].append("normativa.py: %s: %s" % (type(e).__name__, e))
fi()
'''


def ordres_python(cfg: Config) -> list[list[str]]:
    if cfg.python_generadors:
        p = cfg.python_generadors
        return [[p] if Path(p).exists() else p.split()]
    # primer el del gestor, que té les llibreries dels generadors (requirements.txt)
    return [[sys.executable], ["py", "-3"], ["python"]]


def calcular_amb_generadors(cfg: Config, dir_gen: Path) -> dict:
    """Importa dades.py i normativa.py en un procés a part i en retorna els valors calculats.
    Es prova cada Python disponible fins que un ho aconsegueix sense errors."""
    entorn = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    millor = {"errors": ["No s'ha pogut executar cap Python per als generadors"], "valors": {}}
    for ordre in ordres_python(cfg):
        try:
            r = subprocess.run([*ordre, "-B", "-c", _SCRIPT_CALCUL, str(dir_gen)], cwd=str(dir_gen),
                               capture_output=True, text=True, encoding="utf-8", timeout=180, env=entorn)
        except (OSError, subprocess.TimeoutExpired) as e:
            millor["errors"].append(f"{' '.join(ordre)}: {e}")
            continue
        marca = r.stdout.rfind("@@JSON@@")
        if marca < 0:
            millor["errors"].append(f"{' '.join(ordre)}: {r.stderr.strip()[-300:]}")
            continue
        res = json.loads(r.stdout[marca + 8:])
        res["python"] = " ".join(ordre)
        if not res["errors"]:
            return res
        if len(res["errors"]) < len(millor["errors"]) or "python" not in millor:
            millor = res
    return millor


# ================================================================ catàleg de normativa

RE_CHECKLIST = re.compile(r"^00_CHECKLIST_NORMATIVA_v(\d+)\.xlsx$", re.IGNORECASE)
COLS_CHECKLIST = ["codi", "norma", "article", "punt", "exigencia", "aplica_quan", "in_situ",
                  "planol", "memoria", "tramit_b", "text_carpeta"]


def troba_checklist(cfg: Config) -> Path | None:
    carpeta = cfg.carpeta_la / "03 - NORMATIVA BCN"
    if not carpeta.exists():
        return None
    cands = [(int(m[1]), f) for f in carpeta.iterdir()
             if (m := RE_CHECKLIST.match(f.name)) and not bd.es_ignorat(f.name)]
    return max(cands)[1] if cands else None


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def llegir_cataleg(fitxer: Path) -> tuple[dict, list[str]]:
    import openpyxl
    avisos = []
    wb = openpyxl.load_workbook(fitxer, data_only=True, read_only=True)
    ws = wb["Checklist"] if "Checklist" in wb.sheetnames else wb.worksheets[0]
    blocs, punts, capcalera, bloc_actual, vistos = [], [], False, "", set()
    for fila in ws.iter_rows(values_only=True):
        cel = [_text(v) for v in fila] + [""] * 11
        a = cel[0]
        if not capcalera:
            capcalera = normalitza(a) == "codi"
            continue
        if not a:
            continue
        m = re.match(r"^(\d+)\s*·\s*(.+)$", a)
        if m and not any(cel[1:11]):
            bloc_actual = m[1]
            blocs.append({"num": m[1], "titol": m[2].strip()})
            continue
        if re.match(r"^\d+\.\d+[a-z]?$", a):
            if isinstance(fila[0], float):
                avisos.append(f"El codi {a} és un número a l'Excel: comprova que no és «{a}0»")
            if a in vistos:
                avisos.append(f"Codi repetit al catàleg: {a}")
            vistos.add(a)
            p = dict(zip(COLS_CHECKLIST, cel[:11]))
            p["bloc"] = bloc_actual
            p["quantitatiu"] = model.es_quantitatiu(p["exigencia"])
            punts.append(p)
    normes = []
    if "Normes" in wb.sheetnames:
        capcalera = False
        for fila in wb["Normes"].iter_rows(values_only=True):
            cel = [_text(v) for v in fila] + [""] * 5
            if not capcalera:
                capcalera = normalitza(cel[0]) == "estat"
                continue
            if cel[0]:
                normes.append(dict(zip(["estat", "fitxer", "observacions", "apartat", "on_trobar"], cel[:5])))
    wb.close()
    m = RE_CHECKLIST.match(fitxer.name)
    if not capcalera and not punts:
        avisos.append("No s'ha trobat la fila de capçalera «Codi» al full Checklist")
    return {"versio": int(m[1]) if m else 0, "fitxer": fitxer.name, "importat": date.today().isoformat(),
            "blocs": blocs, "punts": punts, "normes": normes}, avisos


def _tokens(text: str) -> set[str]:
    buides = {"de", "la", "el", "i", "a", "les", "els", "en", "per", "amb", "que", "del", "dels", "d", "l",
              "s", "un", "una", "o", "es", "no", "si", "al", "als", "cal", "han", "ha", "ser", "sense", "-"}
    return {t for t in normalitza(text).split() if t not in buides}


# Bloc de normativa.py -> (blocs del catàleg on es busca, inici de la norma al catàleg). Evita enllaços
# entre normes diferents amb paraules iguals (p. ex. «DB SI 2» amb «DB HS 2»). Un bloc que no hi és
# es busca a tot el catàleg.
BLOC_CATALEG = {
    "OMAIIA": (("0", "1"), ""), "SI1": (("2",), "DB SI 1"), "SI2": (("2",), "DB SI 2"),
    "SI3": (("2",), "DB SI 3"), "SI4": (("2",), "DB SI 4"), "SI5": (("2",), "DB SI 5"),
    "SI6": (("2",), "DB SI 6"), "SUA": (("3",), "DB SUA"), "ACCESS": (("3",), ""), "HS": (("4",), "DB HS"),
    "HR": (("4",), "DB HR"), "ORCPCI": (("5",), ""), "UNE12845": (("6",), "UNE-EN 12845"),
    "UNE23007": (("6",), "UNE 23007"), "RIPCI": (("6",), ""), "OMA": (("7",), ""), "OUPU": (("8",), ""),
    "OECCAB": (("9",), ""), "RESIDUS": (("10",), ""), "SST": (("11",), ""), "REBT": (("12",), "REBT"),
    "RITE": (("12",), "RITE"),
}


def _candidats_del_bloc(cands: list, bloc: str) -> list:
    if bloc not in BLOC_CATALEG:
        return cands
    nums, norma = BLOC_CATALEG[bloc]
    pref = normalitza(norma)
    return [x for x in cands if x[0].get("bloc") in nums and (not pref or normalitza(x[0]["norma"]).startswith(pref))]


def assignar_codis(punts: list[dict], titols_bloc: dict, cataleg: dict) -> int:
    """Enllaça cada punt de l'expedient amb el punt del catàleg que hi encaixa (si n'hi ha un de
    clar), buscant només a la mateixa norma (BLOC_CATALEG). Retorna quants s'han enllaçat."""
    tots = [(c, _tokens(f"{c['norma']} {c['article']} {c['punt']}"), _tokens(c["exigencia"]),
             _tokens(c["norma"])) for c in cataleg.get("punts", [])]
    n = 0
    for p in punts:
        if p.get("codi"):
            continue
        cands = _candidats_del_bloc(tots, p["bloc"])
        ref = _tokens(p["referencia"] + " " + titols_bloc.get(p["bloc"], ""))
        exi = _tokens(p["exigencia"])
        tb = _tokens(titols_bloc.get(p["bloc"], ""))
        punts_c = []
        for c, t_ref, t_exi, t_norma in cands:
            s1 = len(ref & t_ref) / max(1, len(ref | t_ref))
            s2 = len(exi & t_exi) / max(1, len(exi | t_exi))
            s = 0.6 * s1 + 0.4 * s2 + (0.15 if tb and tb <= t_norma else 0)
            punts_c.append((s, c["codi"]))
        punts_c.sort(reverse=True)
        llindar = 0.25 if p["bloc"] in BLOC_CATALEG else 0.35  # dins la mateixa norma n'hi ha prou amb menys
        if punts_c and punts_c[0][0] >= llindar and (len(punts_c) == 1 or punts_c[0][0] - punts_c[1][0] >= 0.05):
            p["codi"] = punts_c[0][1]
            n += 1
    return n


def punts_del_cataleg(cataleg: dict) -> list[dict]:
    """Punts d'un expedient nou: tot el catàleg, sense revisar."""
    out = []
    for c in cataleg.get("punts", []):
        out.append(model.punt_buit(
            id=c["codi"], bloc=c["bloc"], codi=c["codi"],
            referencia=" ".join(x for x in (c["norma"], c["article"]) if x and x != "-"),
            exigencia=c["exigencia"], in_situ="" if c["in_situ"] == "-" else c["in_situ"],
            on_es_justifica=c.get("planol", ""), quantitatiu=c["quantitatiu"]))
    return out


# ================================================================ honoraris

def llegir_honoraris(fitxer: Path) -> tuple[dict, list[str]]:
    """{codi: honoraris} a partir del full «Honoraris». Les fórmules no calen: es recalculen."""
    import openpyxl
    avisos = []
    wb = openpyxl.load_workbook(fitxer, data_only=True, read_only=True)
    ws = wb["Honoraris"] if "Honoraris" in wb.sheetnames else wb.worksheets[0]
    cols, out = None, {}
    for fila in ws.iter_rows(values_only=True):
        if cols is None:
            if fila and normalitza(_text(fila[0])) == "codi":
                cols = {normalitza(_text(v)): i for i, v in enumerate(fila) if v is not None}
            continue
        codi = _text(fila[0])
        if not codi or normalitza(codi) == "total":
            if normalitza(codi) == "total":
                break
            continue

        def col(*noms):
            for nom in noms:
                for k, i in cols.items():
                    if k.startswith(nom) and i < len(fila):
                        return fila[i]
            return None

        def num(v, pct=False):
            if v in (None, "", "–", "-"):
                return 0.0
            try:
                x = float(v)
            except (TypeError, ValueError):
                avisos.append(f"{codi}: valor no numèric «{v}»")
                return 0.0
            return x / 100 if pct and x > 1 else x

        pct_s = num(col("% sergi"), pct=True) if col("% sergi") is not None else 0.9
        pct_a = col("% andrea")
        if pct_a is not None and abs(num(pct_a, pct=True) + pct_s - 1) > 0.001:
            avisos.append(f"{codi}: % Sergi + % Andrea no sumen el 100 %")
        cobraments = []
        for qui in model.QUI_COBRA:
            imp = num(col(f"cobrat realment {qui.lower()}"))
            if imp:
                cobraments.append({"data": "", "qui": qui, "import": imp,
                                   "concepte": f"Importat de l'xlsx d'honoraris ({date.today():%d/%m/%Y})"})
        h = {"base": num(col("base")), "irpf_pct": num(col("irpf %"), pct=True), "pct_sergi": pct_s,
             "any": 2000 + int(codi[:2]) if re.match(r"^\d{4}$", codi) else None,
             "concepte": _text(col("activitat")), "cobraments": cobraments}
        # si l'xlsx té els resultats de les fórmules desats, es comparen amb el càlcul del programa
        saldo_xlsx = col("saldo sergi")
        if isinstance(saldo_xlsx, (int, float)):
            calc = model.calcul_honoraris(h)["saldo"]["Sergi"]
            if abs(calc - saldo_xlsx) > 0.01:
                avisos.append(f"{codi}: el saldo d'en Sergi calculat ({calc}) no coincideix amb l'xlsx ({saldo_xlsx})")
        out[codi] = h
    wb.close()
    if cols is None:
        avisos.append("No s'ha trobat la fila de capçalera «Codi» al full Honoraris")
    return out, avisos


# ================================================================ CLAUDE.md

def llegir_taula_claude(cfg: Config) -> dict:
    """{codi: {"establiment": ..., "estat": ...}} de la taula de l'apartat 8 de CLAUDE.md."""
    f = cfg.carpeta_la / "CLAUDE.md"
    if not f.exists():
        return {}
    out, dins = {}, False
    for linia in f.read_text(encoding="utf-8").splitlines():
        if linia.startswith("## "):
            dins = linia.startswith("## 8")
            continue
        m = re.match(r"^\|\s*(\d{4})\s*\|(.*?)\|(.*)\|\s*$", linia)
        if dins and m:
            out[m[1]] = {"establiment": m[2].strip(), "estat": m[3].strip()}
    return out


def estat_des_de_text(text: str, te_generadors: bool) -> tuple[str, str]:
    """(estat del gestor, data de registre AAAA-MM-DD) a partir de «Presentat el 18/10/2026»,
    «PROJECTE ACABAT»..."""
    t = normalitza(text)
    registre = ""
    m = re.search(r"presentat el (\d{2})/(\d{2})/(\d{4})", t)
    if m:
        registre = f"{m[3]}-{m[2]}-{m[1]}"
    for clau, estat in (("tancat", "Tancat"), ("concedi", "Concedit"), ("requeriment", "Requeriment/esmena"),
                        ("esmena", "Requeriment/esmena"), ("presentat", "Presentat"),
                        ("acabat", "Pendent de signatures")):
        if clau in t:
            return estat, registre
    return ("Redacció" if te_generadors else "Encàrrec"), registre


def tramit_des_de_text(text: str) -> str:
    m = re.search(r"tr[àa]mit\s+([AB])\b", text, re.IGNORECASE)
    return m[1].upper() if m else ""


# ================================================================ expedient amb generadors

ETIQ_ESTABLIMENT = {
    "nom comercial": "nom_comercial", "activitat": "activitat_descripcio", "districte": "districte",
    "planta i numero de local": "planta_local", "referencia cadastral": "ref_cadastral",
    "situacio": "situacio", "cnae": "cnae", "epigraf municipal omaiia": "epigraf_omaiia",
    "tramit": "tramit_text", "especialitat oeccab": "especialitat_oeccab",
    "treballadors per torn": "treballadors_text", "horari": "horari", "consulta previa": "consulta_previa",
    "projecte d interiorisme": "interiorisme",
}
ETIQ_TITULAR = {
    "nom o rao social": "nom", "nif / nie": "nif", "telefon": "telefon", "correu electronic": "correu",
    "certificat digital o representacio": "certificat_o_representacio", "titol d ocupacio": "titol_ocupacio",
}
CLAUS_PROJECTE = {
    "activitat": ("establiment", "activitat"), "activitat_curta": ("establiment", "activitat_caixeti"),
    "nom_comercial": ("establiment", "nom_comercial"), "adreca": ("establiment", "adreca"),
    "adreca_curta": ("establiment", "adreca_curta"), "ref_cadastral": ("establiment", "ref_cadastral"),
    "local": ("establiment", "local"), "cp_municipi": ("establiment", "cp_municipi"),
    "districte": ("establiment", "districte"), "interiorisme": ("establiment", "interiorisme"),
    "titular": ("titular", "nom"), "titular_nif": ("titular", "nif"), "titular_domicili": ("titular", "domicili"),
    "titular_cp": ("titular", "cp"), "titular_municipi": ("titular", "municipi"),
    "titular_telefon": ("titular", "telefon"), "titular_correu": ("titular", "correu"),
    "representant": ("titular", "representant"), "representant_dni": ("titular", "representant_dni"),
    "titular_caixeti": ("titular", "nom_caixeti"),
}
CLAUS_DESPATX = {"projectista", "titulacio", "projectista_correu", "projectista_adreca", "projectista_carrer",
                 "projectista_cp", "despatx"}
# noms de dades.py que passen al JSON (la resta es queden a dades.py: geometria, CAD i càlculs)
NOMS_IMPORTATS = {"EXP", "CODI", "DATA_DOC", "TRAMIT", "PROJECTE", "TITULAR", "ESTABLIMENT", "ANNEXOS",
                  "SIGNAR", "PLANOLS", "MAQUINARIA", "MAQ_CURT", "ENLLUMENAT", "PENDENTS", "REMAB",
                  "REPRESENTACIO", "RESIDUS", "TREBALLADORS_TORN", "POT_CONTRACTADA", "COEF_SIMULTANEITAT",
                  "IGA_A", "ICP", "RISC_RUIXADORS", "CAFETERA_SENSE_AIGUA", "PENDENT"}
# textos genèrics que van al model de generadors, no a l'expedient
NOMS_GENERICS = {"AJUDA_TITULAR", "AJUDA_SIGNAR", "DADES_A_DEMANAR"}


def _posa(exp: dict, seccio: str, camp: str, valor, origen: str, etiqueta: str):
    """Omple un camp; si ja té un altre valor, el desa a «altres» (perquè no es perdi res)."""
    d = exp[seccio]
    if d.get(camp) in ("", None, [], False) or d.get(camp) == valor:
        d[camp] = valor
    else:
        d.setdefault("altres", []).append({"etiqueta": etiqueta, "valor": valor, "origen": origen})


def _bool_si(v) -> bool:
    return normalitza(str(v)).startswith("s")


def expedient_des_de_generadors(cfg: Config, codi: str, carpeta: Path, dir_gen: Path,
                                cataleg: dict | None) -> tuple[dict, list[str], dict]:
    """Retorna (expedient, avisos, despatx)."""
    avisos: list[str] = []
    exp = model.expedient_buit(codi, carpeta.name)
    av = Avaluador((dir_gen / "dades.py").read_text(encoding="utf-8"))
    env = av.env

    if str(env.get("EXP", codi)) != codi:
        avisos.append(f"dades.py diu EXP = {env.get('EXP')!r}, però la carpeta és {codi}")
    exp["codi_fitxers"] = env.get("CODI", "") if isinstance(env.get("CODI"), str) else ""
    exp["data_doc"] = env.get("DATA_DOC", "") if isinstance(env.get("DATA_DOC"), str) else ""
    exp["tramit"] = env.get("TRAMIT", "") if isinstance(env.get("TRAMIT"), str) else ""
    exp["versions"] = {k: v for k, v in env.items() if k.startswith("VERSIO") and isinstance(v, int)}

    # PROJECTE
    despatx = {}
    for k, v in (env.get("PROJECTE") or {}).items():
        if k in CLAUS_DESPATX:
            despatx[k] = v
        elif k in CLAUS_PROJECTE:
            sec, camp = CLAUS_PROJECTE[k]
            _posa(exp, sec, camp, v, "PROJECTE", k)
        else:
            exp["establiment"]["altres"].append({"etiqueta": k, "valor": v, "origen": "PROJECTE"})
    t, e = exp["titular"], exp["establiment"]
    t["tipus"] = "juridica" if re.search(r"\b(S\.?L\.?U?|S\.?A\.?U?|SCCL|S\.?C\.?P\.?|SLP)\b", t["nom"] or "") else (
        "fisica" if t["nom"] else "")

    # TITULAR (etiqueta, valor)
    for fila in env.get("TITULAR") or []:
        etiq, valor = fila[0], fila[1]
        n = normalitza(etiq)
        if n.startswith("domicili"):
            if valor != derivats.titular_domicili_complet(t):
                _posa(exp, "titular", "domicili_complet", valor, "TITULAR", etiq)
        elif n.startswith("representant"):
            if valor != derivats.titular_representant_text(t):
                t["altres"].append({"etiqueta": etiq, "valor": valor, "origen": "TITULAR"})
        elif n in ETIQ_TITULAR:
            _posa(exp, "titular", ETIQ_TITULAR[n], valor, "TITULAR", etiq)
        else:
            t["altres"].append({"etiqueta": etiq, "valor": valor, "origen": "TITULAR"})

    # ESTABLIMENT (etiqueta, valor)
    for fila in env.get("ESTABLIMENT") or []:
        etiq, valor = fila[0], fila[1]
        n = normalitza(etiq).replace("(", "").replace(")", "")
        n = re.sub(r"\s+", " ", n)
        if n == "adreca":
            if valor != derivats.establiment_adreca_completa(e):
                _posa(exp, "establiment", "adreca_completa", valor, "ESTABLIMENT", etiq)
        elif n.startswith("obrador"):
            parts = [p.strip() for p in str(valor).split("/")]
            if len(parts) == 3:
                e["obrador"], e["coccio"], e["degustacio"] = (_bool_si(p) for p in parts)
            if " / ".join("Sí" if b else "No" for b in (e["obrador"], e["coccio"], e["degustacio"])) != valor:
                e["altres"].append({"etiqueta": etiq, "valor": valor, "origen": "ESTABLIMENT"})
        elif n == "projectista":
            continue  # surt de despatx.json
        elif n in ETIQ_ESTABLIMENT:
            _posa(exp, "establiment", ETIQ_ESTABLIMENT[n], valor, "ESTABLIMENT", etiq)
        else:
            e["altres"].append({"etiqueta": etiq, "valor": valor, "origen": "ESTABLIMENT"})
    e["centre_comercial"] = bool(re.search(r"centre comercial", normalitza(
        f"{e['adreca']} {e['situacio']} {e['horari']}")))
    if isinstance(env.get("TREBALLADORS_TORN"), (int, float)):
        e["treballadors_torn"] = env["TREBALLADORS_TORN"]

    # documents
    for grup in env.get("ANNEXOS") or []:
        if len(grup) != 3:
            continue
        annex, titol, docs = grup
        for d in docs:
            d = list(d) + [""] * (6 - len(d))
            exp["documents_rebre"].append({
                "annex": annex, "annex_titol": titol, "document": d[0], "aporta": d[1],
                "aplica": _bool_si(d[2]), "estat": d[3], "obs": d[4],
                "fitxers": d[5] if isinstance(d[5], list) else ([d[5]] if d[5] else [])})
    for d in env.get("SIGNAR") or []:
        d = list(d) + [""] * (5 - len(d))
        exp["documents_signar"].append({"document": d[0], "model": d[1], "prepara": d[2], "estat": d[3],
                                        "fitxer": "", "obs": d[4]})
    for p in env.get("PLANOLS") or []:
        p = list(p) + [""] * (5 - len(p))
        exp["planols"].append({"codi": p[0], "tipus": p[1], "aplica": p[2], "full": p[3], "motiu": p[4]})

    # maquinària, enllumenat, instal·lacions, residus
    curt = {int(k) if str(k).isdigit() else k: v for k, v in (env.get("MAQ_CURT") or {}).items()}
    for m in env.get("MAQUINARIA") or []:
        m = list(m) + [None] * (7 - len(m))
        exp["maquinaria"].append({"n": m[0], "equip": m[1], "mides": m[2], "unitats": m[3], "kw": m[4],
                                  "situacio": m[5], "estimat": bool(m[6]), "nom_curt": curt.get(m[0], "")})
    for l in env.get("ENLLUMENAT") or []:
        exp["enllumenat"].append({"tipus": l[0], "unitats": l[1], "kw": l[2]})
    ins = exp["instal_lacions"]
    for nom, camp in (("POT_CONTRACTADA", "potencia_contractada_kw"), ("COEF_SIMULTANEITAT", "coef_simultaneitat"),
                      ("IGA_A", "iga_a"), ("ICP", "icp"), ("RISC_RUIXADORS", "risc_ruixadors"),
                      ("CAFETERA_SENSE_AIGUA", "cafetera_sense_aigua")):
        if nom in env and not es_expr(env[nom]):
            ins[camp] = env[nom]
    if isinstance(env.get("RESIDUS"), dict):
        exp["residus"] = env["RESIDUS"]

    # pendents
    for p in env.get("PENDENTS") or []:
        p = list(p) + [""] * (3 - len(p))
        exp["pendents"].append({"tema": p[0], "text": p[1], "gravetat": p[2], "resolt": False, "data": ""})

    # REMAB i representació: sense el que surt del titular i de l'establiment
    if isinstance(env.get("REMAB"), dict):
        exp["remab"] = derivats.treure_derivats(env["REMAB"], derivats.remab_derivats(exp))
    if isinstance(env.get("REPRESENTACIO"), dict):
        exp["representacio"] = derivats.treure_derivats(env["REPRESENTACIO"], derivats.representacio_derivats(exp))

    # comentaris de dades.py (hipòtesis, pendents de confirmar)
    exp["comentaris_dades"] = {k: v for k, v in av.comentaris.items() if k in NOMS_IMPORTATS}
    queden = sorted(k for k in env if k not in NOMS_IMPORTATS and k not in NOMS_GENERICS
                    and not k.startswith("VERSIO") and not k.startswith("_"))
    exp["calculats"]["queden_a_dades_py"] = queden

    # valors calculats i normativa avaluada
    calc = calcular_amb_generadors(cfg, dir_gen)
    for err in calc.get("errors", []):
        avisos.append(f"Càlcul amb els generadors: {err}")
    val = calc.get("valors", {})
    sup = exp["superficies"]
    sup.update({"util": val.get("SUP_UTIL"), "construida": val.get("SUP_CONSTRUIDA"),
                "neta_venda": val.get("SNV"), "ocupacio": calc.get("ocupacio")})
    if any(v is not None for v in (sup["util"], sup["construida"], sup["neta_venda"])):
        sup["origen"], sup["data"] = "generadors", date.today().isoformat()
    if calc.get("potencies"):
        ins["potencia_instal_lada_kw"] = calc["potencies"][2]
        ins["potencia_simultania_kw"] = calc["potencies"][3]
    exp["calculats"].update({"data": date.today().isoformat(), "python": calc.get("python", ""),
                             "valors": {k: v for k, v in val.items() if isinstance(v, (int, float))
                                        and not isinstance(v, bool)}})

    # normativa
    f_norm = dir_gen / "normativa.py"
    if f_norm.exists():
        importar_normativa(exp, f_norm.read_text(encoding="utf-8"), calc.get("normativa"), avisos)
        if cataleg:
            titols = {b["clau"]: b["titol"] for b in exp["normativa"]["blocs"]}
            n = assignar_codis(exp["normativa"]["punts"], titols, cataleg)
            avisos.append(f"Normativa: {n} de {len(exp['normativa']['punts'])} punts enllaçats amb un codi del "
                          "catàleg (la resta queden com a punts propis de l'expedient)")
    return exp, avisos, despatx


def importar_normativa(exp: dict, font: str, avaluada: dict | None, avisos: list[str]) -> None:
    fn = llegir_normativa_ast(font)
    norm = exp["normativa"]
    aval_apl = (avaluada or {}).get("aplicacio") or []
    for i, fila in enumerate(fn.aplicacio):
        textos = [plantilla(n)[0] for n in fila] + [""] * (5 - len(fila))
        if i < len(aval_apl):  # l'avaluada mana (les normes no haurien de tenir expressions)
            textos = [str(x) for x in aval_apl[i]] + [""] * (5 - len(aval_apl[i]))
        norm["normes"].append({"norma": textos[0], "ambit": textos[1], "aplica": textos[2],
                               "motiu": textos[3], "apartat": textos[4]})
    norm["ordre"] = fn.ordre
    aval_blocs = (avaluada or {}).get("blocs") or {}
    if not avaluada:
        avisos.append("Normativa importada només amb ast: el text calculat i els estats calculats no hi són "
                      "(els estats calculats queden com a «AC»)")
    for clau, (ap, titol, files) in fn.blocs.items():
        norm["blocs"].append({"clau": clau, "apartat": ap, "titol": titol})
        files_av = aval_blocs.get(clau, [None, None, []])[2]
        for i, fila in enumerate(files):
            fila = fila + [ast.Constant("")] * (5 - len(fila))
            av = files_av[i] if i < len(files_av) else None
            ref, exig, est, just, insitu = fila[:5]
            p = model.punt_buit(id=f"{clau}.{i + 1}", bloc=clau)
            calc = {}
            for camp, node, k in (("referencia", ref, 0), ("exigencia", exig, 1), ("justificacio", just, 3),
                                  ("in_situ", insitu, 4)):
                text, es_pl = plantilla(node)
                p[camp] = text
                if es_pl and av is not None:
                    calc[camp] = str(av[k])
            if isinstance(est, ast.Constant):
                p["estat"] = est.value
            else:
                p["estat_expr"] = ast.unparse(est)
                p["estat"] = str(av[2]) if av is not None else "AC"
            if calc:
                p["calculat"] = calc
            p["quantitatiu"] = model.es_quantitatiu(calc.get("exigencia", p["exigencia"]))
            norm["punts"].append(p)


# ================================================================ expedient sense generadors

CLAUS_LLEGEIXME = ["Adreça", "Ref. cadastral", "Titular", "Superfícies", "Potència", "Epígraf municipal",
                   "Assabentat d'obres", "Desnivell d'accés"]


def _num(text: str) -> float | None:
    try:
        return float(text.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def expedient_des_de_llegeixme(codi: str, carpeta: Path, fila_claude: dict | None) -> tuple[dict, list[str]]:
    avisos = []
    exp = model.expedient_buit(codi, carpeta.name)
    e, t = exp["establiment"], exp["titular"]
    exp["codi_fitxers"] = C.codi_fitxers(carpeta)
    if fila_claude and fila_claude.get("establiment"):
        exp["notes"] = f"CLAUDE.md: {fila_claude['establiment']}"
    m = re.match(r"^\d{4} - (.+)$", carpeta.name)
    e["activitat"] = m[1].split()[-1].capitalize() if m else ""
    f = carpeta / "00_LLEGEIX-ME.txt"
    text = f.read_text(encoding="utf-8", errors="replace") if f.exists() else ""
    if not text:
        avisos.append("Sense 00_LLEGEIX-ME.txt")
    primeres = "\n".join(text.splitlines()[:5])
    exp["tramit"] = tramit_des_de_text(primeres) or tramit_des_de_text((fila_claude or {}).get("estat", ""))
    m = re.search(r"[«\"“]([^»\"”]+)[»\"”]", text.splitlines()[0] if text else "")
    if m:
        e["nom_comercial"] = m[1].strip().title()
    notes = []
    for linia in text.splitlines():
        for clau in CLAUS_LLEGEIXME:
            if linia.startswith(clau):
                valor = linia[len(clau):].strip()
                if clau == "Adreça":
                    mm = re.match(r"^(.*?),?\s*(\d{5}\s+\S.*)$", valor)
                    e["adreca"], e["cp_municipi"] = (mm[1], mm[2]) if mm else (valor, "")
                elif clau == "Ref. cadastral":
                    e["ref_cadastral"] = valor
                elif clau == "Titular":
                    t["nom"] = valor
                    t["tipus"] = "juridica" if re.search(r"\b(S\.?L\.?U?|S\.?A\.?)\b", valor) else "fisica"
                elif clau == "Superfícies":
                    for patro, camp in ((r"([\d.,]+)\s*m²\s*útils", "util"), (r"([\d.,]+)\s*m²\s*construïts", "construida"),
                                        (r"([\d.,]+)\s*m²\s*de venda neta", "neta_venda")):
                        mm = re.search(patro, valor)
                        if mm:
                            exp["superficies"][camp] = _num(mm[1])
                    exp["superficies"]["origen"] = "00_LLEGEIX-ME.txt"
                elif clau == "Potència":
                    for patro, camp in ((r"([\d.,]+)\s*kW contractats", "potencia_contractada_kw"),
                                        (r"([\d.,]+)\s*kW instal·lats", "potencia_instal_lada_kw"),
                                        (r"([\d.,]+)\s*kW simultanis", "potencia_simultania_kw")):
                        mm = re.search(patro, valor)
                        if mm:
                            exp["instal_lacions"][camp] = _num(mm[1])
                elif clau == "Epígraf municipal":
                    e["epigraf_omaiia"] = valor
                else:
                    notes.append(f"{clau}: {valor}")
                break
    if notes:
        exp["notes"] = "\n".join(([exp["notes"]] if exp["notes"] else []) + notes)
    m = re.search(r"Estat:\s*(.+)", text)
    estat_text = (m[1] if m else "") + " " + (fila_claude or {}).get("estat", "")
    exp["estat"], exp["dates"]["registre"] = estat_des_de_text(estat_text, False)
    exp["dates"]["visites"] = C.visites(carpeta)
    return exp, avisos


# ================================================================ pla d'importació

@dataclass
class Element:
    codi: str
    carpeta: str
    origen: str
    exp: dict | None = None
    ja_existeix: bool = False
    avisos: list = field(default_factory=list)


@dataclass
class Pla:
    elements: list = field(default_factory=list)
    cataleg: dict | None = None
    cataleg_escriure: bool = False
    despatx: dict | None = None
    avisos: list = field(default_factory=list)


CAMPS_REVISATS = [("establiment", "nom_comercial"), ("establiment", "activitat"), ("establiment", "adreca"),
                  ("establiment", "ref_cadastral"), ("establiment", "epigraf_omaiia"),
                  ("establiment", "especialitat_oeccab"), ("establiment", "horari"), ("titular", "nom"),
                  ("titular", "nif"), ("titular", "domicili"), ("titular", "telefon"), ("titular", "correu"),
                  ("superficies", "util"), ("superficies", "construida"), ("superficies", "neta_venda"),
                  ("superficies", "ocupacio"), ("instal_lacions", "potencia_contractada_kw")]


def camps_buits(exp: dict) -> list[str]:
    buits = [f"{s}.{c}" for s, c in CAMPS_REVISATS if exp[s].get(c) in ("", None)]
    for k in ("tramit", "codi_fitxers"):
        if not exp.get(k):
            buits.append(k)
    for k in ("documents_signar", "documents_rebre", "pendents", "honoraris"):
        if k == "honoraris":
            if exp[k].get("base") is None:
                buits.append("honoraris")
        elif not exp[k]:
            buits.append(k)
    if not exp["normativa"]["punts"]:
        buits.append("normativa")
    return buits


def planificar(cfg: Config) -> Pla:
    """Prepara tot el que s'importaria, sense escriure res."""
    pla = Pla()
    # catàleg
    f_cat = troba_checklist(cfg)
    if f_cat:
        try:
            pla.cataleg, av = llegir_cataleg(f_cat)
            pla.avisos += [f"Catàleg: {a}" for a in av]
            actual = bd.llegir_json(cfg.fitxer_cataleg) if cfg.fitxer_cataleg.exists() else None
            pla.cataleg_escriure = actual is None or actual.get("versio") != pla.cataleg["versio"] or \
                actual.get("punts") != pla.cataleg["punts"]
        except Exception as e:  # noqa: BLE001 - es mostra a l'informe
            pla.avisos.append(f"Catàleg: no s'ha pogut llegir {f_cat.name}: {e}")
    else:
        pla.avisos.append("Catàleg: no es troba 03 - NORMATIVA BCN\\00_CHECKLIST_NORMATIVA_vN.xlsx")

    # honoraris
    honoraris = {}
    if cfg.honoraris_xlsx and cfg.honoraris_xlsx.exists():
        try:
            honoraris, av = llegir_honoraris(cfg.honoraris_xlsx)
            pla.avisos += [f"Honoraris: {a}" for a in av]
        except Exception as e:  # noqa: BLE001
            pla.avisos.append(f"Honoraris: no s'ha pogut llegir l'xlsx: {e}")
    else:
        pla.avisos.append(f"Honoraris: no es troba l'xlsx ({cfg.honoraris_xlsx}); es pot configurar a config.json")

    # expedients
    carpetes, av = C.carpetes_expedients(cfg)
    pla.avisos += av
    taula = llegir_taula_claude(cfg)
    for codi, carpeta in carpetes.items():
        el = Element(codi, carpeta.name, "", ja_existeix=bd.existeix(cfg, codi))
        dir_gen = C.dir_generadors(carpeta)
        try:
            if dir_gen:
                el.origen = "generadors (dades.py i normativa.py)"
                el.exp, el.avisos, despatx = expedient_des_de_generadors(cfg, codi, carpeta, dir_gen, pla.cataleg)
                fila = taula.get(codi, {})
                el.exp["estat"], el.exp["dates"]["registre"] = estat_des_de_text(fila.get("estat", ""), True)
                el.exp["dates"]["visites"] = C.visites(carpeta)
                if despatx:
                    if pla.despatx is None:
                        pla.despatx = despatx
                    elif despatx != pla.despatx:
                        pla.avisos.append(f"Les dades de la projectista de {codi} són diferents de les d'un altre "
                                          "expedient; es fan servir les primeres")
            else:
                el.origen = ("00_LLEGEIX-ME.txt i CLAUDE.md" if (carpeta / "00_LLEGEIX-ME.txt").exists()
                             else "carpeta sense dades (fitxa gairebé buida)")
                el.exp, el.avisos = expedient_des_de_llegeixme(codi, carpeta, taula.get(codi))
        except Exception as e:  # noqa: BLE001
            el.origen, el.exp = "error", None
            el.avisos.append(f"No s'ha pogut importar: {type(e).__name__}: {e}")
        if el.exp is not None and codi in honoraris:
            el.exp["honoraris"] = honoraris.pop(codi)
        pla.elements.append(el)
    for codi in honoraris:
        pla.avisos.append(f"Honoraris: l'encàrrec {codi} no té carpeta d'expedient; no s'importa")
    if cfg.fitxer_despatx.exists():
        pla.despatx = None  # ja hi és: no es toca
    return pla


def _xifra(v) -> str:
    if v is None or v == "":
        return "?"
    if isinstance(v, float):
        return f"{v:.2f}".replace(".", ",")
    return str(v)


def informe(pla: Pla) -> str:
    L = ["INFORME D'IMPORTACIÓ (encara no s'ha escrit res)", ""]
    for el in pla.elements:
        if el.exp is None:
            L.append(f"■ {el.codi} · {el.carpeta}: NO ES POT IMPORTAR")
        elif el.ja_existeix:
            L.append(f"■ {el.codi} · {el.carpeta}: ja té fitxa; no es toca")
            continue
        else:
            x = el.exp
            np_ = len(x["normativa"]["punts"])
            L.append(f"■ {el.codi} · {el.carpeta}")
            L.append(f"  Font: {el.origen}")
            L.append(f"  Estat: {x['estat']} · tràmit {x['tramit'] or '?'} · fitxers {x['codi_fitxers'] or '?'}")
            L.append(f"  Titular: {x['titular']['nom'] or '-'} · {x['establiment']['nom_comercial'] or '-'}")
            s = x["superficies"]
            L.append(f"  Superfícies: útil {_xifra(s['util'])} · construïda {_xifra(s['construida'])} · "
                     f"venda neta {_xifra(s['neta_venda'])} m² · ocupació {_xifra(s['ocupacio'])} persones"
                     + (f"  (font: {s['origen']})" if s["origen"] else ""))
            L.append(f"  Importat: {len(x['documents_signar'])} per signar · {len(x['documents_rebre'])} per rebre · "
                     f"{len(x['pendents'])} pendents · {len(x['normativa']['normes'])} normes · {np_} punts de normativa · "
                     f"{len(x['maquinaria'])} equips · {len(x['planols'])} plànols")
            h = x["honoraris"]
            if h.get("base") is not None:
                c = model.calcul_honoraris(h)
                L.append(f"  Honoraris: base {model.euros(c['base'])} · net {model.euros(c['net'])} · "
                         f"saldo Sergi {model.euros(c['saldo']['Sergi'])}")
            buits = camps_buits(x)
            if buits:
                L.append(f"  Queda buit: {', '.join(buits)}")
            queden = x["calculats"].get("queden_a_dades_py")
            if queden:
                L.append(f"  Es queda a dades.py (geometria, CAD i càlculs): {', '.join(queden)}")
        for a in el.avisos:
            L.append(f"  ! {a}")
        L.append("")
    if pla.cataleg:
        c = pla.cataleg
        estat = "s'escriurà" if pla.cataleg_escriure else "ja al dia; no es toca"
        L.append(f"■ Catàleg de normativa: {c['fitxer']} (v{c['versio']}) · {len(c['blocs'])} blocs · "
                 f"{len(c['punts'])} punts · {len(c['normes'])} normes al full Normes · {estat}")
    if pla.despatx:
        L.append(f"■ Dades del despatx (projectista): s'escriuran a despatx.json ({pla.despatx.get('projectista', '')})")
    if pla.avisos:
        L.append("")
        L.append("Avisos:")
        L += [f"  ! {a}" for a in pla.avisos]
    return "\n".join(L)


def executar(cfg: Config, pla: Pla) -> list[str]:
    """Escriu el que s'ha planificat. Mai sobreescriu una fitxa existent."""
    fet = []
    for el in pla.elements:
        if el.exp is None or el.ja_existeix or bd.existeix(cfg, el.codi):
            continue
        bd.crear(cfg, el.exp, f"Importació inicial ({el.origen})", validar_punts=False)
        fet.append(f"Fitxa {el.codi} creada")
    if pla.cataleg and pla.cataleg_escriure:
        bd.desar_fitxer_dades(cfg, cfg.fitxer_cataleg, pla.cataleg, "cataleg")
        fet.append(f"Catàleg v{pla.cataleg['versio']} desat")
    if pla.despatx and not cfg.fitxer_despatx.exists():
        bd.escriure_atomic(cfg.fitxer_despatx, pla.despatx)
        fet.append("despatx.json creat")
    return fet


def main(argv: list[str]) -> int:
    cfg = carregar()
    print(f"Carpeta LA: {cfg.carpeta_la}")
    print(f"Base de dades: {cfg.carpeta_dades}\n")
    pla = planificar(cfg)
    print(informe(pla))
    print()
    if "--si" not in argv:
        resposta = input("Vols escriure-ho a la base de dades? (s/N) ").strip().lower()
        if resposta not in ("s", "si", "sí"):
            print("No s'ha escrit res.")
            return 0
    for linia in executar(cfg, pla):
        print("✓", linia)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

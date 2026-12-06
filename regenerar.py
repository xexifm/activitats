# -*- coding: utf-8 -*-
"""Regenera els documents d'un expedient amb els seus generadors i en fa versions noves.

Dos passos, com «Nou expedient»:
1. generar(): executa els generadors de l'expedient cap a una carpeta temporal (fora del Drive) i
   compara cada document amb el vigent pel contingut (no per la data). No toca res de l'expedient.
2. aplicar(): només per als documents que han canviat i després de la confirmació d'en Sergi:
   el vigent va a «05 - Antic» i el nou ocupa el seu lloc com a versió següent. Mai se sobreescriu res.

Nom del document nou:
- vigent «AANN_ADREÇA_TIPUS_vN.ext»  -> «..._vN+1.ext»; el vigent a «05 - Antic\\» amb el mateix nom.
- vigent sense número (projecte acabat) -> el mateix nom; el vigent a «05 - Antic\\AAAA-MM-DD_abans_regenerar\\».
- sense vigent -> «..._v1.ext».
No es regeneren la memòria, el certificat ni el PDF conjunt (es fan a part).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field, asdict
from pathlib import Path

ANTIC = "05 - Antic"
TREBALL = "03 - Treball intern"
DOC_CLIENT = "02 - Documentació client"
TEMP = Path(tempfile.gettempdir()) / "gestor-llicencies-regenera"


@dataclass
class Recepta:
    tipus: str                 # DADES, CAD, PLANOLS...
    ext: str
    lloc: str = ""             # "" = arrel de l'expedient; si no, subcarpeta
    script: str = ""


RECEPTES = [
    Recepta("DADES", "xlsx", script="xlsx.py"),
    Recepta("CAD", "dxf", script="cad.py"),
    Recepta("PLANOLS", "pdf", script="render.py"),
    Recepta("REMAB", "pdf", script="remab.py"),
    Recepta("REPRESENTACIO", "pdf", script="representacio.py"),
    Recepta("TREBALL_INTERN", "docx", lloc=TREBALL, script="treball.py"),
    Recepta("TREBALL_INTERN", "pdf", lloc=TREBALL, script=""),   # surt del .docx (Word)
    Recepta("ANNEXOS", "pdf", script="annexos.py"),
]


@dataclass
class Resultat:
    tipus: str
    ext: str
    estat: str                       # «nou», «canviat», «igual», «error», «no aplica»
    detall: str = ""
    vigent: str = ""                 # ruta relativa a l'expedient
    desti: str = ""                  # ruta relativa del document nou
    antic: str = ""                  # on va el vigent
    generat: str = ""                # fitxer a la carpeta temporal
    mostra: list = field(default_factory=list)

    @property
    def nom(self) -> str:
        return f"{self.tipus}.{self.ext}"


# ------------------------------------------------------------------------------------------ noms
def _re_doc(codi_fitxers: str, tipus: str, ext: str) -> re.Pattern:
    return re.compile(rf"^{re.escape(codi_fitxers)}_{tipus}(?:_v(\d+))?\.{ext}$", re.IGNORECASE)


def vigent(carpeta: Path, codi_fitxers: str, r: Recepta) -> tuple[Path | None, int | None]:
    """Document vigent del tipus (el de número més alt; un sense número compta com a vigent)."""
    lloc = carpeta / r.lloc if r.lloc else carpeta
    if not lloc.exists():
        return None, None
    rx = _re_doc(codi_fitxers, r.tipus, r.ext)
    millor, n_millor = None, -1
    for f in lloc.iterdir():
        m = rx.match(f.name)
        if m and f.is_file():
            n = int(m[1]) if m[1] else 0
            if n > n_millor:
                millor, n_millor = f, n
    if millor is None:
        return None, None
    return millor, (n_millor or None)


def destins(carpeta: Path, codi_fitxers: str, r: Recepta, avui: str) -> tuple[Path | None, Path, Path | None]:
    """(vigent, nom del nou, on va el vigent)."""
    v, n = vigent(carpeta, codi_fitxers, r)
    lloc = carpeta / r.lloc if r.lloc else carpeta
    if v is None:
        return None, lloc / f"{codi_fitxers}_{r.tipus}_v1.{r.ext}", None
    if n is None:
        return v, v, carpeta / ANTIC / f"{avui}_abans_regenerar" / v.name
    return v, lloc / f"{codi_fitxers}_{r.tipus}_v{n + 1}.{r.ext}", carpeta / ANTIC / v.name


# ------------------------------------------------------------------------------------ comparació
def _cont_xlsx(f: Path):
    import openpyxl
    wb = openpyxl.load_workbook(f)
    out = {}
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                fill = c.fill.fgColor.rgb if c.fill and c.fill.fgColor else None
                if c.value is not None or fill not in (None, "00000000"):
                    out[f"{ws.title}!{c.coordinate}"] = (c.value, fill, c.font.b if c.font else None)
    return out


def _cont_pdf(f: Path):
    from pypdf import PdfReader
    return [p.extract_text() for p in PdfReader(str(f)).pages]


def _cont_docx(f: Path):
    import docx
    d = docx.Document(str(f))
    return [p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells]


def _cont_dxf(f: Path):
    import ezdxf
    d = ezdxf.readfile(str(f))
    out = []
    for lay in d.layouts:
        for e in lay:
            t = e.dxftype()
            if t in ("TEXT", "MTEXT"):
                out.append((lay.name, t, e.dxf.layer, e.dxf.text if t == "TEXT" else e.text,
                            tuple(round(x, 4) for x in e.dxf.insert)))
            elif t == "INSERT":
                out.append((lay.name, t, e.dxf.layer, e.dxf.name, tuple(round(x, 4) for x in e.dxf.insert)))
            elif t == "LINE":
                out.append((lay.name, t, e.dxf.layer, tuple(round(x, 4) for x in e.dxf.start),
                            tuple(round(x, 4) for x in e.dxf.end)))
            elif t == "LWPOLYLINE":
                out.append((lay.name, t, e.dxf.layer, tuple(tuple(round(x, 4) for x in p) for p in e.get_points("xy"))))
            else:
                out.append((lay.name, t, e.dxf.layer))
    return sorted(map(str, out))


CONTINGUT = {"xlsx": _cont_xlsx, "pdf": _cont_pdf, "docx": _cont_docx, "dxf": _cont_dxf}


def diferencies(a: Path, b: Path, ext: str) -> list[str]:
    """Diferències de contingut entre dos documents (llista buida = iguals). Si no es poden llegir,
    es comparen els bytes."""
    try:
        x, y = CONTINGUT[ext](a), CONTINGUT[ext](b)
    except Exception:  # noqa: BLE001  (document que no es pot llegir: es compara byte a byte)
        return [] if a.read_bytes() == b.read_bytes() else ["el fitxer és diferent"]
    if isinstance(x, dict):
        return [f"{k}: «{_curt(x.get(k, (None,))[0])}» → «{_curt(y.get(k, (None,))[0])}»"
                for k in sorted(set(x) | set(y)) if x.get(k) != y.get(k)]
    difs = []
    for i, (p, q) in enumerate(zip(x, y)):
        if p != q:
            j = next((j for j in range(min(len(p), len(q))) if p[j] != q[j]), min(len(p), len(q)))
            difs.append(f"[{i + 1}] «…{_curt(p[max(0, j - 30):j + 50])}» → «…{_curt(q[max(0, j - 30):j + 50])}»")
    if len(x) != len(y):
        difs.append(f"{len(x)} → {len(y)} elements")
    return difs


def _curt(v, n: int = 90) -> str:
    s = "" if v is None else str(v).replace("\n", " ")
    return s if len(s) <= n else s[:n] + "…"


# ------------------------------------------------------------------------------------- execució
def _model(carpeta_la: Path, prefix: str) -> Path | None:
    models = carpeta_la / "02 - MODELS"
    trobats = []
    for f in models.glob(prefix + "_v*.pdf"):
        m = re.search(r"_v(\d+)\.pdf$", f.name)
        if m:
            trobats.append((int(m[1]), f))
    return max(trobats)[1] if trobats else None


def _python(cfg) -> list[str]:
    return [cfg.python_generadors] if cfg.python_generadors else [sys.executable]


def _executa(cfg, gen: Path, args: list[str], log: list[str]) -> bool:
    ordre = _python(cfg) + ["-B"] + args
    env = {**__import__("os").environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        p = subprocess.run(ordre, cwd=gen, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=600, env=env)
    except subprocess.TimeoutExpired:
        log.append(f"{args[0]}: ha tardat massa")
        return False
    if p.returncode != 0:
        log.append(f"{args[0]}: " + (p.stderr.strip().splitlines() or ["error"])[-1])
        return False
    return True


def word_a_pdf(docx: Path, pdf: Path) -> str | None:
    """Exporta un .docx a PDF amb el Word (Windows). Retorna l'error o None."""
    script = (
        "$w = New-Object -ComObject Word.Application; $w.Visible = $false; "
        "try { $d = $w.Documents.Open($env:DOCX, $false, $true); $d.ExportAsFixedFormat($env:PDF, 17); "
        "$d.Close($false) } finally { $w.Quit() }"
    )
    env = {**__import__("os").environ, "DOCX": str(docx), "PDF": str(pdf)}
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], env=env,
                           capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"no s'ha pogut fer el PDF amb el Word ({e})"
    if p.returncode != 0 or not pdf.exists():
        return "no s'ha pogut fer el PDF amb el Word: " + (p.stderr.strip().splitlines() or ["error"])[-1]
    return None


def aplica_recepta(exp: dict, carpeta: Path, codi_fitxers: str, r: Recepta) -> str | None:
    """None si s'ha de generar; si no, el motiu pel qual no."""
    if r.tipus == "ANNEXOS" and exp.get("tramit") != "B":
        return "només per al tràmit B"
    if r.tipus == "REMAB":
        te_remab = any("REMAB" in (d.get("document") or "").upper() for d in exp.get("documents_signar", []))
        if not te_remab and vigent(carpeta, codi_fitxers, r)[0] is None:
            return "l'activitat no porta REMAB"
    return None


def generar(cfg, exp: dict, carpeta: Path, sortida: Path | None = None,
            nomes: set[str] | None = None) -> tuple[Path, list[Resultat], list[str]]:
    """Genera a una carpeta temporal i compara amb els vigents. No toca l'expedient."""
    gen = carpeta / TREBALL / "Generadors"
    codi_fitxers = exp.get("codi_fitxers") or ""
    if sortida is None:
        TEMP.mkdir(parents=True, exist_ok=True)
        sortida = Path(tempfile.mkdtemp(prefix=f"{exp['codi']}-", dir=TEMP))
    avui = dt.date.today().isoformat()
    log: list[str] = []
    res: list[Resultat] = []
    out = lambda r: sortida / f"{r.tipus}.{r.ext}"  # noqa: E731
    fets: dict[str, bool] = {}

    def args_de(r: Recepta) -> list[str] | str:
        if r.script == "xlsx.py":
            return ["xlsx.py", str(out(r))]
        if r.script == "cad.py":
            return ["cad.py", str(out(r))]
        if r.script == "render.py":
            return ["render.py", str(sortida / "CAD.dxf"), str(out(r))] if fets.get("CAD.dxf") else \
                "no s'ha pogut generar el CAD"
        if r.script == "remab.py":
            m = _model(cfg.carpeta_la, "MODEL_REMAB")
            return ["remab.py", str(m), str(out(r))] if m else "falta el model a 02 - MODELS"
        if r.script == "representacio.py":
            tipus = "JURIDICA" if exp.get("titular", {}).get("tipus") == "juridica" else "FISICA"
            m = _model(cfg.carpeta_la, f"MODEL_REPRESENTACIO_PERSONA_{tipus}")
            return ["representacio.py", str(m), str(out(r))] if m else "falta el model a 02 - MODELS"
        if r.script == "treball.py":
            v, _ = vigent(carpeta, codi_fitxers, r)
            if v is None:
                return "cal un TREBALL_INTERN vigent com a plantilla"
            if not fets.get("DADES.xlsx"):
                return "no s'ha pogut generar el DADES"
            return ["treball.py", str(v), str(sortida / "DADES.xlsx"), str(out(r))]
        if r.script == "annexos.py":
            return ["annexos.py", str(carpeta / DOC_CLIENT), str(out(r))]
        return "sense script"

    for r in RECEPTES:
        nom = f"{r.tipus}.{r.ext}"
        if nomes is not None and nom not in nomes:
            continue
        motiu = aplica_recepta(exp, carpeta, codi_fitxers, r)
        if motiu:
            res.append(Resultat(r.tipus, r.ext, "no aplica", motiu))
            continue
        if r.tipus == "TREBALL_INTERN" and r.ext == "pdf":
            if not fets.get("TREBALL_INTERN.docx"):
                res.append(Resultat(r.tipus, r.ext, "error", "no s'ha pogut generar el .docx"))
                continue
            err = word_a_pdf(sortida / "TREBALL_INTERN.docx", out(r))
            if err:
                res.append(Resultat(r.tipus, r.ext, "error", err))
                continue
        else:
            if not (gen / r.script).exists():
                res.append(Resultat(r.tipus, r.ext, "no aplica", f"l'expedient no té {r.script}"))
                continue
            a = args_de(r)
            if isinstance(a, str):
                res.append(Resultat(r.tipus, r.ext, "error", a))
                continue
            n_log = len(log)
            if not _executa(cfg, gen, a, log) or not out(r).exists():
                res.append(Resultat(r.tipus, r.ext, "error", "; ".join(log[n_log:]) or "no ha sortit el fitxer"))
                continue
        fets[nom] = True
        v, desti, antic = destins(carpeta, codi_fitxers, r, avui)
        rel = lambda p: str(p.relative_to(carpeta)) if p else ""  # noqa: E731
        if v is None:
            res.append(Resultat(r.tipus, r.ext, "nou", "no hi havia cap versió", "", rel(desti), "", str(out(r))))
            continue
        difs = diferencies(v, out(r), r.ext)
        estat = "canviat" if difs else "igual"
        res.append(Resultat(r.tipus, r.ext, estat, f"{len(difs)} diferències" if difs else "", rel(v), rel(desti),
                            rel(antic), str(out(r)), difs[:8]))
    _parelles(res)
    (sortida / "pla.json").write_text(json.dumps({"codi": exp["codi"], "carpeta": str(carpeta),
                                                  "resultats": [asdict(x) for x in res]}, ensure_ascii=False,
                                                 indent=1), encoding="utf-8")
    return sortida, res, log


def _parelles(res: list[Resultat]) -> None:
    """El .docx i el .pdf del TREBALL_INTERN van junts i mana el .docx: el PDF del Word i el del LibreOffice
    no tenen el mateix text (peus de pàgina), per això el .pdf no es compara."""
    t = {x.ext: x for x in res if x.tipus == "TREBALL_INTERN"}
    if {"docx", "pdf"} <= set(t) and t["pdf"].estat in ("canviat", "igual") and t["docx"].estat in ("canviat", "igual"):
        t["pdf"].estat = t["docx"].estat
        t["pdf"].detall, t["pdf"].mostra = ("va amb el .docx", []) if t["docx"].estat == "canviat" else ("", [])
    if "docx" in t and "pdf" in t and "error" in (t["docx"].estat, t["pdf"].estat):
        for x in t.values():
            if x.estat in ("canviat", "nou"):
                x.estat, x.detall = "error", "el .docx i el .pdf han d'anar junts i un dels dos ha fallat"


def llegir_pla(sortida: Path) -> tuple[dict, list[Resultat]]:
    d = json.loads((sortida / "pla.json").read_text(encoding="utf-8"))
    return d, [Resultat(**x) for x in d["resultats"]]


def carpeta_temporal(id_: str) -> Path | None:
    """La carpeta temporal d'un id del formulari (només noms simples dins de TEMP)."""
    if not re.fullmatch(r"\d{4}-[A-Za-z0-9_]+", id_ or ""):
        return None
    p = TEMP / id_
    return p if (p / "pla.json").exists() else None


class ErrorAplicar(Exception):
    pass


def aplicar(carpeta: Path, res: list[Resultat]) -> list[str]:
    """Mou els vigents a Antic i hi posa els nous, només per als «canviat» i «nou».
    Comprova abans tots els destins: si algun ja existeix, no fa res."""
    fer = [x for x in res if x.estat in ("canviat", "nou")]
    for x in fer:
        nou = Path(x.generat)
        if not nou.exists():
            raise ErrorAplicar(f"Ja no hi ha el document generat de {x.nom}: torna a generar.")
        if x.vigent and not (carpeta / x.vigent).exists():
            raise ErrorAplicar(f"El vigent {x.vigent} ha canviat de lloc: torna a generar.")
        if x.antic and (carpeta / x.antic).exists():
            raise ErrorAplicar(f"Ja hi ha {x.antic}: no se sobreescriu res.")
        if x.desti != x.vigent and (carpeta / x.desti).exists():
            raise ErrorAplicar(f"Ja hi ha {x.desti}: no se sobreescriu res.")
    fet = []
    for x in fer:
        if x.vigent:
            a = carpeta / x.antic
            a.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(carpeta / x.vigent), str(a))
            fet.append(f"{x.vigent} → {x.antic}")
        d = carpeta / x.desti
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(x.generat, d)
        fet.append(f"nou: {x.desti}")
    return fet

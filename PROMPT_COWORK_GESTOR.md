# Prompt per a Cowork · Gestor de projectes de llicències d'activitats · continuació (06/12/2026)

> Com es fa servir: obre Cowork amb accés a la carpeta `LA - Llicències Activitats`, adjunta-hi `PROMPT_GESTOR_PROJECTES_v2.md` (l'encàrrec original) i enganxa-hi tot el que hi ha sota la línia.

---

## Context

Continues la construcció del gestor de projectes que descriu `PROMPT_GESTOR_PROJECTES_v2.md` (adjunt): llegeix-lo sencer, i també `CLAUDE.md` de l'arrel de LA. Una sessió anterior de Claude Code (al núvol, sense accés a la carpeta) ha fet el pas 1 de la fase 1 (importació) i l'ha provat només amb una carpeta de mostra amb dades inventades. Tu tens accés a la carpeta real: et toca provar-ho de debò i continuar.

## Decisions ja preses (en Sergi, 04/12/2026)

En Sergi ha dit «d'acord amb totes les propostes»:

1. **Valors calculats**: superfícies, ocupació, potències i xifres de les justificacions surten de la geometria de `dades.py`. Al JSON, els textos de normativa es desen com a **plantilles** amb `{expressió}` (p. ex. `«de {SC} m² construïts»`; `{{` i `}}` són claus literals) i `normativa.py` les omple. Els valors no literals de `dades.py` es desen com a `{"expr": "SNV"}`. El gestor mostra l'últim valor calculat (secció `calculats` i `calculat` de cada punt), marcat com a «calculat pels generadors».
2. **Normativa de la 2638**: es guarden les 103 files tal com són (ids `CLAU.n`, p. ex. `SI1.2`), amb enllaç (`codi`) al punt del catàleg quan encaixa. El catàleg sencer (110 punts, 13 blocs) només es carrega als expedients nous (i a la 2601 amb un botó). Estats calculats (`"C" if _DCAS >= 1.0 else "NC"`) es desen a `estat_expr`.
3. **Generadors model**: `01 - GENERAL\03 - GENERADORS_MODEL\dades.py` i `normativa.py` són còpies de la 2638 amb dades reals del titular (contra la regla de `CLAUDE.md`). Quan llegeixin del JSON, es buiden les dades i la geometria de la 2638 hi queda només com a exemple.
4. (Accés a la carpeta: resolt, treballes tu des de Cowork.)
5. Estats: 2638 = «Pendent de signatures» (representació i REMAB preparades, sense signar); 2601 = «Presentat» (registre 18/10/2026).
6. Honoraris: un cobrament per persona amb data buida i concepte «Importat de l'xlsx»; l'any de l'encàrrec surt del codi (26xx = 2026).
7. Al JSON hi van també maquinària i enllumenat (equip i potència), catàleg de plànols, dades REMAB i de representació, versions dels documents (`VERSIO*`), residus, classe de risc. Es queden a `dades.py`: posicions de PCI, aigua, registres i tota la geometria. `AJUDA_TITULAR`, `AJUDA_SIGNAR` i `DADES_A_DEMANAR` són textos genèrics: van al model, no a l'expedient.
8. La 2638 està acabada, però es fa servir com a expedient de prova: els canvis als seus generadors es fan amb versió nova i l'anterior a `05 - Antic`.
9. A les propostes de canvi de `CLAUDE.md` cal afegir que l'xlsx d'honoraris no és a l'arrel de LA (l'apartat 1 ho diu), sinó a la carpeta compartida de l'Andrea.

Altres decisions de la sessió anterior:
- `dades\despatx.json`: dades de la projectista (nom, titulació, correu, adreça, despatx), un sol lloc per a tots els expedients. Surt de `PROJECTE` de la 2638.
- Les dades redundants no es desen: el domicili complet del titular, el text «representant · DNI», l'adreça completa de l'establiment i els camps del REMAB i de la representació que surten del titular es reconstrueixen amb `derivats.py` (`remab_derivats`, `representacio_derivats`, `amb_derivats`). El que no encaixa en cap camp va a `altres` (`{"etiqueta", "valor", "origen"}`): no es perd res.
- Validació «cap C quantitatiu sense valor del projecte i font»: només s'aplica als punts que passen a C o que en canvien el valor o la font; la importació no la fa servir (`validar_punts=False`).
- L'històric de més de 30 dies es mou a un `.zip` per mes; cada fitxer es treu de la carpeta només després de comprovar que és dins del zip, idèntic.

## Estat del codi

Repositori GitHub `xexifm/activitats`, branca `claude/eloquent-carson-n6ox2g` (commit `850d766`). Fitxers (van a `01 - GENERAL\04 - GESTOR\`):

| Fitxer | Què fa |
|---|---|
| `config.py` | Rutes a `config.json` (es crea sol): carpeta LA (per defecte dues per sobre), `dades\`, xlsx d'honoraris, Python dels generadors, port 8765 |
| `bd.py` | Un JSON per expedient a `dades\expedients\AANN.json`; desament atòmic; còpia a `dades\historic\AANN\AANN_AAAA-MM-DD_HHMM.json`; línia a `historial`; `Conflicte` si el fitxer ha canviat al disc (data + resum del contingut); ignora `*.tmp`, `~$*` i conflictes de Drive `(1)` |
| `model.py` | Esquema i valors per defecte, llistes d'estats, `validar()`, `calcul_honoraris()` (mateixes fórmules que l'xlsx), `euros()` |
| `derivats.py` | Funcions de derivació i `omplir(plantilla, espai)` per als generadors; no depèn de res més |
| `carpeta.py` | Detecció d'expedients (`NNNN - *`), visites (`04 - Fotos\AAAA-MM-DD visita`), codi de fitxers, llistat de fitxers, `troba_fitxer`, creació d'expedient nou |
| `importar.py` | Importació: `dades.py` amb `ast`; valors calculats executant `dades.py`/`normativa.py` en un procés a part (`py -3`, `python` o el del gestor; amb `-B`, sense `__pycache__`); 2601 des del `00_LLEGEIX-ME.txt` i `CLAUDE.md`; honoraris; catàleg; informe; no escriu fins que es confirma i no sobreescriu cap fitxa |
| `GESTOR.bat` | Entorn a `%LOCALAPPDATA%\gestor-llicencies\.venv`; `GESTOR.bat importar` fa la importació; sense argument obrirà `app.py` (encara no existeix) |
| `tests\` | 22 proves amb pytest sobre `tests\mostra\LA` (dades inventades): passen amb Python 3.10 i 3.13 |

## Què has de fer

1. **Porta el codi** a `01 - GENERAL\04 - GESTOR\` sense la carpeta `.git` (Drive no l'ha de sincronitzar). Si no pots baixar la branca, demana a en Sergi el ZIP (GitHub → branca → Code → Download ZIP). No sobreescriguis res que ja hi sigui sense preguntar.
2. **Executa les proves** (`python -m pytest tests`, amb `pytest` instal·lat a l'entorn) i digues-ne el resultat.
3. **Importació en sec** amb la carpeta real (`GESTOR.bat importar` a Windows, o `python importar.py` amb les rutes de `config.json` adaptades a l'entorn on treballis). Respon «N» a la pregunta i mostra l'informe a en Sergi. Comprova sobretot:
   - 2638: superfícies 19,11 útils · 20,68 construïts · 13,98 venda neta (si surten buides, el Python dels generadors no ha pogut importar `dades.py`: mira l'avís, normalment falta `ezdxf`, i configura `python_generadors`); estat, tràmit B, `2638_DIAGONAL557`; quants punts s'han enllaçat amb el catàleg (revisa'n uns quants a mà); què ha anat a `altres`; la llista «Es queda a dades.py».
   - Que els textos calculats (`calculat`) de la normativa són idèntics al full Normativa del `DADES.xlsx` vigent, i que les plantilles, omplertes amb `derivats.omplir` i l'espai de noms de `normativa.py`, donen el mateix text.
   - 2601: el que s'ha omplert i el que queda buit.
   - Honoraris: saldo d'en Sergi +76 € en total (2601 +140, 2638 −64).
   Corregeix el que falli (amb proves), i quan en Sergi ho aprovi, escriu-ho (respon «s»).
4. **Continua la fase 1** en passos petits, tal com diu el prompt v2: tauler → fitxa → normativa → documents → honoraris → nou expedient → generadors llegint del JSON. Després de cada pas, digues a en Sergi com provar-ho. Notes per als passos que queden:
   - Aplicació: Flask (ja és a `requirements.txt`) + plantilles HTML, sense frameworks de frontend ni compilació; `app.py` al costat dels altres fitxers; tota la interfície en català.
   - Fitxa: el formulari envia la marca (`bd.marca`) que tenia el fitxer en obrir-lo; si `bd.desar` llança `Conflicte`, avisa i ofereix recarregar. Mostra els errors de `ErrorValidacio`.
   - Normativa: punts agrupats per bloc, colors per estat, comptadors i barra de progrés; per als punts amb plantilla, mostra el text calculat; si en Sergi canvia l'estat d'un punt amb `estat_expr`, treu `estat_expr`.
   - Documents: `carpeta.troba_fitxer` accepta el nom curt («REMAB.pdf») quan el fitxer real porta el prefix del codi.
   - Fitxers: `os.startfile` per obrir cada fitxer i la carpeta.
   - Generadors llegint del JSON (amb confirmació prèvia d'en Sergi): `dades.py` llegeix `..\..\..\01 - GENERAL\04 - GESTOR\dades\expedients\AANN.json` i reconstrueix `PROJECTE`, `TITULAR`, `ESTABLIMENT`, `ANNEXOS`, `SIGNAR`, `PLANOLS`, `MAQUINARIA`, `ENLLUMENAT`, `PENDENTS`, `REMAB`, `REPRESENTACIO`... amb `derivats.py` i `despatx.json`; `normativa.py` omple les plantilles amb `derivats.omplir`. Abans de donar-ho per bo, genera en una carpeta temporal amb els scripts vells i amb els nous i compara el `DADES.xlsx` (cel·la per cel·la) i els PDF (text); no sobreescriguis els vigents.
5. **En acabar**: `LLEGEIX-ME.txt` del gestor (com s'obre, on són les dades, com s'actualitza el catàleg), les línies proposades per a `CLAUDE.md` (apartats 1, 2 i 3, i el registre) i per a la skill `llicencies-andrea`. Proposa-les; no les escriguis.

## Regles que no es negocien (resum del prompt v2)

- El programa només escriu a `dades\` i el que crea «Nou expedient». Els únics canvis a fitxers existents són els dels generadors, amb confirmació, versió nova i l'anterior a `05 - Antic` (o `01 - GENERAL\Antic\GENERADORS_MODEL_AAAA-MM-DD\`).
- No es modifica `CLAUDE.md`, la skill, els xlsx ni cap document. La carpeta compartida de l'Andrea és només de lectura.
- Mai s'esborra res.
- Abans de construir, una sola llista de dubtes, amb els bloquejants primer. Textos curts i esquemàtics.

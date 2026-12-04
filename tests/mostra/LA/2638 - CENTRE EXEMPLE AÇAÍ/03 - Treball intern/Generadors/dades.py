# -*- coding: utf-8 -*-
"""
MOSTRA PER A LES PROVES (dades inventades). Mateixa estructura que el dades.py de la 2638.
"""

EXP = "2638"
CODI = "2638_EXEMPLE1"
DATA_DOC = "Novembre 2026"
VERSIO = 13
VERSIO_DADES = 17
TRAMIT = "B"  # A = memòria + certificat · B = només certificat
VERSIO_CERTIFICAT = 2

PROJECTE = {
    "activitat": "Comerç al detall de gelats",
    "activitat_curta": "GELATERIA",
    "nom_comercial": "Gelats Exemple",
    "adreca": "Av. Exemple 1, planta -1, local 1.01, centre comercial Exemple",
    "adreca_curta": "Av. Exemple 1 · C.C. Exemple",
    "ref_cadastral": "0000000XX0000X0000XX",
    "local": "planta -1 · núm. 1.01",
    "cp_municipi": "08000 Barcelona",
    "districte": "04 - Les Corts",
    "titular": "EXEMPLE GELATS, SL",
    "titular_nif": "B00000000",
    "titular_domicili": "C/ Inventat, 1, 1r A",
    "titular_cp": "08001", "titular_municipi": "Barcelona",
    "titular_telefon": "600 000 000", "titular_correu": "hola@exemple.cat",
    "representant": "Persona Exemple", "representant_dni": "00000000T",
    "titular_caixeti": "EXEMPLE GELATS, SL",
    "projectista": "Projectista Exemple",
    "titulacio": "arquitecta col·legiada núm. 0",
    "projectista_correu": "projectista@exemple.cat",
    "projectista_adreca": "Carrer del Despatx 1, 08000 Barcelona",
    "projectista_carrer": "Carrer del Despatx 1",
    "projectista_cp": "08000",
    "despatx": "DESPATX",
    "interiorisme": "Interiorista, projecte R1 (27/10/2026)",
}

PENDENT = "PENDENT"
TITULAR = [
    ("Nom o raó social", "EXEMPLE GELATS, SL"),
    ("NIF / NIE", "B00000000"),
    ("Domicili a efectes de notificació", "C/ Inventat, 1, 1r A, 08001 Barcelona"),
    ("Telèfon", "600 000 000"),
    ("Correu electrònic", "hola@exemple.cat"),
    ("Representant legal", "Persona Exemple · DNI 00000000T"),
    ("Certificat digital o representació", "Representació a favor de la tècnica (model persona jurídica)"),
    ("Títol d'ocupació", "Arrendament amb el centre comercial"),
]
ESTABLIMENT = [
    ("Nom comercial", "Gelats Exemple"),
    ("Activitat", "Comerç al detall de gelats, amb venda per emportar"),
    ("Adreça", "Av. Exemple 1, planta -1, local 1.01, centre comercial Exemple, 08000 Barcelona"),
    ("Districte", "04 - Les Corts"),
    ("Planta i número de local", "Planta -1 · local 1.01"),
    ("CNAE", "4724"),
    ("Epígraf municipal (OMAIIA)", "4724B7 · Comerç al detall de gelats"),
    ("Especialitat OECCAB", "5.2 Caramels, bombons i gelats (SNV mínima 20 m²)"),
    ("Obrador / cocció / degustació", "No / No / No"),
    ("Horari", "L'horari del Centre Comercial"),
    ("Projecte d'interiorisme", "Interiorista R1 · plànols segons la visita"),
    ("Projectista", "Projectista Exemple · DESPATX"),
    ("Camp nou que no coneix el gestor", "valor"),
]

ANNEXOS = [
    ("AN 1", "Autorització de representació", [
        ("Autorització de representació (persona jurídica)", "Titular", "Sí", "Preparat", "Falta la signatura",
         ["REPRESENTACIO.pdf"]),
    ]),
    ("AN 3", "Instal·lació elèctrica de baixa tensió", [
        ("Butlletí elèctric", "Titular · instal·lador", "Sí", "Rebut", "", ["BT_BUTLLETI.pdf"]),
    ]),
    ("Suport", "Documentació de suport (no es presenta)", [
        ("Fitxes tècniques dels equips", "Titular", "No", "Rebut", "", []),
    ]),
]

SIGNAR = [
    ("Autorització de representació (persona jurídica)", "02 - MODELS\\MODEL_REPRESENTACIO_PERSONA_JURIDICA_v1.pdf",
     "Despatx", "Preparat", "Falta la signatura"),
    ("Declaració responsable REMAB", "02 - MODELS\\MODEL_REMAB_v1.pdf", "Despatx", "Enviat", ""),
]

PLANOLS = [
    ("P-COT", "Planta · superfícies, cotes i accessibilitat", "Sí", "01", "Geometria i superfícies"),
    ("FAC", "Alçat de façana", "No", "", "Local interior"),
]
N_FULLS = sum(1 for p in PLANOLS if p[2] == "Sí" and p[3])

INT_X0, INT_X1 = 0.0, 4.60
ALCADA_FALS_SOSTRE = 2.76
ALCADA_FORJAT = 3.36
PLENUM = round(ALCADA_FORJAT - ALCADA_FALS_SOSTRE, 2)

ESTANCES = [
    dict(codi="Z1", nom="Atenció", sup=round(4.50 * 0.65, 2), h=ALCADA_FALS_SOSTRE, venda=True, dens=2.0),
    dict(codi="Z2", nom="Preparació", sup=None, h=ALCADA_FALS_SOSTRE, venda=True, dens=None),
    dict(codi="Z3", nom="Magatzem", sup=round(2.93 * 1.75, 2), h=ALCADA_FALS_SOSTRE, venda=False, dens=40.0),
]
SUP_L = round(4.50 * 2.48 + 1.55 * 1.82, 2)
ESTANCES[1]["sup"] = round(SUP_L - ESTANCES[0]["sup"], 2)
SUP_UTIL = round(sum(e["sup"] for e in ESTANCES), 2)
SUP_CONSTRUIDA = round(4.70 * 4.40, 2)
SNV = round(sum(e["sup"] for e in ESTANCES if e["venda"]), 2)

TREBALLADORS_TORN = 2  # [pendent confirmar amb el titular]


def ocupacio():
    import math
    files, tot = [], 0
    for e in ESTANCES:
        p = math.ceil(e["sup"] / e["dens"] - 1e-9) if e["dens"] else TREBALLADORS_TORN
        files.append((e, p))
        tot += p
    return files, tot


MAQUINARIA = [
    (1, "Congelador vertical Marca X", "84 × 55 × 57", 1, 0.10, "Sota taulell", True),
    (2, "Màquina de gelat soft", "152 × 66 × 93", 2, 3.50, "Servei", False),
]
ENLLUMENAT = [
    ("Foc encastat LED 9 W", 10, 0.009),
]
COEF_SIMULTANEITAT = 0.8
POT_CONTRACTADA = 20.0  # butlletí 26/11/2026


def potencies():
    maq = sum(u * kw for (_, _, _, u, kw, _, _) in MAQUINARIA)
    llum = sum(u * kw for (_, u, kw) in ENLLUMENAT)
    inst = round(maq + llum, 2)
    return round(maq, 2), round(llum, 2), inst, round(inst * COEF_SIMULTANEITAT, 2)


RISC_RUIXADORS = "OH3"  # hipòtesi [pendent confirmar]
RUIXADORS = [dict(id="R1", pos=(2.00, 0.83)), dict(id="R2", pos=(2.00, 2.03))]
IGA_A = 40
ICP = "ICP integrat al comptador"
CAFETERA_SENSE_AIGUA = True

RESIDUS = dict(grup="D", generador="Petit", sup_calc=SNV, sup_necessaria=1.80, zona=None)
VOL_VENDA = round(SNV * ALCADA_FALS_SOSTRE, 2)
CABAL_5RH = round(VOL_VENDA * 5, 0)

PENDENTS = [
    ("PCI", "Separació entre ruixadors inferior a 2,0 m.", "Imprescindible"),
    ("Titular", "Representació i REMAB signades.", "Imprescindible"),
    ("Higiene", "Rentamans d'accionament no manual.", "Actuació"),
]

MAQ_CURT = {1: "Congelador vertical", 2: "Màquina de gelat soft"}

REMAB = dict(
    titular_nom="EXEMPLE GELATS, SL", titular_nif="B00000000", titular_domicili="C/ Inventat, 1, 1r A",
    titular_municipi="Barcelona", titular_cp="08001", titular_telefon="600000000", titular_correu="hola@exemple.cat",
    denominacio="Gelats Exemple",
    centre_comercial="Centre comercial Exemple",
    domicili="Av. Exemple 1, planta -1, local 1.01",
    horari="L'horari del Centre Comercial",
    motiu="obertura", treballadors="menys10", tipus="fix", fitxa=1,
    aliments={"Gelats i/o orxates": "venda"},
    degustacio=False,
)

AJUDA_TITULAR = {"Contracte d'arrendament": "El contracte signat amb el centre comercial."}
DADES_A_DEMANAR = ["NIF o NIE"]

REPRESENTACIO = dict(
    titular_nom="EXEMPLE GELATS, SL", titular_nif="B00000000", titular_domicili="C/ Inventat, 1, 1r A, Barcelona",
    titular_cp="08001", representant_nom="Persona Exemple", representant_dni="00000000T",
    tramit="Comunicació d'inici d'activitat del local 1.01.",
    lloc="Barcelona", dia="", mes="", any="26",
)

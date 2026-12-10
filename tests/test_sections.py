"""Mise au modèle rangée par sections : chaque partie du document sous la section du modèle qui lui ressemble."""
import io
import json

import pytest
from docx import Document
from lxml import etree
from pptx import Presentation

from conversions.modele_ppt import _sections, appliquer_modele_ppt, sections_ppt
from conversions.modele_word import appliquer_modele_word, sections_word
from conversions.sections import SUITE, Titre, associer, resoudre, ressemblance

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"


def _octets(doc) -> bytes:
    b = io.BytesIO()
    doc.save(b)
    return b.getvalue()


# --- Association par le titre ---------------------------------------------------------------------------------

@pytest.mark.parametrize("partie, section", [
    ("2. Objectifs du projet", "Objectifs"), ("III) Budget", "Budget prévisionnel"), ("1.1 Contexte", "CONTEXTE"),
    ("Les risques", "Risques"),
])
def test_titres_qui_se_ressemblent(partie, section):
    assert ressemblance(partie, section) >= 0.5


@pytest.mark.parametrize("partie, section", [("Calendrier", "Budget"), ("Mix produit", "Contexte"), ("", "Contexte")])
def test_titres_differents(partie, section):
    assert ressemblance(partie, section) < 0.5


def test_plan_propose_sous_parties_et_ignorees():
    sections = [Titre(t, 1) for t in ("Contexte", "Objectifs")]
    parties = [Titre("Introduction", 1), Titre("1. Contexte", 1), Titre("1.1 Historique", 2), Titre("2. Calendrier", 1),
               Titre("2.1 Détail", 2), Titre("3. Objectifs", 1)]
    plan = associer(parties, sections)
    assert plan == [None, 0, SUITE, None, None, 1]
    assert resoudre(plan) == [(None, False), (0, False), (0, True), (None, False), (None, False), (1, False)]


# --- Word -----------------------------------------------------------------------------------------------------

def _modele_word() -> bytes:
    m = Document()
    m.add_paragraph("Projet X", style="Title")
    for t in ("Contexte", "Objectifs", "Risques"):
        m.add_heading(t, 1)
        m.add_paragraph(f"[Consigne : {t.lower()}]")
    return _octets(m)


def _document_word() -> bytes:
    d = Document()
    d.add_paragraph("Intro libre.")
    d.add_heading("1. Contexte du projet", 1)
    d.add_paragraph("Démarré en mars.")
    d.add_heading("1.1 Historique", 2)
    d.add_paragraph("Depuis 2020.")
    d.add_heading("2. Les objectifs", 1)
    d.add_paragraph("Simplifier.")
    d.add_heading("3. Calendrier", 1)
    d.add_paragraph("T1 à T4.")
    return _octets(d)


def _lignes(sortie: bytes) -> list[tuple[str, str]]:
    return [(p.style.name, p.text) for p in Document(io.BytesIO(sortie)).paragraphs]


def test_word_sections_et_plan_propose():
    sections, parties, plan = sections_word(_document_word(), _modele_word(), "m.docx")
    assert [s.titre for s in sections] == ["Contexte", "Objectifs", "Risques"]
    assert [p.titre for p in parties] == ["Début du document", "1. Contexte du projet", "1.1 Historique", "2. Les objectifs", "3. Calendrier"]
    assert plan == [None, 0, SUITE, 1, None]


def test_word_rempli_par_sections():
    _, _, plan = sections_word(_document_word(), _modele_word(), "m.docx")
    sortie, rapport, avertissements = appliquer_modele_word(_document_word(), _modele_word(), "m.docx", plan=plan)
    assert _lignes(sortie) == [
        ("Title", "Projet X"),
        ("Heading 1", "Contexte"), ("Normal", "Démarré en mars."), ("Heading 2", "1.1 Historique"), ("Normal", "Depuis 2020."),
        ("Heading 1", "Objectifs"), ("Normal", "Simplifier."),
        ("Heading 1", "Risques"), ("Normal", "[Consigne : risques]"),
    ]
    assert "3 partie(s) rangée(s) dans 2 section(s) du modèle." in rapport
    assert avertissements == ["Section(s) à compléter (texte d'exemple du modèle gardé) : « Risques ».",
                              "Partie(s) du document laissée(s) de côté : « Début du document », « 3. Calendrier »."]


def test_word_plan_corrige_et_sous_partie_remontee():
    # « Calendrier » rangé à la main dans « Risques » ; l'intro suit « Contexte »… impossible (rien au-dessus) : ignorée
    plan = [SUITE, 0, SUITE, 1, 2]
    sortie, _, _ = appliquer_modele_word(_document_word(), _modele_word(), "m.docx", plan=plan)
    assert ("Normal", "T1 à T4.") in _lignes(sortie) and ("Normal", "Intro libre.") not in _lignes(sortie)
    # une sous-partie rangée sous une section de niveau 2 descend d'autant
    plan = [None, 0, 1, None, None]
    sortie, _, _ = appliquer_modele_word(_document_word(), _modele_word(), "m.docx", plan=plan)
    assert ("Heading 1", "Objectifs") in _lignes(sortie) and ("Normal", "Depuis 2020.") in _lignes(sortie)


def test_word_plan_qui_ne_correspond_plus():
    with pytest.raises(ValueError, match="vérifiez-le de nouveau"):
        appliquer_modele_word(_document_word(), _modele_word(), "m.docx", plan=[0, 1])
    with pytest.raises(ValueError, match="vérifiez-le de nouveau"):
        appliquer_modele_word(_document_word(), _modele_word(), "m.docx", plan=[None, 9, None, None, None])


# --- PowerPoint -----------------------------------------------------------------------------------------------

def _diapo(pres, disposition: str, titre: str):
    d = pres.slides.add_slide(next(x for x in pres.slide_layouts if x.name == disposition))
    d.shapes.title.text = titre
    return d


def _avec_sections(pres, sections) -> None:
    ext_lst = etree.SubElement(pres.part._element, f"{{{P}}}extLst")
    ext = etree.SubElement(ext_lst, f"{{{P}}}ext", uri="{521415D9-36F7-43E2-AB2F-B90AF26B5E84}")
    lst = etree.SubElement(ext, f"{{{P14}}}sectionLst")
    ids = [s.get("id") for s in pres.slides._sldIdLst]
    for i, (nom, diapos) in enumerate(sections):
        section = etree.SubElement(lst, f"{{{P14}}}section", name=nom, id="{%08d-0000-0000-0000-000000000000}" % i)
        liste = etree.SubElement(section, f"{{{P14}}}sldIdLst")
        for k in diapos:
            etree.SubElement(liste, f"{{{P14}}}sldId", id=ids[k])


def _modele_ppt() -> bytes:
    m = Presentation()
    _diapo(m, "Title Slide", "Couverture")
    _diapo(m, "Section Header", "Contexte")
    _diapo(m, "Title and Content", "Exemple contexte")
    _diapo(m, "Title and Content", "Exemple objectifs")
    _avec_sections(m, [("Couverture", [0]), ("Contexte", [1, 2]), ("Objectifs", [3])])
    return _octets(m)


def _document_ppt(avec_sections: bool = False) -> bytes:
    d = Presentation()
    for disposition, titre in (("Title Slide", "Mon projet"), ("Title and Content", "Contexte du projet"),
                               ("Title and Content", "Chiffres clés"), ("Title and Content", "Nos objectifs")):
        _diapo(d, disposition, titre)
    if avec_sections:
        _avec_sections(d, [("Ouverture", [0]), ("Le contexte", [1, 2]), ("Les objectifs", [3])])
    return _octets(d)


def _rangement(sortie: bytes) -> list[tuple[str, list[str]]]:
    return [(nom, [d.shapes.title.text for d in diapos]) for nom, diapos in _sections(Presentation(io.BytesIO(sortie)))]


@pytest.mark.parametrize("avec_sections", [False, True])
def test_ppt_rangee_par_sections(avec_sections):
    sections, parties, plan = sections_ppt(_document_ppt(avec_sections), _modele_ppt(), "m.pptx")
    assert [s.titre for s in sections] == ["Couverture", "Contexte", "Objectifs"]
    if avec_sections:  # les sections du document sont les parties
        assert [p.titre for p in parties] == ["Ouverture", "Le contexte", "Les objectifs"] and plan == [None, 1, 2]
    else:  # sinon chaque diapositive, qui suit celle d'au-dessus
        assert plan == [None, 1, SUITE, 2]
    sortie, rapport, avertissements = appliquer_modele_ppt(_document_ppt(avec_sections), _modele_ppt(), "m.pptx", plan=plan)
    assert _rangement(sortie) == [
        ("Couverture", ["Couverture"]),
        ("Contexte", ["Contexte", "Contexte du projet", "Chiffres clés"]),  # le titre de section du modèle reste en tête
        ("Objectifs", ["Nos objectifs"]),  # l'exemple est remplacé
    ]
    assert "2 diapositive(s) d'exemple du modèle retirée(s)." in rapport
    assert avertissements[0] == "Section(s) à compléter (texte d'exemple du modèle gardé) : « Couverture »."


def test_ppt_modele_sans_sections():
    m = Presentation()
    _diapo(m, "Title Slide", "Couverture")
    sections, _, plan = sections_ppt(_document_ppt(), _octets(m), "m.pptx")
    assert sections == [] and plan == [None, None, None, None]
    sortie, _, avertissements = appliquer_modele_ppt(_document_ppt(), _octets(m), "m.pptx", plan=plan)
    assert "Le modèle n'a pas de sections PowerPoint : rien n'a été rangé." in avertissements


# --- API ------------------------------------------------------------------------------------------------------

def test_api_sections_puis_conversion(client):
    fichiers = {"fichier": ("rapport.docx", _document_word()), "modele": ("charte.docx", _modele_word())}
    r = client.post("/api/sections", files=fichiers, data={"cible": "docx-modele"})
    assert r.status_code == 200, r.text
    corps = r.json()
    assert corps["plan"] == [None, 0, "suite", 1, None] and corps["parties"][2] == {"titre": "1.1 Historique", "niveau": 2}
    plan = [None, 0, "suite", 1, 2]  # « Calendrier » rangé dans « Risques »
    r = client.post("/api/convertir", files=fichiers, data={"cible": "docx-modele", "options": json.dumps({"sections": True}),
                                                           "plan": json.dumps(plan)})
    assert r.status_code == 200, r.text
    assert r.json()["avertissements"] == ["Partie(s) du document laissée(s) de côté : « Début du document »."]
    # sans plan, celui proposé
    r = client.post("/api/convertir", files=fichiers, data={"cible": "docx-modele", "options": json.dumps({"sections": True})})
    assert "« 3. Calendrier »" in r.json()["avertissements"][-1]


def test_api_sections_erreurs(client):
    r = client.post("/api/sections", files={"fichier": ("rapport.docx", _document_word())}, data={"cible": "docx-modele"})
    assert r.status_code == 422 and r.json()["detail"] == "Choisissez d'abord un modèle dans les options."
    r = client.post("/api/sections", files={"fichier": ("a.csv", b"a;b")}, data={"cible": "csv"})
    assert r.status_code == 404 and r.json()["detail"] == "CSV ne se range pas par sections."
    fichiers = {"fichier": ("rapport.docx", _document_word()), "modele": ("charte.docx", _modele_word())}
    r = client.post("/api/convertir", files=fichiers, data={"cible": "docx-modele", "options": json.dumps({"sections": True}),
                                                           "plan": "[1]"})
    assert r.status_code == 422 and "vérifiez-le de nouveau" in r.json()["detail"]
    catalogue = client.get("/api/conversions").json()
    options = {o["id"]: o for o in next(c for c in catalogue["cibles"] if c["id"] == "docx-modele")["options"]}
    assert options["debut"]["masque_si"] == "sections" and options["sections"]["type"] == "case"

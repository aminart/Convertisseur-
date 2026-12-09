"""Word et PowerPoint mis au modèle : le contenu du document dans les styles, masques et thème d'un modèle."""
import copy
import io
import zipfile

import pytest
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.shared import Pt, RGBColor
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from conversions import PAR_ID
from conversions.modele_ppt import appliquer_modele_ppt
from conversions.modele_word import ModeleIllisible, appliquer_modele_word


def _octets(doc) -> bytes:
    b = io.BytesIO()
    doc.save(b)
    return b.getvalue()


def _png() -> io.BytesIO:
    b = io.BytesIO()
    Image.new("RGB", (40, 20), "blue").save(b, "PNG")
    b.seek(0)
    return b


def _en_modele(data: bytes, document: str, modele: str) -> bytes:
    """Un .docx/.pptx transformé en vrai modèle .dotx/.potx (seul le type de contenu change)."""
    sortie = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as zin, zipfile.ZipFile(sortie, "w") as zout:
        for nom in zin.namelist():
            contenu = zin.read(nom)
            if nom == "[Content_Types].xml":
                contenu = contenu.replace(document.encode(), modele.encode())
            zout.writestr(nom, contenu)
    return sortie.getvalue()


# --- Word -----------------------------------------------------------------------------------------------------

def _modele_word() -> bytes:
    t = Document()
    t.styles["Normal"].font.name = "Georgia"
    t.styles["Heading 1"].font.color.rgb = RGBColor(0x1F, 0x2A, 0x6B)
    t.sections[0].header.paragraphs[0].text = "EN-TÊTE DU MODÈLE"
    t.add_paragraph("Texte d'exemple du modèle")
    return _octets(t)


def _document_word() -> bytes:
    d = Document()
    d.core_properties.title = "Rapport"
    d.add_heading("Mon titre", 1)
    p = d.add_paragraph("Un paragraphe ")
    r = p.add_run("en rouge")
    r.font.color.rgb, r.font.name, r.font.size, r.bold = RGBColor(255, 0, 0), "Arial", Pt(20), True
    encadre = d.styles.add_style("Mon encadré", WD_STYLE_TYPE.PARAGRAPH)
    encadre.base_style = d.styles["Heading 2"]
    d.add_paragraph("Encadré", style="Mon encadré")
    d.add_paragraph("puce", style="List Bullet")
    d.add_table(rows=2, cols=2, style="Table Grid").cell(0, 0).text = "A"
    d.add_picture(_png())
    d.sections[0].header.paragraphs[0].text = "ancien en-tête"
    return _octets(d)


def test_word_au_modele():
    sortie, rapport, avertissements = appliquer_modele_word(_document_word(), _modele_word(), "charte.docx")
    o = Document(io.BytesIO(sortie))
    assert [(p.style.name, p.text) for p in o.paragraphs][:4] == [
        ("Heading 1", "Mon titre"), ("Normal", "Un paragraphe en rouge"), ("Heading 2", "Encadré"), ("List Bullet", "puce")]
    assert "Texte d'exemple du modèle" not in [p.text for p in o.paragraphs]
    assert o.sections[0].header.paragraphs[0].text == "EN-TÊTE DU MODÈLE"
    assert o.styles["Normal"].font.name == "Georgia" and o.styles["Heading 1"].font.color.rgb == RGBColor(0x1F, 0x2A, 0x6B)
    rouge = o.paragraphs[1].runs[1]
    assert rouge.bold and rouge.font.name is None and rouge.font.size is None and rouge.font.color.rgb is None
    assert len(o.tables) == 1 and o.tables[0].cell(0, 0).text == "A" and len(o.inline_shapes) == 1
    assert o.core_properties.title == "Rapport"
    assert "1 tableau(x), 1 image(s)" in rapport[0]
    assert avertissements == ["Styles absents du modèle, remplacés par le plus proche : « Mon encadré » → « Heading 2 »."]


def test_word_modele_dotx_et_mise_en_forme_du_modele():
    modele = _en_modele(_modele_word(), "wordprocessingml.document.main+xml", "wordprocessingml.template.main+xml")
    with pytest.raises(ValueError):
        Document(io.BytesIO(modele))  # python-docx seul refuse un .dotx
    sortie, _, _ = appliquer_modele_word(_document_word(), modele, "charte.dotx")
    rouge = Document(io.BytesIO(sortie)).paragraphs[1].runs[1]
    assert rouge.font.name is None and rouge.font.color.rgb is None  # police et couleur posées à la main : retirées
    assert rouge.bold  # le gras reste


def _modele_avec_couverture(marques: bool) -> bytes:
    """Couverture (page 1), sommaire (page 2), texte d'exemple (page 3) : séparés par des sauts de page, ou seulement
    par les marques que Word enregistre là où chaque page commençait (sans saut : le texte débordait)."""
    from docx.enum.text import WD_BREAK
    from docx.oxml.ns import qn
    from lxml import etree

    t = Document()
    t.styles["Normal"].font.name = "Georgia"
    pages = [["COUVERTURE", "Sous-titre de couverture"], ["SOMMAIRE"], ["Texte d'exemple du modèle", "suite"]]
    for i, textes in enumerate(pages):
        for j, texte in enumerate(textes):
            p = t.add_paragraph()
            if marques and i and not j:
                etree.SubElement(etree.SubElement(p._p, qn("w:r")), qn("w:lastRenderedPageBreak"))
            p.add_run(texte)
        if not marques and i < len(pages) - 1:
            t.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)
    return _octets(t)


@pytest.mark.parametrize("marques", [False, True])
def test_word_commence_a_la_page_3(marques):
    sortie, rapport, avertissements = appliquer_modele_word(_document_word(), _modele_avec_couverture(marques), "charte.docx", debut=3)
    textes = [p.text for p in Document(io.BytesIO(sortie)).paragraphs]
    assert textes[:2] == ["COUVERTURE", "Sous-titre de couverture"] and "SOMMAIRE" in textes and "Mon titre" in textes
    assert "Texte d'exemple du modèle" not in textes and "suite" not in textes
    assert textes.index("Mon titre") > textes.index("SOMMAIRE")
    assert "Page(s) 1 à 2 du modèle gardée(s) ; le document commence page 3." in rapport
    # le document commence bien sur une nouvelle page : un saut, ajouté s'il n'y en avait pas
    xml = Document(io.BytesIO(sortie)).element.body.xml
    assert xml.index('w:type="page"', xml.index("SOMMAIRE")) < xml.index("Mon titre")


def test_word_page_au_dela_du_modele():
    sortie, _, avertissements = appliquer_modele_word(_document_word(), _modele_avec_couverture(False), "charte.docx", debut=9)
    textes = [p.text for p in Document(io.BytesIO(sortie)).paragraphs]
    assert "Texte d'exemple du modèle" in textes and textes.index("Mon titre") > textes.index("suite")
    assert "Le modèle n'a que 3 page(s) : le document commence juste après, page 4." in avertissements


def test_word_modele_illisible():
    with pytest.raises(ModeleIllisible, match="Le modèle « x.dotx » n'est pas lisible"):
        appliquer_modele_word(_document_word(), b"pas un zip", "x.dotx")


# --- PowerPoint -----------------------------------------------------------------------------------------------

def _modele_ppt() -> bytes:
    t = Presentation()  # 4:3
    brouillon = t.slides.add_slide(t.slide_layouts[6])
    logo = brouillon.shapes.add_textbox(Inches(0.2), Inches(7), Inches(3), Inches(0.4))
    logo.text_frame.text = "LOGO DU MODÈLE"
    t.slide_masters[0].shapes._spTree.append(copy.deepcopy(logo._element))
    t.slide_layouts[1].name = "Titre et contenu"
    t.slides.add_slide(t.slide_layouts[0]).shapes.title.text = "Exemple du modèle"
    return _octets(t)


def _document_ppt() -> bytes:
    d = Presentation()
    d.slide_width, d.slide_height = Inches(13.333), Inches(7.5)  # 16:9
    s1 = d.slides.add_slide(d.slide_layouts[0])
    s1.shapes.title.text = "Ma présentation"
    s1.placeholders[1].text = "Sous-titre"
    s2 = d.slides.add_slide(d.slide_layouts[1])
    s2.shapes.title.text = "Contenu"
    tf = s2.placeholders[1].text_frame
    tf.text = "Point"
    tf.add_paragraph().text = "Sous-point"
    tf.paragraphs[1].level = 1
    tf.paragraphs[0].runs[0].font.size = Pt(40)
    tf.paragraphs[0].runs[0].font.name = "Comic Sans MS"
    s2.notes_slide.notes_text_frame.text = "Mes notes"
    s3 = d.slides.add_slide(d.slide_layouts[5])
    s3.shapes.title.text = "Image"
    s3.shapes.add_picture(_png(), Inches(1), Inches(2), Inches(4), Inches(2))
    s3.shapes.add_table(2, 2, Inches(6), Inches(2), Inches(5), Inches(1.5)).table.cell(0, 0).text = "A"
    return _octets(d)


def _textes(diapo) -> list[str]:
    return [f.text_frame.text for f in diapo.shapes if f.has_text_frame]


def test_ppt_au_modele():
    sortie, rapport, avertissements = appliquer_modele_ppt(_document_ppt(), _modele_ppt(), "charte.pptx")
    o = Presentation(io.BytesIO(sortie))
    assert (o.slide_width, len(o.slides)) == (Inches(10), 3)  # taille du modèle, exemples retirés
    assert [d.slide_layout.name for d in o.slides] == ["Title Slide", "Titre et contenu", "Title Only"]
    assert _textes(o.slides[0]) == ["Ma présentation", "Sous-titre"]
    contenu = o.slides[1].placeholders[1].text_frame
    assert [(p.text, p.level) for p in contenu.paragraphs] == [("Point", 0), ("Sous-point", 1)]
    assert contenu.paragraphs[0].runs[0].font.size is None and contenu.paragraphs[0].runs[0].font.name is None
    assert o.slides[1].notes_slide.notes_text_frame.text == "Mes notes"
    image = next(f for f in o.slides[2].shapes if f.shape_type == 13)
    assert abs(image.width / image.height - 2) < 0.01  # pas déformée en passant de 16:9 à 4:3
    assert any(f.has_table for f in o.slides[2].shapes)
    assert "LOGO DU MODÈLE" in [f.text_frame.text for f in o.slide_masters[0].shapes if f.has_text_frame]
    assert rapport[0].startswith("3 diapositive(s) remise(s) dans le modèle « charte.pptx »")
    assert "2 diapositive(s) d'exemple du modèle retirée(s)." in rapport and avertissements == []


def test_ppt_commence_a_la_diapositive_2():
    sortie, rapport, avertissements = appliquer_modele_ppt(_document_ppt(), _modele_ppt(), "charte.pptx", debut=2)
    o = Presentation(io.BytesIO(sortie))
    # le modèle a 2 diapositives : la 1re (vide) gardée, celle d'exemple retirée
    assert len(o.slides) == 4 and _textes(o.slides[1])[0] == "Ma présentation"
    assert "Diapositive 1 du modèle gardée ; le document commence diapositive 2." in rapport
    _, _, avertissements = appliquer_modele_ppt(_document_ppt(), _modele_ppt(), "charte.pptx", debut=5)
    assert avertissements == ["Le modèle n'a que 2 diapositive(s) : le document commence juste après, diapositive 3."]


def test_ppt_modele_potx():
    modele = _en_modele(_modele_ppt(), "presentationml.presentation.main+xml", "presentationml.template.main+xml")
    sortie, _, _ = appliquer_modele_ppt(_document_ppt(), modele, "charte.potx")
    run = Presentation(io.BytesIO(sortie)).slides[1].placeholders[1].text_frame.paragraphs[0].runs[0]
    assert run.font.size is None and run.font.name is None  # le modèle décide


# --- Catalogue et API -----------------------------------------------------------------------------------------

def test_catalogue_et_options():
    assert PAR_ID["docx-modele"].lire_options({"modele": "ignoré"}) == {"sections": False, "debut": 1}
    assert PAR_ID["pptx-modele"].lire_options({"debut": "3"})["debut"] == 3
    for mauvais in (0, -2, "deux", True, 1.5):
        with pytest.raises(ValueError, match="nombre entier"):
            PAR_ID["docx-modele"].lire_options({"debut": mauvais})


def test_api_word_au_modele(client):
    r = client.post("/api/convertir", files={"fichier": ("rapport.docx", _document_word()), "modele": ("charte.dotx", _modele_word())},
                    data={"cible": "docx-modele"})
    assert r.status_code == 200, r.text
    corps = r.json()
    assert [f["nom"] for f in corps["fichiers"]] == ["rapport - mis au modèle.docx"]
    assert corps["apercu"] is None  # calculé à part, sur demande
    import base64
    sortie = base64.b64decode(corps["fichiers"][0]["base64"])
    r = client.post("/api/apercu", files={"fichier": (corps["fichiers"][0]["nom"], sortie)})
    assert r.status_code == 200 and "# Mon titre" in r.json()["apercu"]


def test_api_sans_modele_ou_mauvais_modele(client):
    r = client.post("/api/convertir", files={"fichier": ("p.pptx", _document_ppt())}, data={"cible": "pptx-modele"})
    assert r.status_code == 422 and r.json()["detail"] == "Choisissez d'abord un modèle dans les options."
    r = client.post("/api/convertir", files={"fichier": ("p.pptx", _document_ppt()), "modele": ("charte.docx", _modele_word())},
                    data={"cible": "pptx-modele"})
    assert r.status_code == 415 and "Formats acceptés : .potx, .pptx" in r.json()["detail"]
    catalogue = client.get("/api/conversions").json()
    option = next(c for c in catalogue["cibles"] if c["id"] == "pptx-modele")["options"][0]
    assert (option["type"], option["accepte"]) == ("fichier", [".potx", ".pptx"])


def test_destination_charte(client):
    charte = next(d for d in client.get("/api/conversions").json()["destinations"] if d["id"] == "charte")
    assert charte["preferences"] == ["docx-modele", "pptx-modele"] and charte["tel_quel"] == []
    assert (charte["nom"], charte["bouton"]) == ("la charte", "Word et PowerPoint à la charte")

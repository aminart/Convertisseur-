"""Documents écrits sans styles : faux titres (gras, taille) et listes tapées reconnus, puis mis dans les styles du modèle."""
import io

from docx import Document
from docx.shared import Pt
from pptx import Presentation
from pptx.util import Inches
from pptx.util import Pt as PtPpt

from conversions.modele_ppt import appliquer_modele_ppt, sections_ppt
from conversions.modele_word import appliquer_modele_word, sections_word
from traduction import traduire


def _octets(doc) -> bytes:
    b = io.BytesIO()
    doc.save(b)
    return b.getvalue()


def _modele_word() -> bytes:
    m = Document()
    for t in ("Contexte", "Objectifs"):
        m.add_heading(t, 1)
        m.add_paragraph(f"[Consigne : {t.lower()}]")
    return _octets(m)


def _sans_styles(lignes) -> bytes:
    d = Document()
    for texte, taille, gras in lignes:
        r = d.add_paragraph().add_run(texte)
        r.bold = gras
        if taille:
            r.font.size = Pt(taille)
    return _octets(d)


DOCUMENT = [
    ("Rapport annuel", 20, True),
    ("1. Contexte", 14, True),
    ("Le projet a démarré en mars. Il vise à simplifier les démarches.", None, False),
    ("- premier point", None, False),
    ("• second point", None, False),
    ("1.1 Détail", 12, True),
    ("Un paragraphe de texte courant, assez long pour être du corps.", None, False),
    ("2. Objectifs", 14, True),
    ("1) réduire les délais", None, False),
    ("2) simplifier", None, False),
    ("Une phrase en gras mais longue, qui se termine par un point.", None, True),
]


def _lignes(sortie: bytes) -> list[tuple[str, str]]:
    return [(p.style.name, p.text) for p in Document(io.BytesIO(sortie)).paragraphs]


def test_word_titres_et_listes_devines():
    sortie, rapport, _ = appliquer_modele_word(_sans_styles(DOCUMENT), _modele_word(), "charte.docx")
    assert _lignes(sortie) == [
        ("Heading 1", "Rapport annuel"), ("Heading 1", "1. Contexte"), ("Normal", DOCUMENT[2][0]),
        ("List Bullet", "premier point"), ("List Bullet", "second point"), ("Heading 2", "1.1 Détail"),
        ("Normal", DOCUMENT[6][0]), ("Heading 1", "2. Objectifs"),
        ("List Number", "réduire les délais"), ("List Number", "simplifier"), ("Normal", DOCUMENT[10][0])]
    titre = Document(io.BytesIO(sortie)).paragraphs[1]
    assert all(r.bold is None for r in titre.runs)  # le modèle décide du gras des titres
    ligne = next(l for l in rapport if l.startswith("Document sans styles"))
    assert ligne.startswith("Document sans styles : 4 titre(s) et 4 élément(s) de liste")
    assert traduire(ligne, "en").startswith("Document without styles: 4 headings and 4 list items recognised")


def test_word_parties_devinees_pour_les_sections():
    sections, parties, plan = sections_word(_sans_styles(DOCUMENT), _modele_word(), "charte.docx")
    assert [p.titre for p in parties] == ["Rapport annuel", "1. Contexte", "1.1 Détail", "2. Objectifs"]
    assert [p.niveau for p in parties] == [1, 1, 2, 1]
    assert plan[1] == 0 and plan[3] == 1  # « 1. Contexte » → Contexte, « 2. Objectifs » → Objectifs


def test_word_avec_de_vrais_titres_rien_n_est_devine():
    d = Document()
    d.add_heading("Vrai titre", 1)
    r = d.add_paragraph().add_run("Faux titre en gras")
    r.bold = True
    d.add_paragraph("Du texte courant, suffisamment long pour servir de corps.")
    d.add_paragraph("- une puce tapée")
    sortie, rapport, _ = appliquer_modele_word(_octets(d), _modele_word(), "charte.docx")
    assert _lignes(sortie)[:2] == [("Heading 1", "Vrai titre"), ("Normal", "Faux titre en gras")]
    assert _lignes(sortie)[3] == ("List Bullet", "une puce tapée")  # les listes tapées, elles, sont reconnues


def test_word_tout_en_gras_rien_n_est_devine():
    lignes = [("Ligne courte", None, True)] * 4 + [("Texte.", None, True)]
    sortie, rapport, _ = appliquer_modele_word(_sans_styles(lignes), _modele_word(), "charte.docx")
    assert {s for s, _ in _lignes(sortie)} == {"Normal"}
    assert not any(l.startswith("Document sans styles") for l in rapport)


def test_word_un_seul_numero_n_est_pas_une_liste():
    lignes = [("Il y a 3 points.", None, False), ("1. Seul numéro dans le texte, qui continue.", None, False)]
    sortie, _, _ = appliquer_modele_word(_sans_styles(lignes), _modele_word(), "charte.docx")
    assert _lignes(sortie)[1] == ("Normal", lignes[1][0])


# --- PowerPoint -----------------------------------------------------------------------------------------------

def _document_ppt() -> bytes:
    """Diapositives « vides » avec le titre écrit dans une zone de texte en haut."""
    d = Presentation()
    vide = next(x for x in d.slide_layouts if x.name == "Blank")
    for titre, texte in (("Contexte du projet", "Le projet a démarré en mars."), ("Nos objectifs", "Réduire les délais.")):
        diapo = d.slides.add_slide(vide)
        boite = diapo.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(1))
        boite.text_frame.text = titre
        boite.text_frame.paragraphs[0].runs[0].font.size = PtPpt(36)
        corps = diapo.shapes.add_textbox(Inches(0.5), Inches(2), Inches(9), Inches(3))
        corps.text_frame.text = texte
        corps.text_frame.paragraphs[0].runs[0].font.size = PtPpt(18)
    return _octets(d)


def _modele_ppt() -> bytes:
    m = Presentation()
    m.slides.add_slide(m.slide_layouts[1]).shapes.title.text = "Exemple"
    return _octets(m)


def test_ppt_titre_dans_une_zone_de_texte():
    sortie, rapport, _ = appliquer_modele_ppt(_document_ppt(), _modele_ppt(), "charte.pptx")
    pres = Presentation(io.BytesIO(sortie))
    assert [d.shapes.title.text for d in pres.slides] == ["Contexte du projet", "Nos objectifs"]
    for diapo in pres.slides:
        assert diapo.slide_layout.placeholders[0].placeholder_format.type is not None
        assert all(r.font.size is None for p in diapo.shapes.title.text_frame.paragraphs for r in p.runs)
    ligne = next(l for l in rapport if l.startswith("Titre de 2 diapositive(s) reconnu"))
    assert traduire(ligne, "en").startswith("Title recognised on 2 slides")


def test_ppt_parties_avec_les_titres_devines():
    _, parties, _ = sections_ppt(_document_ppt(), _modele_ppt(), "charte.pptx")
    assert [p.titre for p in parties] == ["Contexte du projet", "Nos objectifs"]


def test_ppt_texte_plus_grand_ailleurs_pas_de_titre():
    d = Presentation()
    diapo = d.slides.add_slide(next(x for x in d.slide_layouts if x.name == "Blank"))
    haut = diapo.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(1))
    haut.text_frame.text = "Petit bandeau"
    haut.text_frame.paragraphs[0].runs[0].font.size = PtPpt(12)
    gros = diapo.shapes.add_textbox(Inches(0.5), Inches(3), Inches(9), Inches(2))
    gros.text_frame.text = "Chiffre clé : 42 %"
    gros.text_frame.paragraphs[0].runs[0].font.size = PtPpt(60)
    _, parties, _ = sections_ppt(_octets(d), _modele_ppt(), "charte.pptx")
    assert [p.titre for p in parties] == ["Diapositive 1"]

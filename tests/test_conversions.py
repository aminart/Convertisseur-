"""Documents, tableaux et images : chaque conversion du catalogue sur un petit fichier."""
import io
import json

import docx
import openpyxl
import pytest
from PIL import Image

from conversions import PAR_ID, cibles_pour
from conversions.vers_markdown import convert_to_markdown


def _convertir(cible, contenu, extension, stem="doc", **options):
    c = PAR_ID[cible]
    return c.convertir(contenu, extension, stem, c.lire_options(options))


def _xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Écrans"
    ws.append(["Nom", "Statut", "Nb"])
    ws.append(["Accueil", "OK", 3])
    ws.append(["Profil", None, 4.5])
    wb.create_sheet("Vide")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --- Vers Markdown (repris de SpecGen) -------------------------------------------------------------------

def test_xlsx_une_table_par_feuille_sans_nan():
    md = convert_to_markdown(_xlsx(), ".xlsx")
    assert "## Écrans" in md and "| Nom | Statut | Nb |" in md
    assert "| Accueil | OK | 3 |" in md and "| Profil |  | 4.5 |" in md
    assert "NaN" not in md and "Unnamed" not in md
    assert "## Vide" in md


def test_texte_utf8_et_windows():
    assert convert_to_markdown("Écran d'accueil".encode("utf-8"), ".txt") == "Écran d'accueil\n"
    assert convert_to_markdown("Écran d'accueil".encode("cp1252"), ".txt") == "Écran d'accueil\n"


def test_docx_titres_et_tableaux():
    d = docx.Document()
    d.add_heading("Titre principal", 1)
    t = d.add_table(rows=2, cols=1)
    t.cell(0, 0).text, t.cell(1, 0).text = "A", "1"
    buf = io.BytesIO()
    d.save(buf)
    md = convert_to_markdown(buf.getvalue(), ".docx")
    assert md.startswith("# Titre principal") and "| A |" in md


def test_html():
    assert convert_to_markdown(b"<h1>Titre</h1><p>Texte <b>gras</b></p>", ".html") == "# Titre\n\nTexte **gras**\n"


def test_csv_en_tableau_markdown():
    md = convert_to_markdown("Nom;Rôle\nAlice;Admin\n".encode("cp1252"), ".csv", "Équipe")
    assert md == "# Équipe\n\n| Nom | Rôle |\n| --- | --- |\n| Alice | Admin |\n"


DRAWIO = ('<mxfile><diagram name="Parcours"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
          '<mxCell id="a" value="Accueil" style="rounded=1;" vertex="1" parent="1"><mxGeometry x="0" y="0" width="80" height="40" as="geometry"/></mxCell>'
          '<mxCell id="b" value="Choix ?" style="rhombus;" vertex="1" parent="1"><mxGeometry x="0" y="100" width="80" height="40" as="geometry"/></mxCell>'
          '<mxCell id="e" value="Oui" style="endArrow=classic;" edge="1" parent="1" source="a" target="b"><mxGeometry relative="1" as="geometry"/></mxCell>'
          '</root></mxGraphModel></diagram></mxfile>').encode()


def test_drawio_en_markdown_avec_mermaid():
    md = convert_to_markdown(DRAWIO, ".drawio", "Schéma")
    assert md.startswith("# Schéma\n\n## Parcours")
    assert "```mermaid\nflowchart TD" in md and 'n1("Accueil")' in md and 'n2{"Choix ?"}' in md
    assert "- **Accueil** → **Choix ?** : Oui" in md


def test_image_sans_schema_drawio():
    with pytest.raises(ValueError, match="Inclure une copie"):
        convert_to_markdown(_png(), ".png")


# --- Catalogue -----------------------------------------------------------------------------------------

def test_cibles_selon_le_fichier():
    assert [c.id for c in cibles_pour(".drawio")] == ["markdown", "mapline", "docx", "pptx", "html"]
    assert [c.id for c in cibles_pour(".png", _png())] == ["jpeg", "webp"]
    assert "mapline" in [c.id for c in cibles_pour(".png", _png(drawio=True))]
    assert cibles_pour(".exe") == []


def test_options_verifiees():
    assert PAR_ID["mapline"].lire_options({}) == {"mode": "auto", "couleurs": True}
    with pytest.raises(ValueError, match="valeur inconnue"):
        PAR_ID["mapline"].lire_options({"mode": "carte"})


# --- Documents -----------------------------------------------------------------------------------------

MARKDOWN = """# Spécification

Texte avec **gras**, *italique*, `code` et [un lien](https://exemple.fr).

## Liste

- Premier
  - Sous-point
1. Un
2. Deux

| Écran | Statut |
| --- | --- |
| Accueil | OK |

> Une citation

```mermaid
flowchart TD
  a --> b
```
"""


def test_markdown_en_word():
    r = _convertir("docx", MARKDOWN.encode(), ".md", "spec")
    nom, contenu = r.fichiers[0]
    assert nom == "spec.docx"
    d = docx.Document(io.BytesIO(contenu))
    textes = [p.text for p in d.paragraphs]
    assert textes[0] == "Spécification" and d.paragraphs[0].style.name == "Title"
    assert "Liste" in textes and "Premier" in textes and "Sous-point" in textes
    gras = [r.text for p in d.paragraphs for r in p.runs if r.bold]
    assert "gras" in gras
    assert d.tables[0].cell(1, 0).text == "Accueil"
    assert any("a --> b" in t for t in textes)
    assert "un lien (https://exemple.fr)" in " ".join(textes)


def test_tout_document_vers_word_passe_par_markdown():
    contenu = _convertir("docx", DRAWIO, ".drawio", "schema").fichiers[0][1]
    assert any("Accueil" in p.text for p in docx.Document(io.BytesIO(contenu)).paragraphs)


def test_markdown_en_html():
    page = _convertir("html", MARKDOWN.encode(), ".md", "spec").fichiers[0][1].decode()
    assert "<title>spec</title>" in page and "<table>" in page and "<strong>gras</strong>" in page
    assert '<pre class="mermaid">flowchart TD\n  a --&gt; b\n</pre>' in page


def test_html_echappe_le_titre():
    page = _convertir("html", b"x", ".txt", "<script>").fichiers[0][1].decode()
    assert "<title>&lt;script&gt;</title>" in page


# --- Tableaux ------------------------------------------------------------------------------------------

CSV = "Nom;Âge;Code\nAlice;31;007\nBob;4,5;12\n".encode("cp1252")


def test_csv_en_excel_nombres_et_codes():
    contenu = _convertir("xlsx", CSV, ".csv", "equipe").fichiers[0][1]
    ws = openpyxl.load_workbook(io.BytesIO(contenu)).active
    assert [c.value for c in ws[1]] == ["Nom", "Âge", "Code"]
    assert [c.value for c in ws[2]] == ["Alice", 31, "007"]
    assert ws[3][1].value == 4.5 and ws[1][0].font.bold


def test_excel_en_csv_une_feuille_par_fichier():
    wb = openpyxl.Workbook()
    wb.active.title = "A"
    wb.active.append(["x", "y"])
    wb.create_sheet("B").append(["z"])
    wb.create_sheet("Vide")
    buf = io.BytesIO()
    wb.save(buf)
    r = _convertir("csv", buf.getvalue(), ".xlsx", "classeur", separateur="virgule")
    assert [n for n, _ in r.fichiers] == ["classeur - A.csv", "classeur - B.csv"]
    assert r.fichiers[0][1] == "﻿x,y\r\n".encode("utf-8")


def test_csv_et_excel_en_json():
    assert json.loads(_convertir("json", CSV, ".csv").fichiers[0][1]) == [
        {"Nom": "Alice", "Âge": 31, "Code": "007"}, {"Nom": "Bob", "Âge": 4.5, "Code": 12}]
    data = json.loads(_convertir("json", _xlsx(), ".xlsx").fichiers[0][1])
    assert data == [{"Nom": "Accueil", "Statut": "OK", "Nb": 3}, {"Nom": "Profil", "Statut": "", "Nb": 4.5}]


def test_json_en_excel_et_csv():
    source = json.dumps([{"nom": "A", "tags": ["x"]}, {"nom": "B", "age": 3}]).encode()
    ws = openpyxl.load_workbook(io.BytesIO(_convertir("xlsx", source, ".json").fichiers[0][1])).active
    assert [[c.value for c in r] for r in ws.iter_rows()] == [["nom", "tags", "age"], ["A", '["x"]', None], ["B", None, 3]]
    csv = _convertir("csv", source, ".json", "d").fichiers[0][1].decode("utf-8-sig")
    assert csv.splitlines() == ["nom;tags;age", 'A;"[""x""]";', "B;;3"]
    with pytest.raises(ValueError, match="liste d'objets"):
        _convertir("xlsx", b'"texte"', ".json")


# --- Images --------------------------------------------------------------------------------------------

def _png(drawio=False, size=(40, 20)) -> bytes:
    from PIL import PngImagePlugin

    image = Image.new("RGBA", size, (255, 0, 0, 0))
    info = PngImagePlugin.PngInfo()
    if drawio:
        info.add_text("mxfile", DRAWIO.decode())
    buf = io.BytesIO()
    image.save(buf, "PNG", pnginfo=info)
    return buf.getvalue()


def test_png_transparent_en_jpeg_sur_fond_blanc():
    contenu = _convertir("jpeg", _png(), ".png", "capture").fichiers[0][1]
    image = Image.open(io.BytesIO(contenu))
    assert image.format == "JPEG" and image.getpixel((5, 5))[0] > 245


def test_reduction_de_largeur():
    contenu = _convertir("webp", _png(size=(2000, 1000)), ".png", largeur="800").fichiers[0][1]
    assert Image.open(io.BytesIO(contenu)).size == (800, 400)


def test_png_drawio_vers_mapline_et_drawio():
    assert _convertir("mapline", _png(drawio=True), ".png", "schema").fichiers[0][0] == "schema.mapline"
    assert _convertir("drawio", _png(drawio=True), ".png", "schema").fichiers[0][1] == DRAWIO


def test_document_en_powerpoint(client):
    """Un document (ici Markdown) → une présentation : couverture, une diapositive par titre, tableau sur la sienne."""
    from pptx import Presentation

    texte = ("# Rapport\n\nBilan 2026.\n\n## Contexte\n\nLe projet a **démarré**.\n\n- un\n- deux\n\n"
             "## Chiffres\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n## Long\n\n"
             + "\n".join(f"- point numéro {k}, assez long pour occuper sa ligne" for k in range(15)))
    r = client.post("/api/convertir", files={"fichier": ("rapport.md", texte.encode())}, data={"cible": "pptx"})
    assert r.status_code == 200, r.text
    corps = r.json()
    import base64
    pres = Presentation(io.BytesIO(base64.b64decode(corps["fichiers"][0]["base64"])))
    assert corps["fichiers"][0]["nom"] == "rapport.pptx"
    titres = [d.shapes.title.text for d in pres.slides]
    assert titres == ["Rapport", "Contexte", "Chiffres", "Long", "Long (suite)"]
    assert pres.slides[0].placeholders[1].text_frame.text == "Bilan 2026."
    contexte = pres.slides[1].placeholders[1].text_frame
    assert [p.text for p in contexte.paragraphs] == ["Le projet a démarré.", "un", "deux"]
    assert any(r.font.bold for r in contexte.paragraphs[0].runs)
    assert any(f.has_table for f in pres.slides[2].shapes)
    assert pres.slide_width > pres.slide_height  # 16:9
    assert corps["rapport"] == ["5 diapositive(s) : une couverture, puis une par titre du document ; les tableaux ont la leur."]
    r = client.post("/api/convertir", files={"fichier": ("rapport.md", texte.encode())}, data={"cible": "pptx"},
                    headers={"Accept-Language": "en"})
    assert r.json()["rapport"] == ["5 slides: a cover, then one per heading of the document; tables get their own."]


def test_word_en_powerpoint():
    from docx import Document
    from pptx import Presentation

    d = Document()
    d.add_heading("Projet", 1)
    d.add_paragraph("Texte du projet.")
    b = io.BytesIO()
    d.save(b)
    sortie = PAR_ID["pptx"].convertir(b.getvalue(), ".docx", "projet", {})
    pres = Presentation(io.BytesIO(sortie.fichiers[0][1]))
    assert "Projet" in [s.shapes.title.text for s in pres.slides]

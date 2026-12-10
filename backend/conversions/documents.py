"""Markdown → Word (.docx) et Markdown → page HTML autonome.

Tout document lisible en Markdown (Word, PDF, PowerPoint, draw.io, Mapline…) passe d'abord par Markdown : c'est le
format pivot de la suite.
"""
from __future__ import annotations

import html
import io
import re

_INLINE = re.compile(r"(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*\s][^*]*\*|_[^_\s][^_]*_|\[[^\]]+\]\([^)\s]+\))")


# ---------------------------------------------------------------------------------------------- Word

def _runs(paragraph, text: str) -> None:
    """Gras, italique, code et liens d'une ligne de Markdown, en mises en forme Word."""
    from docx.shared import RGBColor

    for part in _INLINE.split(text):
        if not part:
            continue
        if (part.startswith("**") and part.endswith("**")) or (part.startswith("__") and part.endswith("__")):
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Consolas"
        elif part.startswith("[") and part.endswith(")") and "](" in part:
            label, url = part[1:-1].split("](", 1)
            run = paragraph.add_run(label)
            run.underline = True
            run.font.color.rgb = RGBColor(0x1F, 0x4E, 0xA8)
            if url != label:
                paragraph.add_run(f" ({url})")
        elif len(part) > 1 and part[0] in "*_" and part[-1] == part[0]:
            paragraph.add_run(part[1:-1]).italic = True
        else:
            paragraph.add_run(part)


def _style(document, name: str, fallback: str = "Normal") -> str:
    return name if name in [s.name for s in document.styles] else fallback


def _table_cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)]


def _is_separator(line: str) -> bool:
    return bool(re.fullmatch(r"\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*", line))


def _add_table(document, lines: list[str]) -> None:
    rows = [_table_cells(l) for l in lines if not _is_separator(l)]
    if not rows:
        return
    width = max(len(r) for r in rows)
    table = document.add_table(rows=len(rows), cols=width)
    table.style = _style(document, "Table Grid", table.style.name if table.style else "Normal")
    for i, row in enumerate(rows):
        for j in range(width):
            cell = table.cell(i, j)
            cell.text = ""
            _runs(cell.paragraphs[0], row[j] if j < len(row) else "")
            if i == 0:
                for run in cell.paragraphs[0].runs:
                    run.bold = True
    document.add_paragraph()


def markdown_to_docx(markdown_text: str, title: str) -> bytes:
    from docx import Document
    from docx.shared import Pt

    document = Document()
    document.core_properties.title = title
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    lines = markdown_text.replace("\r\n", "\n").split("\n")
    i = 0
    paragraph_buffer: list[str] = []

    def flush() -> None:
        if paragraph_buffer:
            _runs(document.add_paragraph(), " ".join(l.strip() for l in paragraph_buffer))
            paragraph_buffer.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        fence = re.match(r"^\s*(```|~~~)\s*([\w-]*)", line)
        if fence:
            flush()
            marker, language = fence.group(1), fence.group(2)
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(marker):
                code.append(lines[i])
                i += 1
            i += 1
            if language == "mermaid":
                note = document.add_paragraph()
                note.add_run("Diagramme Mermaid (à afficher avec un outil compatible Mermaid) :").italic = True
            for code_line in code or [""]:
                p = document.add_paragraph(style=_style(document, "No Spacing"))
                run = p.add_run(code_line or " ")
                run.font.name = "Consolas"
                run.font.size = Pt(9)
            document.add_paragraph()
            continue
        heading = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if heading:
            flush()
            level = len(heading.group(1))
            p = document.add_heading(level=0 if level == 1 and not document.paragraphs else min(level, 9))
            _runs(p, heading.group(2))
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and _is_separator(lines[i + 1]):
            flush()
            block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(lines[i])
                i += 1
            _add_table(document, block)
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            flush()
            i += 1
            continue
        item = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", line)
        if item:
            flush()
            depth = min(len(item.group(1).replace("\t", "    ")) // 2, 2)
            numbered = item.group(2)[0].isdigit()
            base = "List Number" if numbered else "List Bullet"
            name = base if depth == 0 else f"{base} {depth + 1}"
            text = item.group(3)
            task = re.match(r"^\[([ xX])\]\s+(.*)$", text)
            if task:
                text = ("☑ " if task.group(1).lower() == "x" else "☐ ") + task.group(2)
            _runs(document.add_paragraph(style=_style(document, name, _style(document, base))), text)
            i += 1
            continue
        if stripped.startswith(">"):
            flush()
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip()[1:].strip())
                i += 1
            _runs(document.add_paragraph(style=_style(document, "Quote")), " ".join(q for q in quote if q))
            continue
        if not stripped:
            flush()
        else:
            paragraph_buffer.append(re.sub(r"<br\s*/?>", " ", line, flags=re.IGNORECASE))
        i += 1
    flush()

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------------------------- HTML

_PAGE = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ color-scheme: light; --ink: #1b2233; --muted: #5b6478; --line: #d9dee8; --soft: #f3f5f9; --accent: #2f5bd3; }}
  body {{ margin: 0; background: #fff; color: var(--ink); font: 16px/1.6 "Segoe UI", system-ui, -apple-system, sans-serif; }}
  main {{ max-width: 860px; margin: 0 auto; padding: 48px 24px 80px; }}
  h1, h2, h3, h4 {{ line-height: 1.25; margin: 1.6em 0 .6em; }}
  h1 {{ font-size: 2em; margin-top: 0; }}
  h2 {{ font-size: 1.45em; border-bottom: 1px solid var(--line); padding-bottom: .3em; }}
  a {{ color: var(--accent); }}
  table {{ border-collapse: collapse; width: 100%; margin: 1em 0; font-size: .94em; }}
  th, td {{ border: 1px solid var(--line); padding: 6px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #1b2233; color: #fff; }}
  tr:nth-child(even) td {{ background: var(--soft); }}
  code {{ background: var(--soft); padding: .1em .35em; border-radius: 4px; font-size: .9em; }}
  pre {{ background: #1b2233; color: #e8ecf5; padding: 14px 16px; border-radius: 8px; overflow-x: auto; }}
  pre code {{ background: none; padding: 0; color: inherit; }}
  pre.mermaid {{ background: #fff; color: var(--ink); border: 1px solid var(--line); }}
  blockquote {{ margin: 1em 0; padding: .2em 1em; border-left: 4px solid var(--accent); color: var(--muted); background: var(--soft); }}
  img {{ max-width: 100%; }}
</style>
</head>
<body>
<main>
{body}
</main>
<script type="module">
  // Diagrammes Mermaid dessinés quand la page est ouverte avec une connexion ; sinon, leur code reste lisible.
  if (document.querySelector("pre.mermaid")) {{
    import("https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.esm.min.mjs")
      .then(({{ default: mermaid }}) => {{ mermaid.initialize({{ startOnLoad: false, theme: "neutral" }}); mermaid.run(); }})
      .catch(() => {{}});
  }}
</script>
</body>
</html>
"""


def markdown_to_html(markdown_text: str, title: str) -> bytes:
    import markdown

    # Les blocs ```mermaid deviennent <pre class="mermaid"> (dessinés par Mermaid s'il est disponible)
    blocks: list[str] = []

    def keep(match: re.Match) -> str:
        blocks.append(match.group(1))
        return f"\n\nMERMAIDBLOCK{len(blocks) - 1}\n\n"

    text = re.sub(r"^```mermaid[^\n]*\n(.*?)^```\s*$", keep, markdown_text, flags=re.MULTILINE | re.DOTALL)
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"], output_format="html")
    for index, code in enumerate(blocks):
        body = body.replace(f"<p>MERMAIDBLOCK{index}</p>", f'<pre class="mermaid">{html.escape(code)}</pre>')
    return _PAGE.format(title=html.escape(title), body=body).encode("utf-8")


# ---------------------------------------------------------------------------------------------- PowerPoint

_LIGNES_PAR_DIAPO = 11  # au-delà, la suite part sur une nouvelle diapositive (texte en 20 pt, diapositive 16:9)
_CARACTERES_PAR_LIGNE = 85


def _runs_ppt(paragraphe, texte: str, taille: int | None = None, police: str | None = None) -> None:
    """Gras, italique, code et liens d'une ligne de Markdown, en mises en forme PowerPoint."""
    from pptx.util import Pt

    for morceau in _INLINE.split(texte):
        if not morceau:
            continue
        run = paragraphe.add_run()
        if (morceau.startswith("**") and morceau.endswith("**")) or (morceau.startswith("__") and morceau.endswith("__")):
            run.text, run.font.bold = morceau[2:-2], True
        elif morceau.startswith("`") and morceau.endswith("`"):
            run.text, run.font.name = morceau[1:-1], "Consolas"
        elif morceau.startswith("[") and morceau.endswith(")") and "](" in morceau:
            libelle, url = morceau[1:-1].split("](", 1)
            run.text = libelle
            if re.match(r"^(https?|mailto):", url):
                run.hyperlink.address = url
        elif len(morceau) > 1 and morceau[0] in "*_" and morceau[-1] == morceau[0]:
            run.text, run.font.italic = morceau[1:-1], True
        else:
            run.text = morceau
        if taille:
            run.font.size = Pt(taille)
        if police:
            run.font.name = police


def _sans_puce(paragraphe) -> None:
    from pptx.oxml.ns import qn

    ppr = paragraphe._p.get_or_add_pPr()
    ppr.set("marL", "0")
    ppr.set("indent", "0")
    for ancien in ppr.findall(qn("a:buNone")):
        ppr.remove(ancien)
    ppr.insert(0, ppr.makeelement(qn("a:buNone"), {}))


def _lignes_occupees(texte: str) -> int:
    return max(1, -(-len(texte) // _CARACTERES_PAR_LIGNE))


def markdown_to_pptx(markdown_text: str, title: str) -> tuple[bytes, int]:
    """Une présentation 16:9 : chaque titre « # » ou « ## » ouvre une diapositive, « --- » aussi ; paragraphes et listes
    en sont le texte, chaque tableau a sa diapositive. Une diapositive trop pleine continue sur la suivante (« (suite) »).
    Rend le fichier et le nombre de diapositives."""
    from pptx import Presentation
    from pptx.util import Emu, Inches, Pt

    pres = Presentation()
    pres.core_properties.title = title
    pres.slide_width, pres.slide_height = Inches(13.333), Inches(7.5)
    couverture, contenu, titre_seul = pres.slide_layouts[0], pres.slide_layouts[1], pres.slide_layouts[5]
    marge = Inches(0.6)

    largeur, hauteur = pres.slide_width - 2 * marge, pres.slide_height
    # Les zones du modèle par défaut sont dessinées pour du 4:3 : placées ici pour le 16:9 (gauche, haut, hauteur)
    places = {
        "couverture": [(marge, Inches(2.2), Inches(1.6)), (marge, Inches(4.0), Inches(1.2))],
        "contenu": [(marge, Inches(0.4), Inches(1.1)), (marge, Inches(1.65), hauteur - Inches(2.1))],
    }

    def ajuster(diapo, genre: str = "contenu") -> None:
        for zone, (gauche, haut, h) in zip(diapo.placeholders, places[genre]):
            zone.left, zone.top, zone.width, zone.height = gauche, haut, largeur, h

    # Blocs : ("titre", niveau, texte) | ("texte", niveau, texte, genre) | ("tableau", lignes) | ("code", lignes) | ("coupure",)
    blocs: list[tuple] = []
    lignes = markdown_text.replace("\r\n", "\n").split("\n")
    tampon: list[str] = []

    def vider() -> None:
        if tampon:
            blocs.append(("texte", 0, " ".join(l.strip() for l in tampon), "paragraphe"))
            tampon.clear()

    i = 0
    while i < len(lignes):
        ligne = lignes[i]
        nette = ligne.strip()
        cloture = re.match(r"^\s*(```|~~~)\s*([\w-]*)", ligne)
        if cloture:
            vider()
            marque, langage = cloture.group(1), cloture.group(2)
            code = []
            i += 1
            while i < len(lignes) and not lignes[i].strip().startswith(marque):
                code.append(lignes[i])
                i += 1
            i += 1
            if langage == "mermaid":
                blocs.append(("texte", 0, "*Diagramme Mermaid (à afficher avec un outil compatible Mermaid) :*", "paragraphe"))
            blocs.append(("code", code or [""]))
            continue
        titre = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", ligne)
        if titre:
            vider()
            blocs.append(("titre", len(titre.group(1)), titre.group(2)))
            i += 1
            continue
        if nette.startswith("|") and i + 1 < len(lignes) and _is_separator(lignes[i + 1]):
            vider()
            bloc = []
            while i < len(lignes) and lignes[i].strip().startswith("|"):
                bloc.append(lignes[i])
                i += 1
            blocs.append(("tableau", [_table_cells(l) for l in bloc if not _is_separator(l)]))
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", nette):
            vider()
            blocs.append(("coupure",))
            i += 1
            continue
        element = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", ligne)
        if element:
            vider()
            niveau = min(len(element.group(1).replace("\t", "    ")) // 2, 2)
            texte = element.group(3)
            tache = re.match(r"^\[([ xX])\]\s+(.*)$", texte)
            if tache:
                texte = ("☑ " if tache.group(1).lower() == "x" else "☐ ") + tache.group(2)
            if element.group(2)[0].isdigit():
                blocs.append(("texte", niveau, f"{element.group(2)} {texte}", "numero"))
            else:
                blocs.append(("texte", niveau, texte, "puce"))
            i += 1
            continue
        if nette.startswith(">"):
            vider()
            citation = []
            while i < len(lignes) and lignes[i].strip().startswith(">"):
                citation.append(lignes[i].strip()[1:].strip())
                i += 1
            blocs.append(("texte", 0, " ".join(c for c in citation if c), "citation"))
            continue
        if not nette:
            vider()
        else:
            tampon.append(re.sub(r"<br\s*/?>", " ", ligne, flags=re.IGNORECASE))
        i += 1
    vider()

    # Couverture : le premier titre « # » s'il ouvre le document, avec le premier paragraphe court pour sous-titre
    titre_doc = title
    if blocs and blocs[0][0] == "titre" and blocs[0][1] == 1:
        titre_doc = blocs.pop(0)[2]
    sous_titre = ""
    if blocs and blocs[0][0] == "texte" and blocs[0][3] == "paragraphe" and len(blocs[0][2]) <= 200:
        sous_titre = blocs.pop(0)[2]
    diapo = pres.slides.add_slide(couverture)
    ajuster(diapo, "couverture")
    _runs_ppt(diapo.shapes.title.text_frame.paragraphs[0], titre_doc)
    zone = diapo.placeholders[1]
    if sous_titre:
        _runs_ppt(zone.text_frame.paragraphs[0], sous_titre)
    else:
        zone.element.getparent().remove(zone.element)

    courant = {"titre": titre_doc, "diapo": None, "lignes": 0, "suite": False}

    def nouvelle(layout=contenu):
        d = pres.slides.add_slide(layout)
        ajuster(d)
        titre = courant["titre"] + (" (suite)" if courant["suite"] else "")
        _runs_ppt(d.shapes.title.text_frame.paragraphs[0], titre)
        return d

    def ecrire(niveau: int, texte: str, genre: str, police: str | None = None, taille: int | None = None) -> None:
        besoin = _lignes_occupees(texte)
        if courant["diapo"] is not None and courant["lignes"] + besoin > _LIGNES_PAR_DIAPO:
            courant["diapo"], courant["suite"] = None, True
        if courant["diapo"] is None:
            courant["diapo"], courant["lignes"] = nouvelle(), 0
        corps = courant["diapo"].placeholders[1].text_frame
        corps.word_wrap = True
        paragraphe = corps.paragraphs[0] if courant["lignes"] == 0 else corps.add_paragraph()
        paragraphe.level = niveau
        if genre != "puce":
            _sans_puce(paragraphe)
        _runs_ppt(paragraphe, texte, taille or (20 if niveau == 0 else 18), police)
        if genre == "citation":
            for run in paragraphe.runs:
                run.font.italic = True
        courant["lignes"] += besoin

    def fermer() -> None:
        if courant["diapo"] is not None and courant["lignes"] == 0:  # titre seul : la zone de texte vide est retirée
            zone = courant["diapo"].placeholders[1]
            zone.element.getparent().remove(zone.element)
        courant["diapo"], courant["lignes"], courant["suite"] = None, 0, False

    for bloc in blocs:
        genre = bloc[0]
        if genre == "titre" and bloc[1] <= 2:
            fermer()
            courant["titre"] = bloc[2]
            courant["diapo"], courant["lignes"] = nouvelle(), 0
        elif genre == "titre":
            ecrire(0, f"**{bloc[2]}**", "titre")
        elif genre == "coupure":
            fermer()
        elif genre == "texte":
            ecrire(bloc[1], bloc[2], bloc[3])
        elif genre == "code":
            for ligne in bloc[1]:
                ecrire(0, ligne.replace("`", "ʼ") or " ", "code", "Consolas", 14)
        elif genre == "tableau":
            rangs = bloc[1]
            if not rangs:
                continue
            if courant["diapo"] is not None and courant["lignes"] == 0:  # la diapositive de la partie est encore vide
                d = courant["diapo"]
                zone = d.placeholders[1]
                zone.element.getparent().remove(zone.element)
            else:
                d = nouvelle(titre_seul)
            colonnes = max(len(r) for r in rangs)
            haut = Inches(1.6)
            forme = d.shapes.add_table(len(rangs), colonnes, marge, haut, largeur,
                                       Emu(min(Inches(0.4) * len(rangs), pres.slide_height - haut - Inches(0.4))))
            taille = 14 if len(rangs) <= 8 else 11
            for r, rang in enumerate(rangs):
                for c in range(colonnes):
                    cellule = forme.table.cell(r, c)
                    cellule.text = ""
                    _runs_ppt(cellule.text_frame.paragraphs[0], rang[c] if c < len(rang) else "", taille)
            courant["diapo"], courant["lignes"], courant["suite"] = None, 0, True
    fermer()

    sortie = io.BytesIO()
    pres.save(sortie)
    return sortie.getvalue(), len(pres.slides)

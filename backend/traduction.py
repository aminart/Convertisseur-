"""Version anglaise de ce que le serveur renvoie à l'interface (catalogue, erreurs, comptes rendus).

Les conversions écrivent leurs messages en français (certaines sont partagées avec SpecGen et Mapline, qui gardent les
mêmes messages) : on les traduit ici, à la sortie, quand l'interface demande l'anglais (en-tête Accept-Language).
- TEXTES : les textes fixes, traduits tels quels ;
- MOTIFS : les messages qui contiennent des nombres ou des noms, reconnus par expression régulière.
Ce qui est entre « » (noms de pages, de styles, de sections…) n'est pas traduit, sauf le nom d'une option. Un message inconnu reste en français : rien ne se perd.
"""
from __future__ import annotations

import re
from typing import Callable

from starlette.requests import Request

LANGUES = ("fr", "en")


def langue(requete: Request) -> str:
    """« en » si la première langue demandée est l'anglais, sinon « fr »."""
    premiere = requete.headers.get("accept-language", "").split(",")[0].strip().lower()
    return "en" if premiere.startswith("en") else "fr"


def _n(nombre: int | str, un: str, plusieurs: str | None = None) -> str:
    nombre = int(nombre)
    return f"{nombre} {un if nombre == 1 else (plusieurs or un + 's')}"


TEXTES: dict[str, str] = {
    # --- Catalogue : conversions ---
    "Markdown": "Markdown",
    "Documents": "Documents",
    "Texte structuré (titres, listes, tableaux, schémas Mermaid), le format que lisent les apps de la suite.":
        "Structured text (headings, lists, tables, Mermaid diagrams), the format the suite's apps read.",
    "Projet Mapline": "Mapline project",
    "Schémas": "Diagrams",
    "Chaque page draw.io devient un Flow, une Arborescence ou une Carte d'expérience, à ouvrir dans Mapline (Ouvrir un projet…).":
        "Each draw.io page becomes a Flow, a Sitemap or an Experience map, to open in Mapline (Open a project…).",
    "Chaque page devient": "Each page becomes",
    "Pour imposer un type, finissez le nom de la page par [flow], [arbo] ou [carte].":
        "To force a type, end the page name with [flow], [arbo] or [carte].",
    "selon la page (automatique)": "depending on the page (automatic)",
    "un Flow": "a Flow",
    "une Arborescence": "a Sitemap",
    "un Flow et une Arborescence": "a Flow and a Sitemap",
    "une Carte d'expérience": "an Experience map",
    "Reprendre les couleurs de draw.io": "Keep the draw.io colours",
    "Schéma draw.io": "draw.io diagram",
    "Les cartes d'expérience, Flows et Arborescences d'un projet Mapline en pages draw.io, ou le schéma caché dans une image exportée de draw.io.":
        "The experience maps, Flows and Sitemaps of a Mapline project as draw.io pages, or the diagram hidden in an image exported from draw.io.",
    "Présentation PowerPoint": "PowerPoint presentation",
    "Une diapositive par titre du document (16:9), avec ses paragraphes, listes et tableaux, à reprendre dans PowerPoint.":
        "One slide per heading of the document (16:9), with its paragraphs, lists and tables, to rework in PowerPoint.",
    "Document Word": "Word document",
    "Un document Word mis en forme (titres, listes, tableaux), à partager ou à reprendre.":
        "A formatted Word document (headings, lists, tables), to share or edit.",
    "Page HTML": "HTML page",
    "Une page web autonome, lisible dans n'importe quel navigateur, avec les schémas Mermaid dessinés.":
        "A standalone web page, readable in any browser, with the Mermaid diagrams drawn.",
    "Word mis au modèle": "Word in the template",
    "Modèles": "Templates",
    "Le contenu du document dans les styles, polices, marges, en-têtes et pieds de page d'un modèle Word. Titres, listes, tableaux, images et notes suivent.":
        "The document's content in the styles, fonts, margins, headers and footers of a Word template. Headings, lists, tables, images and notes come along.",
    "Modèle Word": "Word template",
    ".dotx, ou un Word déjà à la charte.": ".dotx, or a Word file already in the house style.",
    "Ranger dans les sections du modèle": "Fit into the template's sections",
    "Chaque partie va sous le titre du modèle qui lui ressemble ; vous vérifiez avant.":
        "Each part goes under the template heading that matches it; you check before converting.",
    "Commencer à la page": "Start at page",
    "Les pages d'avant (couverture, sommaire…) restent celles du modèle.":
        "The pages before it (cover, contents…) stay those of the template.",
    "PowerPoint mis au modèle": "PowerPoint in the template",
    "Les diapositives dans le masque, les dispositions, le thème et la taille d'un modèle PowerPoint. Titres et textes vont dans les zones du modèle ; images, tableaux et notes suivent.":
        "The slides in the master, layouts, theme and size of a PowerPoint template. Titles and text go into the template's placeholders; images, tables and notes come along.",
    "Modèle PowerPoint": "PowerPoint template",
    ".potx, ou un PowerPoint déjà à la charte.": ".potx, or a PowerPoint file already in the house style.",
    "Les diapositives vont dans la section PowerPoint qui leur ressemble ; vous vérifiez avant.":
        "The slides go into the PowerPoint section that matches them; you check before converting.",
    "Commencer à la diapositive": "Start at slide",
    "Les diapositives d'avant (couverture, sommaire…) restent celles du modèle.":
        "The slides before it (cover, contents…) stay those of the template.",
    "Classeur Excel": "Excel workbook",
    "Tableaux": "Tables",
    "Un classeur avec en-tête en gras et colonnes ajustées ; les nombres restent des nombres.":
        "A workbook with a bold header and fitted columns; numbers stay numbers.",
    "CSV": "CSV",
    "Texte tabulé en UTF-8, ouvert sans accents abîmés par Excel ; un fichier par feuille.":
        "UTF-8 delimited text that Excel opens without garbling accents; one file per sheet.",
    "Séparateur": "Separator",
    "Point-virgule (Excel en français)": "Semicolon (French Excel)",
    "Virgule": "Comma",
    "Tabulation": "Tab",
    "JSON": "JSON",
    "Une liste d'objets (une ligne = un objet, une colonne = une clé), pour les outils et les scripts.":
        "A list of objects (one row = one object, one column = one key), for tools and scripts.",
    "Image PNG": "PNG image",
    "Images": "Images",
    "Sans perte, transparence gardée : le bon format pour les captures d'écran.":
        "Lossless, transparency kept: the right format for screenshots.",
    "Largeur maximale": "Maximum width",
    "Réduit les grandes images (captures d'écran haute définition, photos).":
        "Shrinks large images (high-resolution screenshots, photos).",
    "Taille d'origine": "Original size",
    "Image JPEG": "JPEG image",
    "Plus léger pour les photos ; la transparence est remplacée par du blanc.":
        "Lighter for photos; transparency is replaced by white.",
    "Image WebP": "WebP image",
    "Format web léger, transparence gardée.": "Light web format, transparency kept.",
    # --- Catalogue : destinations ---
    "Documents et schémas en Markdown ; les maquettes JSON et les captures restent telles quelles.":
        "Documents and diagrams in Markdown; JSON mock-ups and screenshots stay as they are.",
    "Schémas draw.io en projets Mapline : Flows, Arborescences ou cartes d'expérience.":
        "draw.io diagrams as Mapline projects: Flows, Sitemaps or experience maps.",
    "Ce que DocAnalyser ne lit pas directement (schémas, Mapline, Excel, texte) passe en Markdown.":
        "What DocAnalyser can't read directly (diagrams, Mapline, Excel, text) goes to Markdown.",
    "Tableaux CSV et JSON en classeur Excel, le format des fichiers d'audit.":
        "CSV and JSON tables as an Excel workbook, the format of audit files.",
    "la charte": "the house style",
    "Word et PowerPoint à la charte": "Word and PowerPoint in the house style",
    "Vos Word et PowerPoint remis dans le modèle de l'entreprise (.dotx, .potx…) : choisissez le modèle dans les options.":
        "Your Word and PowerPoint files put into the company template (.dotx, .potx…): choose the template in the options.",
    # --- Erreurs : lecture des fichiers ---
    "Options illisibles.": "Unreadable options.",
    "Ce fichier est vide.": "This file is empty.",
    "Ce fichier est vide : rien à convertir.": "This file is empty: nothing to convert.",
    "Ce fichier n'a pas pu être lu : il est peut-être abîmé.": "This file couldn't be read: it may be damaged.",
    "Ce fichier n'a pas pu être lu : il est peut-être abîmé. Ouvrez-le dans son logiciel et enregistrez-le de nouveau, puis réessayez.":
        "This file couldn't be read: it may be damaged. Open it in its application, save it again, then try again.",
    "Ce PDF ne contient pas de texte : c'est sans doute un document scanné (des images de pages). Il faut d'abord le passer dans un logiciel de reconnaissance de texte (OCR), par exemple « Reconnaître le texte » dans Acrobat.":
        "This PDF has no text: it is probably a scanned document (images of pages). Run it through text recognition (OCR) first, for example “Recognize Text” in Acrobat.",
    "Aucun texte n'a été trouvé dans ce fichier : il est peut-être vide, ou ne contient que des images.":
        "No text was found in this file: it may be empty, or contain only images.",
    "Ce n'est pas un vrai PDF (il a peut-être été renommé) : ouvrez-le et enregistrez-le en PDF.":
        "This isn't a real PDF (it may have been renamed): open it and save it as PDF.",
    "Ce PDF est protégé par un mot de passe : ouvrez-le, puis enregistrez-en une copie sans protection (Imprimer → Enregistrer au format PDF).":
        "This PDF is password-protected: open it, then save an unprotected copy (Print → Save as PDF).",
    "Schéma draw.io extrait de l'image.": "draw.io diagram extracted from the image.",
    "Cette image est abîmée ou n'est pas un vrai fichier PNG.": "This image is damaged or isn't a real PNG file.",
    "Cette image ne contient pas de schéma draw.io (exportez-la depuis draw.io en cochant « Inclure une copie du schéma »).":
        "This image has no draw.io diagram in it (export it from draw.io with “Include a copy of my diagram” ticked).",
    "Ce fichier SVG est abîmé ou incomplet.": "This SVG file is damaged or incomplete.",
    "Ce SVG ne contient pas de schéma draw.io (exportez-le depuis draw.io en cochant « Inclure une copie du schéma »).":
        "This SVG has no draw.io diagram in it (export it from draw.io with “Include a copy of my diagram” ticked).",
    "Ce fichier n'est pas un schéma draw.io (texte illisible).": "This file isn't a draw.io diagram (unreadable text).",
    "Ce fichier XML n'est pas un schéma draw.io.": "This XML file isn't a draw.io diagram.",
    "Ce schéma draw.io est abîmé ou incomplet : ouvrez-le dans draw.io, enregistrez-le à nouveau, puis réessayez.":
        "This draw.io diagram is damaged or incomplete: open it in draw.io, save it again, then try again.",
    "Aucune page trouvée dans ce schéma draw.io.": "No page found in this draw.io diagram.",
    "Aucune page avec des formes : rien à convertir.": "No page with shapes: nothing to convert.",
    "Image illisible ou format non reconnu.": "Unreadable image or unrecognised format.",
    "Ce fichier n'est pas un projet Mapline valide (JSON illisible).": "This file isn't a valid Mapline project (unreadable JSON).",
    "Ce fichier n'est pas un projet Mapline valide.": "This file isn't a valid Mapline project.",
    "Ce projet vient d'une version plus récente de Mapline, que ConvertHub ne sait pas encore lire.":
        "This project comes from a newer version of Mapline, which ConvertHub can't read yet.",
    "Ce projet Mapline ne contient aucun document.": "This Mapline project has no documents.",
    "Aucun document lisible n'a été trouvé dans ce projet Mapline.": "No readable document was found in this Mapline project.",
    "Ce projet ne contient ni carte d'expérience, ni Flow, ni Arborescence : rien à dessiner dans draw.io.":
        "This project has no experience map, Flow or Sitemap: nothing to draw in draw.io.",
    "Ce fichier CSV est vide.": "This CSV file is empty.",
    "Aperçu indisponible pour ce fichier.": "Preview unavailable for this file.",
    "Ce modèle n'est plus dans la bibliothèque.": "This template is no longer in the library.",
    "Ce fichier deviendrait énorme une fois ouvert (plus de 1 Go) : il est peut-être piégé ou abîmé. Ouvrez-le dans son logiciel et enregistrez-le de nouveau.":
        "This file would become huge once opened (over 1 GB): it may be booby-trapped or damaged. Open it in its application and save it again.",
    "Une page de ce schéma draw.io est démesurée une fois décompressée (plus de 50 Mo) : il est peut-être piégé ou abîmé.":
        "A page of this draw.io diagram is oversized once decompressed (over 50 MB): it may be booby-trapped or damaged.",
    "Ce classeur Excel ne contient aucune donnée.": "This Excel workbook has no data.",
    "Ce JSON ne contient pas de tableau : il faut une liste d'objets, par exemple [{\"nom\": \"…\"}, …].":
        "This JSON has no table: it needs a list of objects, for example [{\"name\": \"…\"}, …].",
    # --- Mise au modèle ---
    "Choisissez d'abord un modèle dans les options.": "Choose a template in the options first.",
    "Le rangement dans les sections ne correspond plus au fichier : vérifiez-le de nouveau.":
        "The section layout no longer matches the file: check it again.",
    "Le rangement dans les sections ne correspond plus au modèle : vérifiez-le de nouveau.":
        "The section layout no longer matches the template: check it again.",
    "Page 1 du modèle gardée ; le document commence page 2.": "Page 1 of the template kept; the document starts on page 2.",
    "Diapositive 1 du modèle gardée ; le document commence diapositive 2.":
        "Slide 1 of the template kept; the document starts on slide 2.",
    "Le modèle n'a pas de sections PowerPoint : rien n'a été rangé.": "The template has no PowerPoint sections: nothing was fitted.",
    "Le modèle n'a pas la même taille de diapositive : images et formes libres mises à l'échelle, sans déformation.":
        "The template has a different slide size: images and free shapes scaled, without distortion.",
}

# Objets non recopiés d'un fichier à l'autre (mise au modèle)
_OBJETS = {"graphique": ("chart", "charts"), "SmartArt": ("SmartArt graphic", "SmartArt graphics"),
           "objet incorporé": ("embedded object", "embedded objects"), "vidéo": ("video", "videos"),
           "son ou vidéo": ("audio or video clip", "audio or video clips"), "son": ("audio clip", "audio clips")}
# Pourquoi une page draw.io a pris tel type
_RAISONS = {"couloirs de personas": "persona lanes", "couloirs verticaux de personas": "vertical persona lanes",
            "rangées Phases, Étapes ou Objectif": "Phases, Steps or Goal rows",
            "traits sans flèche": "lines without arrows", "arbre tracé de haut en bas": "tree drawn top to bottom"}
_TYPES = {"Carte d'expérience": "Experience map", "Arborescence": "Sitemap", "Flow": "Flow", "Flow et Arborescence": "Flow and Sitemap"}
_DOCUMENTS = {"Carte d'expérience": "Experience map", "Fiche persona": "Persona sheet", "Liens personas": "Persona links",
              "Document": "Document"}
_PERDUS = {"les images et textes du storyboard": "the storyboard images and text",
           "les lignes de texte sous les personas": "the text rows under the personas",
           "les notes des cartes": "the card notes", "les lignes de séparation": "the divider lines"}
_QUOI = {"Ce document Word": "This Word document", "Cette présentation": "This presentation"}


def _ext(texte: str) -> str:
    return "with no extension" if texte == "sans extension" else texte


def _cap(texte: str) -> str:
    return texte[:1].upper() + texte[1:]


Remplacement = Callable[[re.Match], str]
_SUITE = r"(…?)"  # « … » quand la liste est coupée

# Messages complets (re.fullmatch), du plus précis au plus général. Les « » sont déjà remplacés par \x00i\x00.
_Q = r"(\x00\d+\x00)"
_LQ = r"((?:\x00\d+\x00(?: → \x00\d+\x00)?(?:, )?)+)"  # liste de noms entre « »
MOTIFS: list[tuple[str, Remplacement]] = [
    # main.py
    (r"(.+) dépasse (\d+) Mo\.", lambda m: f"{m[1]} is larger than {m[2]} MB."),
    (r"Conversion inconnue : (.+)\.", lambda m: f"Unknown conversion: {m[1]}."),
    (r"(.+) : un fichier (.+?) ne se convertit pas en (.+)\. Formats acceptés : (.+)\.",
     lambda m: f"{m[1]}: a {_ext(m[2])} file can't be converted to {TEXTES.get(m[3], m[3])}. Accepted formats: {m[4]}."),
    (r"(.+) : un fichier (.+?) ne convient pas\. Formats acceptés : (.+)\.",
     lambda m: f"{TEXTES.get(m[1], m[1])}: a {_ext(m[2])} file won't do. Accepted formats: {m[3]}."),
    (r"(.+) ne se range pas par sections\.", lambda m: f"{TEXTES.get(m[1], m[1])} can't be fitted into sections."),
    (r"(.+) : contenu illisible\.", lambda m: f"{m[1]}: unreadable content."),
    # Options
    (rf"Option {_Q} : un nombre entier à partir de 1 est attendu \((.*)\)\.",
     lambda m: f"Option {m[1]}: a whole number from 1 is expected ({m[2]})."),
    (rf"Option {_Q} : valeur inconnue \((.*)\)\.", lambda m: f"Option {m[1]}: unknown value ({m[2]})."),
    # Diagnostic des fichiers
    (r"Ce fichier (\w+) est protégé par un mot de passe, ou enregistré dans l'ancien format Office \(\.doc, \.ppt, \.xls\)\. "
     r"Ouvrez-le dans (\w+), retirez le mot de passe s'il y en a un, puis enregistrez-le en (\S+)\.",
     lambda m: f"This {m[1]} file is password-protected, or saved in the old Office format (.doc, .ppt, .xls). Open it in "
               f"{m[2]}, remove the password if there is one, then save it as {m[3]}."),
    (r"C'est en fait un PDF renommé en (\S+) : renommez-le en \.pdf et déposez-le de nouveau\.",
     lambda m: f"It's actually a PDF renamed to {m[1]}: rename it to .pdf and add it again."),
    (r"Ce n'est pas un vrai fichier (\w+) \(il a peut-être été renommé\) : ouvrez-le dans (\w+) et enregistrez-le en (\S+)\.",
     lambda m: f"This isn't a real {m[1]} file (it may have been renamed): open it in {m[2]} and save it as {m[3]}."),
    (r"Ce fichier JSON contient une erreur de syntaxe, ligne (\d+)\.", lambda m: f"This JSON file has a syntax error on line {m[1]}."),
    (r"Type de document inconnu : (.+)\.", lambda m: f"Unknown document type: {m[1]}."),
    (r"(\d+) feuilles : un fichier CSV par feuille\.", lambda m: f"{m[1]} sheets: one CSV file per sheet."),
    # Mise au modèle : ouverture
    (r"(.+) n'est pas lisible : il est peut-être abîmé ou protégé par un mot de passe\.",
     lambda m: f"{_QUOI.get(m[1], m[1].replace('Le modèle ', 'The template '))} can't be read: it may be damaged or password-protected."),
    (rf"Le modèle {_Q} n'est pas un modèle ou un document Word \(\.dotx ou \.docx\)\.",
     lambda m: f"The template {m[1]} isn't a Word template or document (.dotx or .docx)."),
    (rf"Le modèle {_Q} n'est pas un modèle ou une présentation PowerPoint \(\.potx ou \.pptx\)\.",
     lambda m: f"The template {m[1]} isn't a PowerPoint template or presentation (.potx or .pptx)."),
    # Mise au modèle : comptes rendus Word
    (r"(\d+) diapositive\(s\) : une couverture, puis une par titre du document ; les tableaux ont la leur\.",
     lambda m: f"{_n(m[1], 'slide')}: a cover, then one per heading of the document; tables get their own."),
    (r"Document sans styles : (\d+) titre\(s\) et (\d+) élément\(s\) de liste reconnus \(gras, taille, puces tapées\), "
     r"mis dans les styles du modèle\.",
     lambda m: f"Document without styles: {_n(m[1], 'heading')} and {_n(m[2], 'list item')} recognised (bold, size, typed "
               "bullets), put into the template's styles."),
    (r"Titre de (\d+) diapositive\(s\) reconnu \(zone de texte en haut, la plus grande\), mis dans la zone de titre du modèle\.",
     lambda m: f"Title recognised on {_n(m[1], 'slide')} (text box at the top, the largest), put into the template's title zone."),
    (rf"Document remis dans le modèle {_Q} : (\d+) paragraphe\(s\), (\d+) tableau\(x\), (\d+) image\(s\)\. "
     r"Styles, polices, marges, en-têtes et pieds de page viennent du modèle\.",
     lambda m: f"Document put into the template {m[1]}: {_n(m[2], 'paragraph')}, {_n(m[3], 'table')}, {_n(m[4], 'image')}. "
               "Styles, fonts, margins, headers and footers come from the template."),
    (r"Page\(s\) 1 à (\d+) du modèle gardée\(s\) ; le document commence page (\d+)\.",
     lambda m: f"Pages 1 to {m[1]} of the template kept; the document starts on page {m[2]}."),
    (r"Le modèle n'a que (\d+) page\(s\) : le document commence juste après, page (\d+)\.",
     lambda m: f"The template only has {_n(m[1], 'page')}: the document starts right after, on page {m[2]}."),
    (rf"Styles absents du modèle, remplacés par le plus proche : {_LQ}{_SUITE}\.",
     lambda m: f"Styles missing from the template, replaced by the closest one: {m[1]}{m[2]}."),
    (rf"Styles absents du modèle, repris du document : {_LQ}{_SUITE}\.",
     lambda m: f"Styles missing from the template, taken from the document: {m[1]}{m[2]}."),
    (r"(\d+) (.+?)\(s\) non repris : ils ne se recopient pas d'un fichier à l'autre\. Collez-les à la main\.",
     lambda m: f"{_n(m[1], *_OBJETS.get(m[2], (m[2], m[2])))} not kept: they can't be copied from one file to another. Paste them in by hand."),
    (r"(\d+) commentaire\(s\) retiré\(s\)\.", lambda m: f"{_n(m[1], 'comment')} removed."),
    (r"Le modèle n'a pas de notes de bas de page : (\d+) note\(s\) mise\(s\) entre parenthèses dans le texte\.",
     lambda m: f"The template has no footnotes: {_n(m[1], 'note')} put in brackets in the text."),
    (r"(\d+) saut\(s\) de section gardé\(s\), avec les en-têtes, pieds de page et marges du modèle\.",
     lambda m: f"{_n(m[1], 'section break')} kept, with the template's headers, footers and margins."),
    # Mise au modèle : comptes rendus PowerPoint
    (rf"(\d+) diapositive\(s\) remise\(s\) dans le modèle {_Q} : masque, thème, polices et couleurs du modèle\.",
     lambda m: f"{_n(m[1], 'slide')} put into the template {m[2]}: the template's master, theme, fonts and colours."),
    (r"Dispositions utilisées : (.+)\.", lambda m: f"Layouts used: {m[1]}."),
    (r"Diapositive\(s\) 1 à (\d+) du modèle gardée\(s\) ; le document commence diapositive (\d+)\.",
     lambda m: f"Slides 1 to {m[1]} of the template kept; the document starts on slide {m[2]}."),
    (r"Le modèle n'a que (\d+) diapositive\(s\) : le document commence juste après, diapositive (\d+)\.",
     lambda m: f"The template only has {_n(m[1], 'slide')}: the document starts right after, on slide {m[2]}."),
    (r"(\d+) diapositive\(s\) d'exemple du modèle retirée\(s\)\.", lambda m: f"{_n(m[1], 'sample slide')} from the template removed."),
    (r"(\d+) élément\(s\) sans zone correspondante dans la disposition choisie : gardé\(s\) à leur place\.",
     lambda m: f"{_n(m[1], 'item')} with no matching placeholder in the chosen layout: kept where they were."),
    # Mise au modèle : sections
    (r"(\d+) partie\(s\) rangée\(s\) dans (\d+) section\(s\) du modèle\.",
     lambda m: f"{_n(m[1], 'part')} fitted into {_n(m[2], 'section')} of the template."),
    (rf"Section\(s\) à compléter \(texte d'exemple du modèle gardé\) : {_LQ}{_SUITE}\.",
     lambda m: f"Sections to fill in (the template's sample text kept): {m[1]}{m[2]}."),
    (rf"Partie\(s\) du document laissée\(s\) de côté : {_LQ}{_SUITE}\.",
     lambda m: f"Parts of the document left out: {m[1]}{m[2]}."),
    # Mapline → draw.io
    (rf"Flow {_Q} : une page draw.io de (\d+) formes? et (\d+) flèches?\.",
     lambda m: f"Flow {m[1]}: a draw.io page with {_n(m[2], 'shape')} and {_n(m[3], 'arrow')}."),
    (rf"Arborescence {_Q} : une page draw.io de (\d+) écrans?\.",
     lambda m: f"Sitemap {m[1]}: a draw.io page with {_n(m[2], 'screen')}."),
    (rf"Carte d'expérience {_Q} : une page draw.io de (\d+) personas?, (\d+) étapes? et (\d+) cartes?\.",
     lambda m: f"Experience map {m[1]}: a draw.io page with {_n(m[2], 'persona')}, {_n(m[3], 'step')} and {_n(m[4], 'card')}."),
    (rf"Carte d'expérience {_Q} : (.+) n'ont pas d'équivalent dans draw.io, non repris\. Pour les garder, convertissez le projet en Markdown ou en Word\.",
     lambda m: f"Experience map {m[1]}: {', '.join(_PERDUS.get(x, x) for x in m[2].split(', '))} have no equivalent in draw.io and "
               "were not kept. To keep them, convert the project to Markdown or Word."),
    (rf"(.+) {_Q} : pas d'équivalent dans draw.io, non repris\. Pour le garder, convertissez le projet en Markdown ou en Word\.",
     lambda m: f"{_DOCUMENTS.get(m[1], m[1])} {m[2]}: no equivalent in draw.io, not kept. To keep it, convert the project to Markdown or Word."),
]
MOTIFS_COMPILES = [(re.compile(motif, re.DOTALL), remplacement) for motif, remplacement in MOTIFS]

# draw.io → Mapline : ce que chaque page a donné (phrases composées de morceaux)
_PAGE = re.compile(rf"^(?:Page {_Q} : |Une page : )")


def _morceau_mapline(texte: str) -> str | None:
    """« un Flow de 3 cartes et 2 flèches (reconnue : …) » → « a Flow with 3 cards and 2 arrows (recognised: …) »."""
    def raison(r: str) -> str:
        if r.startswith("reconnue : "):
            return "recognised: " + _RAISONS.get(r[len("reconnue : "):], r[len("reconnue : "):])
        m = re.fullmatch(r"demandé par (.+) dans le nom", r)
        return f"asked for by {m[1]} in the name" if m else r

    sortie = []
    for partie in re.split(r" et (?=une? )", texte):
        partie, suffixe = partie, ""
        m = re.fullmatch(r"(.*?) \(((?:reconnue|demandé).*)\)", partie)
        if m:
            partie, suffixe = m[1], f" ({raison(m[2])})"
        if m := re.fullmatch(r"un Flow de (\d+) cartes? et (\d+) flèches?", partie):
            sortie.append(f"a Flow with {_n(m[1], 'card')} and {_n(m[2], 'arrow')}{suffixe}")
        elif m := re.fullmatch(r"une Carte d'expérience de (\d+) personas?(?: \(dont (\d+) logiciels?\))?, (\d+) étapes? et (\d+) cartes?(?:, reliées par (\d+) flèches?)?", partie):
            logiciels = f" ({m[2]} of them software)" if m[2] else ""
            liens = f", linked by {_n(m[5], 'arrow')}" if m[5] else ""
            sortie.append(f"an Experience map with {_n(m[1], 'persona')}{logiciels}, {_n(m[3], 'step')} and {_n(m[4], 'card')}{liens}{suffixe}")
        elif m := re.fullmatch(r"une Arborescence de (\d+) écrans?(?: \(\+ (\d+) écrans? accessibles? partout\))?", partie):
            partout = f" (+ {_n(m[2], 'screen')} reachable from everywhere)" if m[2] else ""
            sortie.append(f"a Sitemap with {_n(m[1], 'screen')}{partout}{suffixe}")
        else:
            return None
    return " and ".join(sortie)


def _mapline(texte: str) -> str | None:
    m = _PAGE.match(texte)
    prefixe = (f"Page {m[1]}: " if m[1] else "A page: ") if m else ""
    reste = texte[m.end():] if m else texte
    if not reste.endswith("."):
        return None
    corps = reste[:-1]
    if corps in ("aucune carte, elle n'a pas été reprise", "aucune forme, elle n'a pas été reprise"):
        return prefixe + ("no cards" if "carte" in corps else "no shapes") + ", it was not kept."
    if m2 := re.fullmatch(r"(\d+) flèches? n’étai(?:t|ent) reliées? à aucune forme à un bout : elles? n’(?:a|ont) pas été reprises?", corps):
        n = int(m2[1])
        return prefixe + f"{_n(n, 'arrow')} {'was' if n == 1 else 'were'} attached to no shape at one end: " \
                         f"{'it was' if n == 1 else 'they were'} not kept."
    if m2 := re.fullmatch(rf"(textes et formes hors de la grille|cadres sans carte), laissés de côté : {_LQ}{_SUITE}", corps):
        quoi = "text and shapes outside the grid" if m2[1].startswith("textes et") else "frames holding no card"
        return prefixe + f"{quoi}, left out: {m2[2]}{m2[3]}."
    if m2 := re.fullmatch(r"(\d+) textes? libres? \(post-it, légendes?\) repris en notes?", corps):
        n = int(m2[1])
        return prefixe + f"{n} loose {'text' if n == 1 else 'texts'} (sticky notes, captions) kept as {'a note' if n == 1 else 'notes'}."
    morceaux = _morceau_mapline(corps[:1].lower() + corps[1:] if not prefixe else corps)
    if morceaux is None:
        return None
    return prefixe + (morceaux if prefixe else _cap(morceaux)) + "."


def en(texte: str) -> str:
    """La version anglaise d'un texte du serveur ; le texte tel quel s'il est inconnu."""
    if not texte:
        return texte
    if texte in TEXTES:
        return TEXTES[texte]
    if texte.startswith("Le modèle : "):  # problème du modèle, décrit comme celui d'un fichier
        reste = en(_cap(texte[len("Le modèle : "):]))
        return "The template: " + reste[:1].lower() + reste[1:]
    gardes: list[str] = []

    def garder(m: re.Match) -> str:
        gardes.append(m[1])
        return f"\x00{len(gardes) - 1}\x00"

    protege = re.sub(r"« (.*?) »", garder, texte)
    traduit = TEXTES.get(protege)
    if traduit is None:
        for motif, remplacement in MOTIFS_COMPILES:
            m = motif.fullmatch(protege)
            if m:
                traduit = remplacement(m)
                break
    if traduit is None:
        traduit = _mapline(protege)
    if traduit is None:
        return texte
    # Entre « » : des noms venus des fichiers, gardés tels quels ; seul le nom d'une option vient du catalogue
    # (et les titres de parties que le serveur invente, comme « Début du document »)
    option = protege.startswith("Option ")

    def cite(nom: str) -> str:
        return TEXTES.get(nom, nom) if option else titre(nom, "en")

    return re.sub(r"\x00(\d+)\x00", lambda m: f"“{cite(gardes[int(m[1])])}”", traduit)


_TITRES = {"Début du document": "Start of the document", "Sans nom": "Untitled"}


def titre(texte: str, lang: str) -> str:
    """Titre de partie ou de section : seuls ceux que le serveur invente sont traduits (pas ceux des fichiers)."""
    if lang != "en":
        return texte
    if texte in _TITRES:
        return _TITRES[texte]
    m = re.fullmatch(r"Diapositive (\d+)", texte)
    return f"Slide {m[1]}" if m else texte


def traduire(texte: str | None, lang: str) -> str | None:
    return en(texte) if lang == "en" and texte else texte
